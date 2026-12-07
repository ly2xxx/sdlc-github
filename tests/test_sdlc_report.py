"""sdlc-github-report: commit classification, diff and body parsing, statistics, and a
durability run on a small repository built here."""
import os
import subprocess
import sys

import pytest

from conftest import SKILLS

sys.path.insert(0, str(SKILLS / "sdlc-github-report" / "scripts"))
import sdlc_report as r  # noqa: E402


# ------------------------------------------------------------------ classification

@pytest.mark.parametrize("subject, feature", [
    ("sdlc(001-hello-world): phase 2 (#12)", "001-hello-world"),
    ("026-scorecard-approval-piece-1-approval-work: Scorecard Approval Workflow (Piece 1) (#150)",
     "026-scorecard-approval-piece-1-approval-work"),
    ("Scorecard approval: a failed write never loses scores (#151)", ""),
    ("sdlc: send features to epic/x while the epic runs (#44)", ""),
    ("Revert \"sdlc(001-x): phase 1\"", ""),
])
def test_feature_of_reads_pipeline_subjects(subject, feature):
    assert r.feature_of(subject) == feature


@pytest.mark.parametrize("path, code, test", [
    ("app.py", True, False),
    ("tests/test_app.py", True, True),
    ("src/thing.test.ts", True, True),
    ("features/login.feature", True, True),
    ("Dockerfile", True, False),
    ("sdlc/features/001-x/plan.md", False, False),
    ("README.md", False, False),
    ("uv.lock", False, False),
    ("node_modules/x/index.js", False, False),
    ("data/scores.csv", False, False),
])
def test_code_and_test_paths(path, code, test):
    assert r.is_code(path) is code
    assert r.is_test(path) is test


@pytest.mark.parametrize("url, slug", [
    ("https://github.com/ly2xxx/gco", "ly2xxx/gco"),
    ("git@github.com:ly2xxx/gco.git", "ly2xxx/gco"),
    ("http://local_proxy@127.0.0.1:1234/git/ly2xxx/gco", "ly2xxx/gco"),
])
def test_owner_repo(url, slug):
    assert r.owner_repo(url) == slug


def test_parse_diff_reads_paths_hunks_renames_and_binaries():
    text = "\n".join([
        "diff --git a/old.py b/new.py", "similarity index 90%", "rename from old.py", "rename to new.py",
        "--- a/old.py", "+++ b/new.py", "@@ -3 +3 @@ def f():", "-x", "+y", "@@ -10,0 +11,2 @@", "+a", "+b",
        "diff --git a/img.png b/img.png", "Binary files a/img.png and b/img.png differ",
        "diff --git a/gone.py b/gone.py", "deleted file mode 100644", "--- a/gone.py", "+++ /dev/null",
        "@@ -1,4 +0,0 @@", "-1", "-2", "-3", "-4",
    ])
    files = r.parse_diff(text)
    assert [(f["old"], f["new"], f["binary"]) for f in files] == [
        ("old.py", "new.py", False), (None, None, True), ("gone.py", None, False)]
    assert files[0]["hunks"] == [(3, 1, 1), (10, 0, 2)]
    assert files[2]["hunks"] == [(1, 4, 0)]


# ------------------------------------------------------------------ statistics

def test_wilson_interval():
    lo, hi = r.wilson(5, 10)
    assert lo == pytest.approx(0.237, abs=0.001) and hi == pytest.approx(0.763, abs=0.001)
    assert r.wilson(0, 10)[0] == 0.0
    assert r.wilson(0, 0) == (0.0, 0.0)


def test_pooled_difference_is_the_plain_difference_for_one_repository():
    assert r.pooled_difference([([1, 0, 0, 0], [1, 1, 0, 0])], r.binary_rate) == pytest.approx(-0.25)


