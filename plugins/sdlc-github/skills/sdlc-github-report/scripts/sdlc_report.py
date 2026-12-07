#!/usr/bin/env python3
"""Measure what the SDLC Pipeline built in one or more repositories, and how it held up.

    python3 sdlc_report.py <clone> [<clone> ...] [--window-days 7] [--no-github] [--json out.json]

Each <clone> is a full (not shallow) clone with its tags fetched. Two kinds of evidence:

Process evidence, per feature, from sdlc/features/<f>/ on the default branch and, unless
--no-github, the feature's pull request and its SDLC Phase Check runs (`gh api`, REST only):
verification result, Ollama's verdict and spec table, phase checks green first time,
deviations logged in build-log.md, and lead time from the idea to the pull request.

Durability, from git alone: every non-merge commit on the default branch is either
pipeline-built or not. Pipeline-built means its subject names a feature (`sdlc(<f>): ...`
phase commits, `<f>: ...` feature squash merges) or it carries a feature's build-log.md
(an epic branch squash-merged as one commit). A line is "changed again" when a later commit, from a different feature or outside
the pipeline, edits or deletes it within the window (blame on the later commit's parent).
Only commits at least one window old count. Two measures are tested: the share of added
non-test lines changed again (size-neutral), and the share of commits that a change
made outside the pipeline later edited (a proxy for follow-up fixes). Per repository the
groups are compared with a permutation test of commit labels; across repositories the
per-repository differences are pooled with Mantel-Haenszel weights, labels are shuffled
within each repository, and a bootstrap gives the interval.

This is observational evidence, not proof: the groups differ in the kind of work they
hold, and the same people write both. The Markdown it prints says so.
"""
import argparse
import json
import math
import random
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

CODE_EXT = {
    "py", "pyi", "js", "mjs", "cjs", "ts", "tsx", "jsx", "vue", "svelte", "sh", "bash", "ps1", "yml",
    "yaml", "toml", "tf", "hcl", "go", "java", "kt", "rb", "rs", "c", "h", "cc", "cpp", "hpp", "cs",
    "php", "swift", "scala", "html", "css", "scss", "sql", "feature", "ini", "cfg",
}
CODE_NAMES = {"Dockerfile", "Makefile", "Containerfile", "Procfile"}
SKIP_DIRS = ("sdlc/", "docs/", "node_modules/", "vendor/", "dist/", "build/")
TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|e2e)/|(^|/)features/steps/|\.feature$|(^|/)test_[^/]+$|_test\.[a-z]+$"
    r"|\.(test|spec)\.[a-z]+$")
FEATURE_SUBJECT = re.compile(r"^(?:sdlc\((?P<a>[^)\s]+)\):|(?P<b>\d{3}-[a-z0-9-]+): )")
REVERT_SUBJECT = re.compile(r'^Revert "(?P<s>.+)"$')
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
MIN_GROUP = 10


# ------------------------------------------------------------------ helpers

def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=false", *args],
                       capture_output=True, text=True, errors="replace")
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()}")
    return r.stdout


