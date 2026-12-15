#!/usr/bin/env python3
"""Score a QA run from 0 to 100 with a fixed formula, and explain every point lost.

    qa_score.py qa.json [--gate 75] [--json]

qa.json is `templates/qa.json` beside the skill, filled in from the checks the QA run
made. Each category starts at its maximum and loses points per finding:

    tests        25   passed 25; each failing test -10; no test suite 5; not run 0
    tdd          10   each changed source file with no test change -4   (diff targets only)
    static       15   each lint error -5; each 25 warnings -1 (at most -5); no linter 5; not run 0
    typescript   10   each type error -2                                (only when the code has TypeScript)
    review       20   important -8, pre_existing -3, nit -1; not run 0
    security     20   high -12, medium -5, low -1; not run 0

A category whose status is not_applicable or not_assessed leaves the total; the score is
the points earned out of the points that apply, scaled to 100. A check that could not
run ("not_run") stays in and scores 0: not running is never a pass.

Caps: a failing or unrun test suite, or a high security finding, caps the score at 59;
an important review finding caps it at 74.

Prints the report as Markdown (with --json, a one-line summary for the tracking issue).
Exits 0 when the score reaches --gate, 1 below it, 2 when qa.json can't be read.
Standard library only.
"""
import argparse
import json
import sys
from pathlib import Path

EXCLUDED = ("not_applicable", "not_assessed")
REVIEW_COST = {"important": 8, "pre_existing": 3, "nit": 1}
SECURITY_COST = {"high": 12, "medium": 5, "low": 1}
GRADES = [(90, "A", "ready"), (75, "B", "ready with notes"), (60, "C", "fix before merge"), (0, "D", "blocked")]
TITLES = {"tests": "Tests", "tdd": "Changes have tests", "static": "Static checks",
          "typescript": "TypeScript", "review": "Code review", "security": "Security"}


def _n(section, key):
    value = section.get(key, 0)
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def score_tests(s):
    status = s.get("status")
    failed = _n(s, "failed")
    if status == "passed":
        return 25, [f"{_n(s, 'passed')} passed, {_n(s, 'skipped')} skipped"]
    if status == "failed":
        return max(0, 25 - 10 * max(failed, 1)), [f"{_plural(max(failed, 1), 'failing test')}: -10 each"]
    if status == "no_tests":
        return 5, ["no test suite found: 5 of 25"]
    return 0, [f"tests not run: {s.get('note') or 'no reason given'}"]


def score_tdd(s):
    untested = [str(f) for f in s.get("untested", [])]
    if not untested:
        return 10, [f"every changed source file has a test change ({len(s.get('changed_source', []))} files)"]
    return max(0, 10 - 4 * len(untested)), [f"no test change for {', '.join(untested)}: -4 each"]


def score_static(s):
    status = s.get("status")
    if status == "no_linter":
        return 5, ["no linter configured: 5 of 15"]
    if status != "assessed":
        return 0, [f"static checks not run: {s.get('note') or 'no reason given'}"]
    errors, warnings = _n(s, "errors"), _n(s, "warnings")
    lost = 5 * errors + min(5, warnings // 25)
    why = [f"{_plural(errors, 'error')} (-5 each), {_plural(warnings, 'warning')} (-1 per 25, at most -5)"]
    return max(0, 15 - lost), why


def score_typescript(s):
    errors = _n(s, "errors")
    via = s.get("via") or "type check"
    return max(0, 10 - 2 * errors), [f"{_plural(errors, 'type error')} from {via}: -2 each"]


def _findings_score(s, maximum, cost, label):
    if s.get("status") != "assessed":
        return 0, [f"{label} not run: {s.get('note') or 'no reason given'}"]
    counts = {k: 0 for k in cost}
    for f in s.get("findings", []):
        sev = f.get("severity")
        if sev not in cost:
            raise ValueError(f"{label} finding with unknown severity {sev!r}")
        counts[sev] += 1
    lost = sum(cost[k] * counts[k] for k in cost)
    if not lost:
        return maximum, [f"no {label} findings"]
    why = ", ".join(f"{counts[k]} {k} (-{cost[k]})" for k in cost if counts[k])
    return max(0, maximum - lost), [why]


def score(qa):
    rows, caps = [], []
    plan = [("tests", 25, score_tests), ("tdd", 10, score_tdd), ("static", 15, score_static),
            ("typescript", 10, score_typescript),
            ("review", 20, lambda s: _findings_score(s, 20, REVIEW_COST, "review")),
            ("security", 20, lambda s: _findings_score(s, 20, SECURITY_COST, "security"))]
    earned = applicable = 0
    for key, maximum, fn in plan:
        section = qa.get(key) or {}
        status = section.get("status")
        if status is None:
            raise ValueError(f"{key}: no status")
        if status in EXCLUDED:
            rows.append((key, None, maximum, [f"{status.replace('_', ' ')}: {section.get('note') or 'no reason given'}"]))
            continue
        points, why = fn(section)
        rows.append((key, points, maximum, why))
        earned += points
        applicable += maximum
    total = round(100 * earned / applicable) if applicable else 0

    tests = qa["tests"].get("status")
    if tests in ("failed", "not_run"):
        caps.append((59, "the test suite failed" if tests == "failed" else "the test suite was not run"))
    if any(f.get("severity") == "high" for f in (qa.get("security") or {}).get("findings", [])):
        caps.append((59, "a high security finding"))
    if any(f.get("severity") == "important" for f in (qa.get("review") or {}).get("findings", [])):
        caps.append((74, "an important review finding"))
    uncapped = total
    for cap, _ in caps:
        total = min(total, cap)
    letter, meaning = next((g, m) for floor, g, m in GRADES if total >= floor)
    return {"score": total, "uncapped": uncapped, "grade": letter, "meaning": meaning,
            "rows": rows, "caps": caps, "earned": earned, "applicable": applicable}


def markdown(qa, r, gate):
    head = f"**QA score: {r['score']}/100, grade {r['grade']} ({r['meaning']})**"
    target = " · ".join(str(qa[k]) for k in ("repository", "target", "commit") if qa.get(k))
    lines = [head, "", target, "", "| Category | Points | Why |", "| :-- | --: | :-- |"]
    for key, points, maximum, why in r["rows"]:
        shown = "n/a" if points is None else f"{points}/{maximum}"
        lines.append(f"| {TITLES[key]} | {shown} | {'; '.join(why)} |")
    lines.append("")
    lines.append(f"Earned {r['earned']} of {r['applicable']} applicable points = {r['uncapped']}/100.")
    for cap, reason in r["caps"]:
        lines.append(f"Capped at {cap}: {reason}.")
    lines.append(f"Gate {gate}: {'pass' if r['score'] >= gate else 'fail'}.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("qa")
    ap.add_argument("--gate", type=int, default=75)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        qa = json.loads(Path(args.qa).read_text())
        r = score(qa)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"qa_score: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"target": qa.get("target"), "commit": qa.get("commit"), "run_at": qa.get("run_at"),
                          "score": r["score"], "grade": r["grade"]}, ensure_ascii=False))
    else:
        print(markdown(qa, r, args.gate))
    return 0 if r["score"] >= args.gate else 1


if __name__ == "__main__":
    sys.exit(main())
