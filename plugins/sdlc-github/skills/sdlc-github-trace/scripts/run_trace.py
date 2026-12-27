#!/usr/bin/env python3
"""How a feature was built by the SDLC Pipeline, from what GitHub keeps. It only reads.

    run_trace.py 83 --repo owner/name            a pull request, or the `sdlc` issue that began it
    run_trace.py https://github.com/owner/name/actions/runs/123    the feature that a run worked on
    run_trace.py 009 --repo owner/name           a feature, by its number or name
    run_trace.py --from trace.json               the page again, from a trace that was saved

Writes how-it-was-built.md, a page to read, and trace.json, the same as data, into the folder --out.
It needs Python 3.11 and GitHub's program gh, signed in. Every request it makes is a GET.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import trace_asked
import trace_evidence
import trace_page
import trace_record
import trace_run
import trace_task
from trace_github import GitHub, Unavailable
from trace_run import when

HOUR = timedelta(hours=1)


class NotFound(Exception):
    """The target isn't something that the pipeline built. Its text is for the person who asked."""


def feature_of(github: GitHub, run: dict) -> str:
    try:
        return trace_task.feature_of(github, run)
    except Unavailable as why:
        raise NotFound(f"The log of run {run['id']} can't be read, and only it says which feature was worked on: {why}.") from None


def target(github: GitHub, text: str) -> tuple[str, dict | None]:
    """The feature that somebody means, and the run if they named one. An issue's title may say "Trace 83"."""
    text = re.sub(r"^\s*trace\b[\s:]*", "", text, flags=re.I).strip()
    if found := re.search(r"/actions/runs/(\d+)", text) or re.fullmatch(r"(\d{8,})", text):
        run = github.json(f"actions/runs/{found[1]}")
        if branch := re.match(r"(?:feature|phase)/([^/]+)", run["head_branch"] or ""):
            return branch[1], None   # the check of a phase
        if run["workflow_id"] != trace_task.workflow(github):
            raise NotFound(f"Run {found[1]} is one of “{run['name']}”, not of the SDLC Pipeline.")
        if run["conclusion"] == "skipped":
            raise NotFound(f"Run {found[1]} was skipped: it had nothing to do.")
        return feature_of(github, run), run
    if found := re.search(r"/(?:pull|issues)/(\d+)", text) or re.fullmatch(r"#?([1-9]\d*)", text):
        try:
            issue = github.json(f"issues/{found[1]}")
        except Unavailable as why:
            raise NotFound(f"Number {found[1]} in {github.repository}: {why}.") from None
        if "pull_request" not in issue:
            at = when(issue["created_at"])
            for run in github.every(f"actions/workflows/{trace_task.workflow(github)}/runs", "workflow_runs", event="issues"):
                if timedelta(0) <= when(run["created_at"]) - at < HOUR and issue["title"] in run["display_title"] and (feature := feature_of(github, run)):
                    return feature, run
            raise NotFound(f"No run of the pipeline was found that issue {found[1]} began.")
        pull = github.json(f"pulls/{found[1]}")
        for branch in (pull["head"]["ref"], pull["base"]["ref"]):
            if feature := re.match(r"(?:feature|phase)/([^/]+)", branch):
                return feature[1], None
        raise NotFound(f"The pipeline didn't build pull request {found[1]}: its branch is {pull['head']['ref']}, not feature/….")
    names = [one["name"] for one in github.json("contents/sdlc/features") if one["type"] == "dir"]
    names += [one["ref"].removeprefix("refs/heads/feature/") for one in github.json("git/matching-refs/heads/feature/")]
    fits = sorted({name for name in names if name == text or name.startswith(f"{text}-")})
    if len(fits) != 1:
        raise NotFound(f"{'No feature' if not fits else 'More than one feature'} fits {text!r}" + (f": {', '.join(fits)}" if fits else ""))
    return fits[0], None