def test_pooled_difference_weights_each_repository_by_its_size():
    small = ([1], [0])                      # difference +1, weight 1*1/2
    large = ([0] * 10, [1] * 10)            # difference -1, weight 10*10/20
    assert r.pooled_difference([small, large], r.binary_rate) == pytest.approx((0.5 - 5) / 5.5)


def test_line_rate_is_a_ratio_of_sums():
    assert r.line_rate([(1, 10), (0, 90)]) == pytest.approx(0.01)
    assert r.line_rate([(0, 0)]) is None


def test_permutation_p_separates_different_groups_from_alike_ones():
    alike = [([0, 1] * 10, [1, 0] * 10)]
    apart = [([0] * 20, [1] * 20)]
    assert r.permutation_p(alike, r.binary_rate, rounds=500) > 0.5
    assert r.permutation_p(apart, r.binary_rate, rounds=500) < 0.01


def test_bootstrap_interval_contains_the_difference():
    groups = [([0] * 15 + [1] * 5, [0] * 5 + [1] * 15)]
    lo, hi = r.bootstrap_ci(groups, r.binary_rate, rounds=500)
    assert lo <= -0.5 <= hi < 0


# ------------------------------------------------------------------ pipeline text

PR_BODY = """Built from intent.md, frozen at `sdlc/001-x/approved`.

Verification **passed**. Review the code, then merge.

## Ollama review (advisory)

### Verdict
Meets the spec with concerns, because one path is untested.

### Spec behaviours

| # | Behaviour | Evidence in the diff | Status |
| :-- | :-- | :-- | :-- |
| 1 | It starts. | `app.py` | ✅ met |
| 2 | It stops. | `app.py` | ⚠️ partly met or untested |
| 3 | It flies. | none | ❌ not met |
| 4 | It lands. | `app.py` | ✅ met |

### Concerns
1. `app.py`: the stop path has no test.
2. `app.py`: a timeout is hard-coded.

### Outside the plan
None
"""


def test_parse_pr_body_reads_what_the_pipeline_wrote():
    assert r.parse_pr_body(PR_BODY) == {"verification": "passed", "verdict": "Meets the spec with concerns",
                                        "met": 2, "partly": 1, "not_met": 1, "concerns": 2}


def test_parse_pr_body_without_a_review():
    body = "# Verification: 001-x\n**Result: FAILED**\n"
    assert r.parse_pr_body(body)["verification"] == "failed"
    assert r.parse_pr_body(None) == {"verification": None, "verdict": None, "met": 0, "partly": 0,
                                     "not_met": 0, "concerns": None}
    assert r.parse_pr_body("### Concerns\nNone\n")["concerns"] == 0


def test_parse_build_log_counts_phases_that_deviate():
    log = """# Build log: 001-x

## Phase 1: Model

- Files: `app.py`.
- Verify: `pytest` — passed.
- Deviations: none.

## Phase 2: View

- Files: `view.py`.
- Deviations:
  - The plan's helper didn't exist, so the view builds the list itself.

## Phase 3: Wire

- Files: `main.py`.
- Deviations: `main` reads the port from the environment as well.
"""
    assert r.parse_build_log(log) == {"phases": 3, "deviating": 2}
    assert r.parse_build_log("") == {"phases": 0, "deviating": 0}


# ------------------------------------------------------------------ durability on a real repository

DAY = 86400
START = 1_700_000_000