def gh_json(path, paginate=False):
    """A GitHub REST call through `gh api`, or None when it fails."""
    cmd = ["gh", "api", "-H", "Accept: application/vnd.github+json", path]
    if paginate:
        cmd[2:2] = ["--paginate", "--slurp"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def is_code(path):
    if not path or path.startswith(SKIP_DIRS):
        return False
    name = path.rsplit("/", 1)[-1]
    return name in CODE_NAMES or ("." in name and name.rsplit(".", 1)[-1].lower() in CODE_EXT)


def is_test(path):
    return bool(TEST_PATH.search(path))


def feature_of(subject):
    """The feature a commit subject names, or "" for a commit made outside the pipeline."""
    m = FEATURE_SUBJECT.match(subject)
    return (m.group("a") or m.group("b")) if m else ""


def owner_repo(url):
    m = re.search(r"([^/:]+)/([^/]+?)(?:\.git)?/?$", url.strip())
    return f"{m.group(1)}/{m.group(2)}" if m else ""


def parse_diff(text):
    """Each file block of `git diff -U0`: old path, new path, binary flag and hunks
    as (old_start, old_count, new_count)."""
    files, cur = [], None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            cur = {"old": None, "new": None, "binary": False, "hunks": []}
            files.append(cur)
        elif cur is None:
            continue
        elif line.startswith("--- "):
            p = line[4:].rstrip("\t")
            cur["old"] = None if p == "/dev/null" else p[2:]
        elif line.startswith("+++ "):
            p = line[4:].rstrip("\t")
            cur["new"] = None if p == "/dev/null" else p[2:]
        elif line.startswith("Binary files "):
            cur["binary"] = True
        elif line.startswith("@@"):
            m = HUNK.match(line)
            if m:
                cur["hunks"].append((int(m[1]), int(m[2]) if m[2] is not None else 1,
                                     int(m[4]) if m[4] is not None else 1))
    return files


# ------------------------------------------------------------------ statistics

def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - r) / d), min(1.0, (c + r) / d))


def binary_rate(items):
    """Share of items that are 1: items are 0/1."""
    return sum(items) / len(items) if items else None


def line_rate(items):
    """Share of lines changed again: items are (lines_changed, lines_added) per commit."""
    added = sum(a for _, a in items)
    return sum(c for c, _ in items) / added if added else None


def pooled_difference(groups, rate):
    """Pipeline minus other, per stratum, pooled with Mantel-Haenszel weights
    n1*n0/(n1+n0). For 0/1 items and binary_rate this is the Mantel-Haenszel risk
    difference. groups: list of (pipeline_items, other_items), one per repository."""
    num = den = 0.0
    for a, b in groups:
        ra, rb = rate(a), rate(b)
        if ra is None or rb is None:
            continue
        w = len(a) * len(b) / (len(a) + len(b))
        num += w * (ra - rb)
        den += w
    return num / den if den else 0.0


def permutation_p(groups, rate, rounds=10000, seed=1):
    """Two-sided p for pooled_difference, shuffling commit labels within each repository."""
    observed = abs(pooled_difference(groups, rate))
    rng, hits = random.Random(seed), 0
    for _ in range(rounds):
        shuffled = []
        for a, b in groups:
            both = list(a) + list(b)
            rng.shuffle(both)
            shuffled.append((both[:len(a)], both[len(a):]))
        hits += abs(pooled_difference(shuffled, rate)) >= observed - 1e-12
    return (hits + 1) / (rounds + 1)


def bootstrap_ci(groups, rate, rounds=4000, seed=2):
    """95% interval for pooled_difference, resampling commits within each group."""
    rng, values = random.Random(seed), []
    for _ in range(rounds):
        sample = [([rng.choice(a) for _ in a], [rng.choice(b) for _ in b]) for a, b in groups]
        values.append(pooled_difference(sample, rate))
    values.sort()
    return (values[int(0.025 * rounds)], values[int(0.975 * rounds) - 1])


MEASURES = {"lines": line_rate, "fixed": binary_rate}


def compare(groups):
    """Difference, 95% interval and p for each measure, over one or more repositories."""
    return {name: {"difference": pooled_difference([(a[name], b[name]) for a, b in groups], rate),
                   "ci95": list(bootstrap_ci([(a[name], b[name]) for a, b in groups], rate)),
                   "p": permutation_p([(a[name], b[name]) for a, b in groups], rate)}
            for name, rate in MEASURES.items()}


# ------------------------------------------------------------------ durability (git only)

def default_ref(repo):
    head = git(repo, "symbolic-ref", "-q", "refs/remotes/origin/HEAD", check=False).strip()
    if head:
        return head.replace("refs/remotes/", "")
    for ref in ("origin/main", "origin/master"):
        if git(repo, "rev-parse", "-q", "--verify", ref, check=False).strip():
            return ref
    return "HEAD"


