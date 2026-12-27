"""A trace as a page that anyone can read on a phone.

The book's idea: OpenTelemetry (chapter 8), the half that shows a trace. The real tools (Jaeger and others) draw the spans
as bars on a time line and let you open each one.
Ours: plain Markdown, so it can be read in the summary of a GitHub run, in a chat and in a file. What a person should look
at comes first, and code picks it, not a model. Left out: searching, comparing runs, and drawing.
"""
from __future__ import annotations

import re
from datetime import datetime

from trace_record import Run, Span, Task

ENDED = {"success": "finished", "failure": "failed", "cancelled": "stopped", "timed_out": "ran out of time", "action_required": "waits for an approval",
         "in_progress": "still running", "queued": "waiting to start"}


def said(text: object, most: int = 600) -> str:
    """Words from outside, on one line, shown as they are: no tag, link, style or mention of their own."""
    text = " ".join(str(text).split())
    text = text if len(text) <= most else text[:most].rpartition(" ")[0] + " …"
    # What is in code letters stays so: nothing works inside them. Everything else loses its signs.
    return "".join(one if n % 2 else re.sub(r"([\\`*_\[\]#|~])", r"\\\1", one).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("@", "@\u200b")
                   for n, one in enumerate(re.split(r"(`[^`]+`)", text)))


def code(text: object) -> str:
    """A name in code letters."""
    return "`" + " ".join(str(text).split()).replace("`", "'") + "`"


def names(paths: list[str], most: int = 8) -> str:
    """Files in code letters, other parts of a question in plain ones."""
    return ", ".join(code(one) if re.search(r"[./]\w+(#[\w-]+)?$", one) else said(one[0].lower() + one[1:]) for one in paths[:most]) + (f" and {len(paths) - most} more" if len(paths) > most else "")


def count(number: int, word: str) -> str:
    return f"{number:,} {word}" + ("" if number == 1 else "s")


def clock(seconds: float) -> str:
    total = max(0, round(seconds))
    return f"{total // 3600}:{total // 60 % 60:02d}:{total % 60:02d}" if total >= 3600 else f"{total // 60}:{total % 60:02d}"


def took(span: Span) -> str:
    return clock((span.end_time - span.start_time).total_seconds()) if span.end_time else "?"


def inside(run: Run, parent: Span) -> list[Span]:
    return sorted((one for one in run.spans if one.parent_id == parent.span_id), key=lambda one: one.start_time)


def day(when: datetime) -> str:
    return f"{when.day} {when:%B %Y, %H:%M} UTC"


def link(text: str, address: str) -> str:
    return f"[{text}]({address})" if re.fullmatch(r"https://github\.com/[\w./#?=&%-]+", address) else text


# ---------------------------------------------------------------- the steps

def _plain(span: Span) -> bool:
    """Whether a step says nothing: a check that passed, or a gate that opened by itself within a minute."""
    quick = span.end_time and (span.end_time - span.start_time).total_seconds() < 60
    return span.status == "OK" and (span.name == "check" or span.name.startswith("✋") and bool(quick))


def _tree(run: Run) -> list[str]:
    """The run's steps with their times, each one under the step it belongs to."""
    whole = run.spans[0]
    lines = [(took(whole), "the run")]

    def add(parent: Span, before: str) -> None:
        steps: list[tuple[str, str, Span | None]] = [(took(one), one.name + {"ERROR": ": failed", "UNSET": ": stopped"}.get(one.status, ""), one)
                                                     for one in inside(run, parent) if not _plain(one)]
        refused = [rule for rule in parent.rules if not rule.passed and rule.name == "Complete plan"]
        if refused and len(steps) > 1:
            steps.insert(1, ("", "refused by the rules", None))
        for n, (time, name, span) in enumerate(steps):
            last = n == len(steps) - 1
            lines.append((time, f"{before}{'└' if last else '├'} {name}"))
            if span:
                add(span, before + ("   " if last else "│  "))

    add(whole, "")
    wide = max(len(time) for time, _ in lines)
    return ["```text", *(f"{time:>{wide}}  {name}".rstrip() for time, name in lines), "```"]