def commit(repo, subject, files, day):
    for path, text in files.items():
        p = repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    env = {**os.environ, "GIT_AUTHOR_DATE": f"@{START + day * DAY}", "GIT_COMMITTER_DATE": f"@{START + day * DAY}",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", subject], check=True, env=env)


def lines(n, tag):
    return "".join(f"{tag} = {i}\n" for i in range(n))


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    commit(tmp_path, "Start the app", {"app.py": lines(10, "a")}, 0)
    commit(tmp_path, "sdlc(001-x): phase 1 (#1)", {
        "feature.py": lines(10, "f"), "tests/test_feature.py": lines(5, "t"),
        "sdlc/features/001-x/build-log.md": "## Phase 1: x\n"}, 1)
    # A later phase of the same feature edits its own lines: not counted.
    commit(tmp_path, "sdlc(001-x): phase 2 (#2)", {
        "feature.py": lines(9, "f") + "f = 'phase 2'\n", "sdlc/features/001-x/build-log.md": "## Phase 1: x\n## Phase 2: y\n"},
        2)
    # A fix made outside the pipeline edits two of the feature's lines and one of the app's.
    commit(tmp_path, "Fix the feature", {
        "feature.py": "fixed\nfixed\n" + "".join(lines(9, "f").splitlines(True)[2:]) + "f = 'phase 2'\n",
        "app.py": "fixed\n" + "".join(lines(10, "a").splitlines(True)[1:])}, 3)
    # An epic squash merge: a plain subject, but it carries a feature's build log.
    commit(tmp_path, "Epic: two pieces (#9)", {
        "epic.py": lines(4, "e"), "sdlc/features/002-y/build-log.md": "## Phase 1: z\n"}, 4)
    # Long after the window: edits the app's lines but doesn't count as rework.
    commit(tmp_path, "Tidy the app", {"app.py": "tidy\n" + "".join(lines(10, "a").splitlines(True)[1:])}, 40)
    return tmp_path


def test_durability_counts_changes_by_others_within_the_window(repo):
    commits = r.collect_commits(repo, "HEAD")
    r.measure_rework(repo, commits, 7 * DAY)
    by_subject = {c["subject"]: c for c in commits.values()}
    phase1 = by_subject["sdlc(001-x): phase 1 (#1)"]
    assert phase1["features"] == {"001-x"}
    assert phase1["added"] == 15 and phase1["tests"] == 5
    assert phase1["code_changed"] == 2                       # the fix, not phase 2
    assert list(phase1["changed_by"].values()) == [False]    # changed outside the pipeline
    assert by_subject["Epic: two pieces (#9)"]["features"] == {"002-y"}
    assert by_subject["Start the app"]["code_changed"] == 1  # the fix on day 3; the tidy-up is too late
    assert by_subject["Fix the feature"]["features"] == set()


def test_durability_summary_and_report(repo, capsys):
    d = r.durability(repo, 7)
    a, b = d["groups"]["pipeline"], d["groups"]["other"]
    assert (a["commits"], b["commits"]) == (3, 2)           # "Tidy the app" is younger than the window
    assert a["fixed_outside"] == 1 and b["fixed_outside"] == 1
    assert "tests" not in d                                 # too few commits to test
    r.main([str(repo), "--no-github"])
    out = capsys.readouterr().out
    assert "Too few commits to test the difference" in out
    assert "observational evidence, not proof" in out


def test_shallow_clones_are_refused(repo, tmp_path_factory):
    shallow = tmp_path_factory.mktemp("shallow") / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{repo}", str(shallow)], check=True)
    with pytest.raises(SystemExit, match="shallow clone"):
        r.main([str(shallow), "--no-github"])


def test_compare_pools_repositories_for_both_measures():
    one = ({"lines": [(1, 10)] * 12, "fixed": [0] * 12}, {"lines": [(5, 10)] * 12, "fixed": [1] * 12})
    two = ({"lines": [(0, 10)] * 10, "fixed": [0] * 10}, {"lines": [(2, 10)] * 10, "fixed": [1] * 6 + [0] * 4})
    result = r.compare([one, two])
    assert set(result) == {"lines", "fixed"}
    assert result["lines"]["difference"] == pytest.approx((6 * -0.4 + 5 * -0.2) / 11)
    assert result["fixed"]["difference"] == pytest.approx((6 * -1 + 5 * -0.6) / 11)
    assert result["fixed"]["p"] < 0.01
    assert result["fixed"]["ci95"][1] < 0