def trace(github: GitHub, text: str) -> trace_record.Task:
    feature, named = target(github, text)
    pulls = github.every("pulls", head=f"{github.repository.partition('/')[0]}:feature/{feature}", state="all") if feature else []
    pull = next((one for one in pulls if one["merged_at"]), next(iter(pulls), None))
    ref = pull["head"]["sha"] if pull else f"feature/{feature}"
    missing: list[str] = []

    def file(name: str, at: str) -> str:
        try:
            return github.file(name, at)
        except Unavailable as why:
            missing.append(f"`{name}`: {why}")
            return ""

    folder = f"sdlc/features/{feature}"
    try:
        commits = github.every("commits", sha=ref, path=folder) if feature else []
    except Unavailable:
        commits = []   # a run that failed before the first document leaves no branch
    if commits:
        start = when(commits[-1]["commit"]["committer"]["date"]) - HOUR
        end = when(pull["closed_at"]) + HOUR if pull and pull["closed_at"] else datetime.now(timezone.utc)
        found = trace_task.runs_of(github, feature, start, end, missing)
    elif named:
        found = [named]
    else:
        raise NotFound(f"There are no documents of {feature} in {github.repository}.")
    with ThreadPoolExecutor(4) as pool:
        runs = list(pool.map(lambda one: trace_run.read(github, *one), [(run, attempt) for run in found for attempt in range(1, run["run_attempt"] + 1)]))
    between = trace_task.with_phases(github, runs, trace_task.phase_pulls(github, feature)) if commits else []
    title = re.search(r"^# Intent:\s*(.+)$", file(f"{folder}/intent.md", ref), flags=re.M) if commits else None
    merged = bool(pull and pull["merged_at"])
    task = trace_record.Task(github.repository, feature, title[1].strip() if title else feature or found[0]["display_title"],
                             f"https://github.com/{github.repository}/tree/{'HEAD' if merged else ref}/{folder}" if commits else "",
                             pull["html_url"] if pull else "", "merged" if merged else pull["state"] if pull else "no pull request",
                             runs, between, missing=missing)
    if commits:
        asked(github, task, found, commits, missing)
        evidence(github, task, file(f"{folder}/plan.md", ref), pull, found)
        task.first = trace_page.first(task, trace_task.edited(github, folder, ref), file(f"{folder}/build-log.md", ref), pull)
    else:
        task.first = trace_page.first(task, [], "", None)
    return task


BROKEN = (Unavailable, OSError, ValueError, StopIteration, trace_asked.subprocess.TimeoutExpired, trace_asked.tarfile.TarError)


def asked(github: GitHub, task: trace_record.Task, found: list[dict], commits: list[dict], missing: list[str]) -> None:
    """The parts of each question for the three documents, worked out again."""
    by_url = {run["html_url"]: run for run in found}
    for run in task.runs:
        stages = [span for span in run.spans if span.attributes.get("command") == "stage" and any(one.parent_id == span.span_id for one in run.spans)]
        try:
            with tempfile.TemporaryDirectory() as folder:
                script = tree = None
                for span in stages:
                    name, at = span.attributes["stage"], f"sdlc/features/{task.feature}"
                    made = next((one for one in commits if one["commit"]["message"].startswith(f"sdlc({task.feature}): {name}\n") and
                                 span.start_time <= when(one["commit"]["committer"]["date"]) <= span.end_time + timedelta(minutes=1)), None)
                    if not made:
                        continue
                    before = made["parents"][0]["sha"]
                    if not tree:
                        script = trace_asked.pipeline(by_url[run.run_url], Path(folder, "pipeline"))
                        tree = trace_asked.unpack(github.archive(before), Path(folder, "repository"))
                    for one in ("intent.md", "spec.md", "plan.md"):
                        there = tree / at / one
                        try:
                            text = github.file(f"{at}/{one}", before)
                            there.parent.mkdir(parents=True, exist_ok=True)
                            there.write_text(text, encoding="utf-8")
                        except Unavailable:
                            there.unlink(missing_ok=True)
                    parts = trace_asked.parts(script, tree, name, at, span.attributes)
                    for one in run.spans:
                        if one.parent_id == span.span_id and one.call:
                            one.call.parts = parts
        except BROKEN as why:
            missing.append(f"What the model was shown for the documents: {why}")