def why(run: Run) -> str:
    """In one sentence, why a run didn't get to its end."""
    for span in reversed(run.spans[1:]):
        failed = [rule for rule in span.rules if not rule.passed and rule.name != "Complete plan"]
        if span.status == "ERROR" and span.name != "check" and (failed or span.description):
            return f"“{said(span.name)}” failed. " + (" ".join(f"“{said(rule.name)}” found {said(rule.found)}." for rule in failed) or said(span.description))
    stopped = next((span for span in reversed(run.spans[1:]) if span.status == "UNSET"), None)
    return f"It was stopped by hand during “{said(stopped.name)}”." if run.conclusion == "cancelled" and stopped else ""


def _steps(task: Task) -> list[str]:
    out = ["## The steps", ""]
    for n, run in enumerate(task.runs, 1):
        whole = run.spans[0]
        first = next((one.attributes["from"] for one in run.spans if one.attributes.get("from")), "")
        if len(task.runs) > 1:
            out += [f"### Run {n} of {len(task.runs)}: {ENDED.get(run.conclusion, said(run.conclusion))}", ""]
        out += [f"{link('The run', run.run_url)} on {day(whole.start_time)}, started by {said(run.started_by)}" + (f", from {said(first)}." if first else "."), "", *_tree(run), ""]
        out += [why(run), ""] if why(run) else []
    return [*out, "GitHub takes some seconds to start a machine for each step. They are in a run's time, but in no step's.", ""]


# ---------------------------------------------------------------- what stands behind them

def _tries(task: Task) -> list[str]:
    out = []
    for n, run in enumerate(task.runs, 1):
        for span in run.spans:
            tries = [rule for rule in span.rules if rule.name == "Complete plan"]
            if any(not rule.passed for rule in tries):
                out += [f"**Run {n}, try {m}:** " + ("passed." if rule.passed else "refused. " + " ".join(map(said, rule.problems))) + "\n" for m, rule in enumerate(tries, 1)]
    return ["## The tries of the plan", "", "Code checks each plan. One with a problem is sent back to the model once.", "", *out] if out else []


def _rules(task: Task) -> list[str]:
    run = next((run for run in reversed(task.runs) if any(span.name == "5 verify" and span.rules for span in run.spans)), None)
    if not run:
        return []
    lines = [f"- {'✅' if rule.passed else '❌'} **{said(rule.name)}** needed {said(rule.needed)}, found {said(rule.found)}" + (f" ({names(rule.problems)})" if rule.problems else "")
             for span in run.spans if span.name in ("5 verify", "5 security scan") for rule in span.rules]
    return ["## The rules", "", "What code decided at the end, before the pull request." if len(task.runs) == 1 else f"What code decided at the end of run {task.runs.index(run) + 1}.", "", *lines, ""]


def _left_out(task: Task) -> list[str]:
    gone = [*task.missing, *(f"Run {n}: {one}" for n, run in enumerate(task.runs, 1) for one in run.missing)]
    return ["## What isn't here", "", *(f"- {said(one)}" for one in gone),
            "- The words of a refused plan, the tokens, and what the builder tried before each pull request: GitHub doesn't have them.", ""]


def page(task: Task) -> str:
    begin, end = task.runs[0].spans[0].start_time if task.runs else None, max((run.spans[0].end_time for run in task.runs if run.spans[0].end_time), default=None)
    waits = {"merged": "Built and merged.", "open": "The pull request is open.", "closed": "The pull request was closed without a merge.", "no pull request": "There is no pull request yet."}
    lines = [f"# How it was built: {said(task.title)}", "",
             f"**{waits[task.state]}** " + (f"{count(len(task.runs), 'run')} of the pipeline, {day(begin)}" + (f" to {day(end) if end.date() != begin.date() else format(end, '%H:%M')}" if end else "") + ". " if begin else "")
             + " · ".join(filter(None, [link("Pull request " + task.pull_request.rpartition("/")[2], task.pull_request) if task.pull_request else "", link("The documents", task.documents) if task.documents else ""])), "",
             *_steps(task), *_tries(task),
             *_rules(task),
             *_left_out(task)]
    return "\n".join(lines).rstrip() + "\n"
