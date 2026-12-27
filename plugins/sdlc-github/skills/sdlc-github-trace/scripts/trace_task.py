"""A feature's whole way: which runs worked on it, what each one did, and why the next one was needed.

The book's idea: Temporal (chapter 9). A long task outlives the machine that works on it: it waits for people, a step
fails, it is taken up again, and its history says at any time how far it came and why.
Ours: the pipeline has no such engine. Its history is spread over runs, branches and pull requests, so this puts it
together afterwards, in the order it happened. The real Temporal would also do the carrying on.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import trace_run
from trace_github import GitHub, Unavailable
from trace_record import Run, Span, new_id
from trace_run import when


def workflow(github: GitHub, phase: bool = False) -> int:
    """The pipeline's caller in this repository, or the one of its phase check. Both may have any name with "sdlc" in it."""
    there = {one["path"].rpartition("/")[2]: one["id"] for one in github.every("actions/workflows", "workflows")}
    usual = "sdlc-phase.yml" if phase else "sdlc.yml"
    for name in [usual, *sorted(there)]:
        if name in there and (name == usual or "sdlc" in name and "trace" not in name and "qa" not in name and ("phase" in name) == phase):
            return there[name]
    raise Unavailable("this repository has no workflow of the SDLC Pipeline")


def feature_of(github: GitHub, run: dict) -> str:
    """The feature that a run worked on, "" when it never found one. Only the log of its first job says it."""
    jobs = github.every(f"actions/runs/{run['id']}/jobs", "jobs")
    first = next((job for job in jobs if job["name"].endswith("Resolve the feature") and job["conclusion"] == "success"), None)
    found = re.search(r"^\S+ Feature (\S+) on \S+ starting at", github.log(first["id"]), flags=re.M) if first else None
    return found[1] if found else ""


def runs_of(github: GitHub, feature: str, start: datetime, end: datetime, missing: list[str]) -> list[dict]:
    """The runs that worked on a feature, the first one first. `missing` gets what couldn't be read."""
    every = [run for run in github.every(f"actions/workflows/{workflow(github)}/runs", "workflow_runs")
             if run["conclusion"] != "skipped" and start <= when(run["created_at"]) <= end]
    gone: list[str] = []

    def name(run: dict) -> str:
        try:
            return feature_of(github, run)
        except Unavailable as why:
            gone.append(str(why))
            return ""

    with ThreadPoolExecutor(8) as pool:
        named = list(pool.map(name, every))
    for why in sorted(set(gone)):
        number = gone.count(why)
        missing.append(f"{number} run{'s' if number > 1 else ''} of the pipeline from that time, because the log can't be read: {why}. "
                       "So it isn't known whether this feature was worked on there.")
    return sorted((run for run, name in zip(every, named) if name == feature), key=lambda run: run["created_at"])


def phase_pulls(github: GitHub, feature: str) -> list[dict]:
    """The merged pull requests into the feature's branch: its phases, and later fixes."""
    pulls = github.every("pulls", base=f"feature/{feature}", state="all")
    return sorted((one for one in pulls if one["merged_at"]), key=lambda one: one["merged_at"])


def checks(github: GitHub, pull: dict, parent: Span) -> list[Span]:
    """The phase checks of one pull request, each a run of its own."""
    out = []
    for run in reversed(github.every(f"actions/workflows/{workflow(github, phase=True)}/runs", "workflow_runs", branch=pull["head"]["ref"])):
        # A branch can be used again for a fix, so only the checks of this pull request's time count.
        if run["conclusion"] in ("skipped", None) or not pull["created_at"] <= run["created_at"] <= pull["merged_at"]:
            continue
        read = trace_run.read(github, run)
        job = next((one for one in read.spans[1:] if one.rules or one.description), read.spans[0])
        out.append(Span("check", new_id(16, run["id"]), parent.span_id, read.spans[0].start_time, read.spans[0].end_time, read.spans[0].status,
                        job.description, {"url": run["html_url"]}, rules=job.rules))
    return out


def phase(github: GitHub, pull: dict, parent_id: str | None, start: datetime) -> list[Span]:
    """One pull request into the feature's branch, with its checks. It begins where the one before it ended."""
    number = pull["head"]["ref"].rpartition("/")[2]
    title = re.sub(r"^\S+: (phase \S+ - )?", "", pull["title"])
    span = Span(f"phase {number}" if number[:1].isdigit() else "a fix", new_id(16, "pull", pull["number"]), parent_id, start, when(pull["merged_at"]), "OK",
                attributes={"phase": number, "title": title, "pull_request": pull["html_url"], "opened": pull["created_at"]})
    return [span, *checks(github, pull, span)]


def with_phases(github: GitHub, runs: list[Run], pulls: list[dict]) -> list[Span]:
    """Puts each pull request into the run that waited for it. What was merged while no run waited is returned."""
    left = []
    with ThreadPoolExecutor(4) as pool:
        made = list(pool.map(lambda pull: phase(github, pull, None, when(pull["created_at"])), pulls))
    for spans in made:
        merged = spans[0].end_time
        for run in reversed(runs):   # two runs can wait at the same time; the later one is the one that goes on
            build = next((one for one in run.spans if one.name == "4 the build"), None)
            if build and build.end_time and build.start_time <= merged <= build.end_time + timedelta(seconds=5):
                before = [one.end_time for one in run.spans if one.parent_id == build.span_id and one.end_time]
                spans[0].parent_id, spans[0].start_time = build.span_id, max([build.start_time, *before])
                run.spans += spans
                break
        else:
            left.append(spans[0])
            left += spans[1:]
    return left


def edited(github: GitHub, folder: str, ref: str) -> list[tuple[str, str]]:
    """Who changed intent.md, spec.md or plan.md after the model wrote it: the document and the name. The bot doesn't count."""
    out = []
    for name in ("intent.md", "spec.md", "plan.md"):
        for one in github.every("commits", sha=ref, path=f"{folder}/{name}"):
            if not one["commit"]["message"].startswith("sdlc(") or not one["commit"]["author"]["name"].endswith("[bot]"):
                out.append((name, one["commit"]["author"]["name"]))
    return out