def build_logs_by_commit(repo, ref):
    """The features whose build-log.md each commit adds or changes."""
    found, sha = {}, None
    for line in git(repo, "log", ref, "--no-merges", "--format=%x00%H", "--name-only", "--",
                    "sdlc/features/*/build-log.md").splitlines():
        if line.startswith("\x00"):
            sha = line[1:]
        elif (m := re.match(r"sdlc/features/([^/]+)/build-log\.md$", line)) and sha:
            found.setdefault(sha, set()).add(m.group(1))
    return found


def collect_commits(repo, ref):
    commits, logs = {}, build_logs_by_commit(repo, ref)
    for line in git(repo, "log", ref, "--no-merges", "--format=%H%x1f%ct%x1f%s").splitlines():
        sha, t, subject = line.split("\x1f", 2)
        named = feature_of(subject)
        features = ({named} if named else set()) | logs.get(sha, set())
        commits[sha] = {"sha": sha, "t": int(t), "subject": subject, "features": features,
                        "added": 0, "tests": 0, "changed_by": {}, "lines_changed": 0, "code_changed": 0,
                        "reverted": False}
    return commits


def measure_rework(repo, commits, window):
    """Fill in each commit's added code lines and which later commits changed them."""
    by_subject = {c["subject"]: c for c in commits.values()}
    empty_tree = git(repo, "hash-object", "-t", "tree", "/dev/null").strip()
    for sha, c in commits.items():
        if (m := REVERT_SUBJECT.match(c["subject"])) and m.group("s") in by_subject:
            by_subject[m.group("s")]["reverted"] = True
        # A root commit is compared with the empty tree: it adds lines and changes none.
        parent = git(repo, "rev-parse", "-q", "--verify", sha + "^", check=False).strip() or empty_tree
        for f in parse_diff(git(repo, "diff", "-M", "-U0", "--no-color", "--no-ext-diff", parent, sha)):
            path = f["new"] or f["old"]
            if f["binary"] or not is_code(path):
                continue
            c["added"] += sum(h[2] for h in f["hunks"])
            if is_test(path):
                c["tests"] += sum(h[2] for h in f["hunks"])
            ranges = [h for h in f["hunks"] if h[1] > 0]
            if not ranges or not f["old"]:
                continue
            args = [a for start, count, _ in ranges for a in ("-L", f"{start},+{count}")]
            out = git(repo, "blame", "--porcelain", *args, parent, "--", f["old"], check=False)
            for origin in re.findall(r"^([0-9a-f]{40}) \d+ \d+", out, re.M):
                o = commits.get(origin)
                if not o or origin == sha or not 0 <= c["t"] - o["t"] <= window:
                    continue
                if o["features"] & c["features"]:
                    continue  # a later phase of the same feature finishing its own work
                o["changed_by"][sha] = bool(c["features"])
                o["lines_changed"] += 1
                o["code_changed"] += not is_test(f["old"])


def durability(repo, window_days):
    ref = default_ref(repo)
    window = window_days * 86400
    commits = collect_commits(repo, ref)
    measure_rework(repo, commits, window)
    head_t = int(git(repo, "log", "-1", "--format=%ct", ref).strip())
    pool = [c for c in commits.values() if c["added"] and head_t - c["t"] >= window]
    groups = {"pipeline": [c for c in pool if c["features"]], "other": [c for c in pool if not c["features"]]}
    out = {"ref": ref, "commits": len(commits), "window_days": window_days,
           "too_recent": sum(1 for c in commits.values() if c["added"] and head_t - c["t"] < window),
           "groups": {}, "examples": []}
    items = {}
    for name, g in groups.items():
        n, k = len(g), sum(1 for c in g if c["changed_by"])
        fixed = [1 if any(not p for p in c["changed_by"].values()) else 0 for c in g]
        code = [(c["code_changed"], c["added"] - c["tests"]) for c in g]
        added, tests = sum(c["added"] for c in g), sum(c["tests"] for c in g)
        items[name] = {"lines": code, "fixed": fixed}
        out["groups"][name] = {
            "commits": n, "lines_added": added, "test_share": tests / added if added else None,
            "code_lines_added": added - tests, "code_lines_changed_again": sum(c for c, _ in code),
            "code_line_rate": line_rate(code),
            "fixed_outside": sum(fixed), "fixed_rate": binary_rate(fixed), "fixed_ci95": list(wilson(sum(fixed), n)),
            "changed_again": k, "changed_rate": k / n if n else None,
            "median_lines": statistics.median([c["added"] for c in g]) if g else None,
            "reverted": sum(1 for c in g if c["reverted"]),
        }
    out["items"] = [items["pipeline"], items["other"]]
    if min(len(g) for g in groups.values()) >= MIN_GROUP:
        out["tests"] = compare([tuple(out["items"])])
    for c in sorted(groups["pipeline"], key=lambda c: -c["t"]):
        fixes = [commits[s]["subject"] for s, pipe in c["changed_by"].items() if not pipe]
        if fixes:
            out["examples"].append({"commit": c["subject"], "changed_by": fixes})
    return out