def reviewed(run: dict, diff: str, folder: str, budget: int) -> list[trace_record.Part]:
    """What the review of a run saw of each changed file. For a long change, the pipeline that this run used is asked."""
    changes = trace_evidence.changes(diff, folder)
    if len(changes) > budget:
        with tempfile.TemporaryDirectory() as at:
            chosen = trace_asked.review(trace_asked.pipeline(run, Path(at)), changes, budget)
        if chosen:
            return trace_evidence.chosen(*chosen)
    return trace_evidence.shown(diff, folder, budget)


def evidence(github: GitHub, task: trace_record.Task, plan: str, pull: dict | None, found: list[dict]) -> None:
    """What stands behind each requirement, from the last run that got that far."""
    folder, diff, head = f"sdlc/features/{task.feature}", "", ""
    by_url = {run["html_url"]: run for run in found}
    for run in task.runs:
        base = pull["base"]["sha"] if pull else next(one["head_sha"] for one in found if one["html_url"] == run.run_url)
        for span in run.spans:
            if span.name == "5 review" and span.attributes.get("checked_out"):
                head = span.attributes["checked_out"]
                try:
                    diff = github.diff(base, head)
                    for one in run.spans:
                        if one.parent_id == span.span_id and one.call:
                            one.call.parts = reviewed(by_url[run.run_url], diff, folder, int(span.attributes.get("max_context_chars") or 60000))
                except BROKEN as why:
                    task.missing.append(f"What the review was shown: {why}")
    head = head or (pull["head"]["sha"] if pull else f"feature/{task.feature}")
    review = next((span.attributes["said"] for run in reversed(task.runs) for span in run.spans if span.name == "5 review" and span.attributes.get("said")), "")
    task.requirements = trace_evidence.requirements(plan, review)
    task.verdict = " ".join(trace_evidence.section(review, "Verdict").split())
    task.concerns = len(re.findall(r"^- ", trace_evidence.section(review, "Concerns"), flags=re.M))
    paths = {path for path in re.findall(r"`([\w./-]*test[\w./-]*\.\w+)(?:::[\w:]+)?`", plan)} | {part for part in re.findall(r"^diff --git a/(\S*test\S*) b/", diff, flags=re.M)}
    files = {}
    for path in sorted(paths):
        try:
            files[path] = github.file(path, head)
        except Unavailable:
            continue
    task.promises = trace_evidence.promises(plan, files) if files else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", help="a pull request, an issue, a run or a feature: its number, name or address")
    ap.add_argument("--repo", default="", help="owner/name; not needed with an address")
    ap.add_argument("--out", type=Path, help="the folder to write to; a new temporary one when left out")
    ap.add_argument("--from", dest="saved", type=Path, help="a trace.json that was saved")
    args = ap.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="sdlc-trace-"))
    out.mkdir(parents=True, exist_ok=True)
    page = out / "how-it-was-built.md"
    if args.saved:
        task = trace_record.load(args.saved.read_text(encoding="utf-8"))
    else:
        address = re.match(r"https://github\.com/([\w.-]+/[\w.-]+)/", args.target or "")
        if not args.target or not (address or args.repo):
            ap.error("say what to trace, and in which --repo unless it is an address")
        try:
            github = GitHub(address[1] if address else args.repo)
            task = trace(github, args.target)
            print(f"{github.requests} requests to GitHub, all of them GET")
        except (NotFound, Unavailable) as why:
            print(f"No trace: {why}", file=sys.stderr)
            page.write_text(f"# No trace\n\n{trace_page.said(why)}\n", encoding="utf-8")
            return 1
    page.write_text(trace_page.page(task), encoding="utf-8")
    (out / "trace.json").write_text(trace_record.dump(task), encoding="utf-8")
    print(f"{page}\n{out / 'trace.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