# ------------------------------------------------------------------ process evidence

def section(text, heading):
    m = re.search(rf"^#+ {re.escape(heading)}\s*\n(.*?)(?=^#+ |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else None


def parse_pr_body(body):
    """What the pipeline wrote into its pull request: verification, Ollama verdict,
    spec table and the number of concerns."""
    body = body or ""
    result = {"verification": None, "verdict": None, "met": 0, "partly": 0, "not_met": 0, "concerns": None}
    if re.search(r"Verification \*\*passed\*\*|\*\*Result: PASSED\*\*", body):
        result["verification"] = "passed"
    elif re.search(r"Verification \*\*failed\*\*|\*\*Result: FAILED\*\*", body):
        result["verification"] = "failed"
    verdict = section(body, "Verdict")
    if verdict:
        line = verdict.splitlines()[0]
        for label in ("Does not meet the spec", "Meets the spec with concerns", "Meets the spec"):
            if label.lower() in line.lower():
                result["verdict"] = label
                break
    spec = section(body, "Spec behaviours") or ""
    for row in re.findall(r"^\|\s*\d+\s*\|.*\|\s*$", spec, re.M):
        status = row.rstrip(" |").rsplit("|", 1)[-1]
        if "✅" in status:
            result["met"] += 1
        elif "❌" in status:
            result["not_met"] += 1
        elif "⚠" in status:
            result["partly"] += 1
    concerns = section(body, "Concerns")
    if concerns is not None:
        items = re.findall(r"^\s*(?:[-*]|\d+[.)])\s+\S", concerns, re.M)
        result["concerns"] = 0 if re.match(r"_?none\b", concerns.strip(), re.I) else max(len(items), 1)
    return result


def parse_build_log(text):
    """Phases logged in build-log.md and how many record a deviation from the plan."""
    phases = re.split(r"^## Phase\b", text or "", flags=re.M)[1:]
    deviating = 0
    for p in phases:
        m = re.search(r"^\s*[-*]?\s*\**Deviations?\**\s*:?\**\s*(.*?)(?=^\s*[-*]\s+\**[A-Z][\w ]*\**\s*:|^## |\Z)",
                      p, re.M | re.S | re.I)
        if m and not re.match(r"[\s_*`]*(none|no deviations?|n/a)\b", m.group(1), re.I):
            deviating += 1
    return {"phases": len(phases), "deviating": deviating}


def iso_ts(text):
    return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())


def phase_runs(slug):
    """SDLC Phase Check runs grouped by phase branch, oldest first; None when GitHub can't be read."""
    pages = gh_json(f"repos/{slug}/actions/workflows/sdlc-phase.yml/runs?per_page=100", paginate=True)
    if pages is None:
        return None
    runs = {}
    for page in pages or []:
        for r in page.get("workflow_runs", []):
            if r.get("head_branch", "").startswith("phase/") and r.get("conclusion") not in (None, "cancelled",
                                                                                            "skipped"):
                runs.setdefault(r["head_branch"], []).append((r["created_at"], r["conclusion"]))
    return {b: [c for _, c in sorted(v)] for b, v in runs.items()}


def process(repo, ref, slug, use_github):
    names = [p.rsplit("/", 1)[-1] for p in git(repo, "ls-tree", "--name-only", ref, "sdlc/features/",
                                                check=False).split()]
    github = bool(use_github and slug and gh_json(f"repos/{slug}/pulls?state=all&per_page=1") is not None)
    runs = (phase_runs(slug) or {}) if github else {}
    features = []
    for f in sorted(names):
        base = f"sdlc/features/{f}"
        plan = git(repo, "show", f"{ref}:{base}/plan.md", check=False)
        log = parse_build_log(git(repo, "show", f"{ref}:{base}/build-log.md", check=False))
        row = {"feature": f, "phases_planned": len(re.findall(r"^## Phase\b", plan, re.M)),
               "phases_logged": log["phases"], "phases_deviating": log["deviating"],
               "approved_tag": bool(git(repo, "rev-parse", "-q", "--verify", f"refs/tags/sdlc/{f}/approved",
                                        check=False).strip()),
               "pr": None}
        mine = {b: r for b, r in runs.items() if b.startswith(f"phase/{f}/")}
        row["phase_branches"] = len(mine)
        row["phase_first_green"] = sum(1 for r in mine.values() if r and r[0] == "success")
        row["phase_red_runs"] = sum(r.count("failure") for r in mine.values())
        if github:
            owner = slug.split("/")[0]
            pulls = gh_json(f"repos/{slug}/pulls?state=all&head={owner}:feature/{f}&per_page=10") or []
            if pulls:
                pr = sorted(pulls, key=lambda p: p["created_at"])[-1]
                row["pr"] = {"number": pr["number"], "url": pr["html_url"], "base": pr["base"]["ref"],
                             "merged": bool(pr.get("merged_at")), "state": pr["state"],
                             "created_at": pr["created_at"], **parse_pr_body(pr.get("body"))}
                frozen = git(repo, "for-each-ref", f"refs/tags/sdlc/{f}/approved",
                             "--format=%(taggerdate:unix)", check=False).strip()
                if frozen:
                    row["build_hours"] = round((iso_ts(pr["created_at"]) - int(frozen)) / 3600, 1)
        features.append(row)
    return features, github


def summarize_process(features):
    built = [f for f in features if f["phases_logged"]]
    prs = [f["pr"] for f in features if f["pr"]]
    verdicts = {}
    for p in prs:
        if p["verdict"]:
            verdicts[p["verdict"]] = verdicts.get(p["verdict"], 0) + 1
    branches = sum(f["phase_branches"] for f in features)
    builds = [f["build_hours"] for f in features if f.get("build_hours") is not None and f["build_hours"] >= 0]
    spec = [sum(p[k] for p in prs) for k in ("met", "partly", "not_met")]
    return {
        "features": len(features), "built": len(built), "with_pr": len(prs),
        "merged": sum(1 for p in prs if p["merged"]),
        "verification_passed": sum(1 for p in prs if p["verification"] == "passed"),
        "verification_known": sum(1 for p in prs if p["verification"]),
        "verdicts": verdicts, "spec_met": spec[0], "spec_partly": spec[1], "spec_not_met": spec[2],
        "concerns": [p["concerns"] for p in prs if p["concerns"] is not None],
        "phases_logged": sum(f["phases_logged"] for f in built),
        "phases_deviating": sum(f["phases_deviating"] for f in built),
        "phase_branches": branches, "phase_first_green": sum(f["phase_first_green"] for f in features),
        "phase_red_runs": sum(f["phase_red_runs"] for f in features),
        "median_build_hours": statistics.median(builds) if builds else None,
    }


# ------------------------------------------------------------------ report

def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


def share(k, n):
    return f"{k}/{n} ({k / n:.0%})" if n else "n/a"


def ci(pair, signed=False):
    fmt = "{:+.0%}" if signed else "{:.0%}"
    return f"{fmt.format(pair[0])} to {fmt.format(pair[1])}"


def test_lines(tests):
    """One line per measure: the difference, its interval and p."""
    labels = {"lines": "Non-test lines changed again", "fixed": "Commits later edited outside the pipeline"}
    return [f"- {labels[k]}: pipeline − other = {v['difference']:+.1%} (95% CI {ci(v['ci95'], True)}), "
            f"p = {v['p']:.3f}." for k, v in tests.items()]


def feature_table(features):
    rows = ["| Feature | Phases | Phase checks green first run | Verification | Ollama verdict | Spec met | "
            "Build hours |", "| :-- | --: | --: | :-- | :-- | --: | --: |"]
    for f in features:
        pr = f["pr"] or {}
        spec = pr.get("met", 0) + pr.get("partly", 0) + pr.get("not_met", 0)
        link = f"[{f['feature']}]({pr['url']})" if pr.get("url") else f["feature"]
        met = f"{pr['met']}/{spec}" if spec else "—"
        rows.append(f"| {link} | {f['phases_planned']} | {f['phase_first_green']}/{f['phase_branches']} | "
                    f"{pr.get('verification') or '—'} | {pr.get('verdict') or '—'} | {met} | "
                    f"{f.get('build_hours', '—')} |")
    return rows


def render(repos, pooled, window_days):
    out = ["# SDLC Pipeline report", ""]
    for r in repos:
        p, d = r["process_summary"], r["durability"]
        out += [f"## {r['slug'] or r['path']}", "", f"Default branch `{d['ref']}`, {d['commits']} commits.", "",
                "### Process evidence", "",
                f"- Features: {p['features']} designed, {p['built']} built"
                + (f", {p['with_pr']} with a pull request ({p['merged']} merged)." if r["github"] else "."),
                f"- Phases whose build log records a deviation from the plan: "
                f"{share(p['phases_deviating'], p['phases_logged'])}."]
        if r["github"]:
            out += [f"- Verification in the pull request: "
                    f"{share(p['verification_passed'], p['verification_known'])} passed.",
                    f"- SDLC Phase Check green on the first run: "
                    f"{share(p['phase_first_green'], p['phase_branches'])} phase branches; "
                    f"{p['phase_red_runs']} red runs in all."]
        else:
            out.append("- Pull requests and phase checks: not read (no GitHub API access to this repository), so "
                       "this section is from git alone.")
        spec_total = p["spec_met"] + p["spec_partly"] + p["spec_not_met"]
        if spec_total:
            out.append(f"- Spec behaviours in Ollama's review (advisory): {share(p['spec_met'], spec_total)} met, "
                       f"{p['spec_partly']} partly, {p['spec_not_met']} not met. Verdicts: "
                       + ", ".join(f"{k} {v}" for k, v in sorted(p["verdicts"].items())) + ".")
        if p["median_build_hours"] is not None:
            out.append(f"- Median build time, from the frozen design to the pull request: "
                       f"{p['median_build_hours']:.1f} hours.")
        if r["features"] and r["github"]:
            out += ["", "<details><summary>Each feature</summary>", "", *feature_table(r["features"]), "",
                    "</details>"]
        a, b = d["groups"]["pipeline"], d["groups"]["other"]
        out += ["", f"### Durability: what changed again within {window_days} days", "",
                "| | Pipeline | Other |", "| :-- | --: | --: |"]
        rows = [
            ("Commits measured", a["commits"], b["commits"]),
            ("**Non-test lines changed again**", f"**{pct(a['code_line_rate'])}** of {a['code_lines_added']}",
             f"**{pct(b['code_line_rate'])}** of {b['code_lines_added']}"),
            ("**Commits later edited by a change outside the pipeline**",
             f"**{pct(a['fixed_rate'])}** ({ci(a['fixed_ci95'])})", f"**{pct(b['fixed_rate'])}** ({ci(b['fixed_ci95'])})"),
            ("Commits changed again by any later change", pct(a["changed_rate"]), pct(b["changed_rate"])),
            ("Added lines that are tests", pct(a["test_share"]), pct(b["test_share"])),
            ("Median lines added per commit", a["median_lines"] or 0, b["median_lines"] or 0),
            ("Reverted", a["reverted"], b["reverted"]),
        ]
        out += [f"| {n} | {x} | {y} |" for n, x, y in rows]
        out.append("")
        if "tests" in d:
            out += test_lines(d["tests"])
        else:
            out.append(f"- Too few commits to test the difference (each group needs {MIN_GROUP}).")
        out.append(f"- {d['too_recent']} commits are younger than the window and aren't counted yet.")
        if d["examples"]:
            out += ["", "Pipeline commits later edited by a change outside the pipeline:", ""]
            out += [f"- `{e['commit'][:80]}` ← " + "; ".join(f"`{s[:80]}`" for s in e["changed_by"][:3])
                    for e in d["examples"][:10]]
        out.append("")
    if pooled:
        out += ["## All repositories together", "",
                f"{pooled['strata']} repositories with at least {MIN_GROUP} commits in each group: "
                f"{pooled['pipeline_commits']} pipeline and {pooled['other_commits']} other commits. Each "
                "repository is compared with itself, then the differences are pooled.", "",
                *test_lines(pooled["tests"]), ""]
    out += ["## How to read this", "",
            "- This is observational evidence, not proof. Pipeline commits are planned features; other commits "
            "include quick fixes and configuration. The same people and agents write both groups.",
            "- A line \"changed again\" was edited or deleted by a later commit from another feature or from "
            "outside the pipeline. That includes planned follow-up work, not only fixes. A later phase of the "
            "same feature doesn't count.",
            "- The commit measures grow with commit size: a big commit has more lines for a later change to touch. "
            "\"Changed again by any later change\" also counts the next pieces of an epic building on this one, so "
            "it isn't a fair comparison. \"Later edited by a change outside the pipeline\" is fairer, and when "
            "pipeline commits are the larger ones its bias works against them. \"Non-test lines changed again\" "
            "doesn't depend on size.",
            "- A pipeline commit has a subject that names a feature, or carries a feature's build-log.md. An epic "
            "squash-merged as one commit counts as one pipeline commit, including any fixes merged into the epic "
            "branch outside the pipeline.",
            "- \"Built\" counts features with a build log; \"build time\" runs from the design being frozen (its "
            "`approved` tag) to the feature's pull request.",
            "- p is the chance of a difference at least this large if being built by the pipeline made no "
            "difference. Below 0.05 is the usual bar; a small sample rarely reaches it.",
            "- Ollama's verdict and spec table are another model's opinion; verification and the phase checks are "
            "exit codes.", ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repos", nargs="+", help="full clones of the repositories to report on")
    ap.add_argument("--window-days", type=int, default=7)
    ap.add_argument("--no-github", action="store_true", help="git only: skip pull requests and phase checks")
    ap.add_argument("--json", help="also write every number to this file")
    args = ap.parse_args(argv)
    repos = []
    for path in args.repos:
        repo = Path(path).resolve()
        if git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
            raise SystemExit(f"{repo} is a shallow clone: run `git -C {repo} fetch --unshallow --tags` first.")
        slug = owner_repo(git(repo, "remote", "get-url", "origin", check=False))
        print(f"Measuring {slug or repo} ...", file=sys.stderr, flush=True)
        d = durability(repo, args.window_days)
        features, github = process(repo, d["ref"], slug, not args.no_github)
        repos.append({"path": str(repo), "slug": slug, "durability": d, "features": features, "github": github,
                      "process_summary": summarize_process(features)})
    pooled = None
    usable = [tuple(r["durability"]["items"]) for r in repos if "tests" in r["durability"]]
    if len(usable) >= 2:
        pooled = {"strata": len(usable), "tests": compare(usable),
                  "pipeline_commits": sum(len(a["fixed"]) for a, _ in usable),
                  "other_commits": sum(len(b["fixed"]) for _, b in usable)}
    if args.json:
        Path(args.json).write_text(json.dumps({"window_days": args.window_days, "repos": repos, "pooled": pooled},
                                              indent=1, default=str))
    print(render(repos, pooled, args.window_days))


if __name__ == "__main__":
    main()
