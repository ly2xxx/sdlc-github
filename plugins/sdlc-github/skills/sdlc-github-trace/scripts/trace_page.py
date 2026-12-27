"""A trace as a page that anyone can read on a phone.

The book's idea: OpenTelemetry (chapter 8), the half that shows a trace. The real tools (Jaeger and others) draw the spans
as bars on a time line and let you open each one.
Ours: plain Markdown, so it can be read in the summary of a GitHub run, in a chat and in a file. What a person should look
at comes first, and code picks it, not a model. Left out: searching, comparing runs, and drawing.
"""
from __future__ import annotations

import re
from datetime import datetime

from trace_record import Call, Run, Span, Task

MODEL_STEPS = {"1 intent.md": "intent.md", "2 spec.md": "spec.md", "3 plan.md": "plan.md", "5 review": "the review"}
MOST = 8   # lines of a list that a phone still shows well
ENDED = {"success": "finished", "failure": "failed", "cancelled": "stopped", "timed_out": "ran out of time", "action_required": "waits for an approval",
         "in_progress": "still running", "queued": "waiting to start"}


def said(text: object, most: int = 600) -> str:
    """Words from outside, on one line, shown as they are: no tag, link, style or mention of their own."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", " ".join(str(text).split()))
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


def by_kind(paths: list[str]) -> list[str]:
    """Programs first, then their tests, then everything else: a reader looks for the program."""
    return sorted(paths, key=lambda path: (not program(path), not re.search(r"\.(py|m?[jt]sx?|go|rs|java|rb|sh)$", path), path))


def program(path: str) -> bool:
    return bool(re.search(r"\.(py|m?[jt]sx?|go|rs|java|rb|sh)$", path)) and not re.search(r"(^|/)(tests?|__tests__)/|(^|/)test_|[._](test|spec)\.", path)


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
    if not task.runs:
        return []
    out = ["## The steps", ""]
    for n, run in enumerate(task.runs, 1):
        whole = run.spans[0]
        first = next((one.attributes["from"] for one in run.spans if one.attributes.get("from")), "")
        if len(task.runs) > 1:
            out += [f"### Run {n} of {len(task.runs)}: {ENDED.get(run.conclusion, said(run.conclusion))}", ""]
        out += [f"{link('The run', run.run_url)} on {day(whole.start_time)}, started by {said(run.started_by)}" + (f", from {said(first)}." if first else "."), "", *_tree(run), ""]
        out += [why(run), ""] if why(run) else []
        for span in [one for one in task.between if one.parent_id is None and n < len(task.runs) and whole.start_time <= one.end_time <= task.runs[n].spans[0].start_time]:
            out += [f"Then {link(said(span.name), span.attributes['pull_request'])} was merged: {said(span.attributes['title'])}.", ""]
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


def _requirements(task: Task) -> list[str]:
    if not task.requirements:
        return []
    pulls = {str(span.attributes["phase"]): span.attributes["pull_request"] for run in task.runs for span in run.spans if span.attributes.get("phase")}
    out = ["## From each requirement to its check", "", "The plan says which phase delivers what. The review's verdict is a model's opinion; whether a test exists was looked up.", ""]
    for n, one in enumerate(task.requirements, 1):
        where = ", ".join(link(f"phase {number}", pulls.get(number, "")) for number in one.phases) or "the final verification"
        verdict = f"the review doubts {len(one.doubted)} of {len(one.behaviours)}: {', '.join(map(str, one.doubted))}" if one.doubted else "the review doubts nothing" if task.verdict else "no review"
        out.append(f"{n}. {said(one.text, 160)}  \n   {where}; {count(len(one.behaviours), 'behaviour')} of spec.md; {verdict}")
    if task.verdict:
        out += ["", f"**The review's verdict:** {said(task.verdict)}" + (f" It has {link(count(task.concerns, 'concern'), task.pull_request)}." if task.concerns else "")]
    if task.promises:
        lost = [one for one in task.promises if not one.found]
        out += ["", f"**Tests that the plan promised:** {len(task.promises) - len(lost)} of {len(task.promises)} exist under that name.", ""]
        out += [f"- Phase {said(one.phase)}: no {code(one.name)}" + (f"; the most similar is {code(one.closest)}" if one.closest else "") for one in lost[:MOST]]
        out += [f"- And {len(lost) - MOST} more, in trace.json."] if len(lost) > MOST else []
    return [*out, ""]


def _build(task: Task) -> list[str]:
    spans = [(run, span) for run in task.runs for span in run.spans if span.attributes.get("phase")] + [(None, span) for span in task.between if span.attributes.get("phase")]
    out = []
    for run, span in sorted(spans, key=lambda one: one[1].end_time):
        checked = inside(run, span) if run else [one for one in task.between if one.parent_id == span.span_id]
        failed = [one for one in checked if one.status == "ERROR"]
        tries = ("passed its check" + (f" after {count(len(failed), 'failed one')}" if failed else "")) if checked and checked[-1].status == "OK" else "its check failed" if failed else "no check"
        rule = next((rule for one in reversed(checked) for rule in one.rules if rule.name.startswith("Phase ")), None)
        out.append(f"- **{said(span.name).capitalize()}: {said(span.attributes['title'], 120)}.** {link('Pull request ' + str(span.attributes['pull_request']).rpartition('/')[2], span.attributes['pull_request'])}, {tries}" + (f": {said(rule.found.partition(': ')[2])}." if rule and rule.passed and ': ' in rule.found else "."))
        for one in failed:
            reason = one.description or " ".join(f"“{rule.name}” found {rule.found}" for rule in one.rules if not rule.passed)
            out.append(f"  - {link('A check failed', str(one.attributes['url']))}: {said(reason) or 'its log is gone'}.")
    return ["## The build", "", *out, ""] if out else []


def _rules(task: Task) -> list[str]:
    run = next((run for run in reversed(task.runs) if any(span.name == "5 verify" and span.rules for span in run.spans)), None)
    if not run:
        return []
    lines = [f"- {'✅' if rule.passed else '❌'} **{said(rule.name)}** needed {said(rule.needed)}, found {said(rule.found)}" + (f" ({names(rule.problems)})" if rule.problems else "")
             for span in run.spans if span.name in ("5 verify", "5 security scan") for rule in span.rules]
    return ["## The rules", "", "What code decided at the end, before the pull request." if len(task.runs) == 1 else f"What code decided at the end of run {task.runs.index(run) + 1}.", "", *lines, ""]


def questions(task: Task) -> list[tuple[int, str, Call]]:
    """The questions to the model: the run's number, what the answer was for, and the question. A second try had the same parts."""
    return [(n, MODEL_STEPS[span.name], one.call) for n, run in enumerate(task.runs, 1) for span in run.spans if span.name in MODEL_STEPS
            for one in inside(run, span)[:1] if one.call]


def _asked(task: Task) -> list[str]:
    out, last = [], {}
    for n, what, call in questions(task):
        last[what] = (n, call)
    for what, (n, call) in last.items():
        by = {shown: [part for part in call.parts if part.shown == shown] for shown in ("whole", "cut", "left out")}
        if not call.parts:
            continue
        total = sum(part.letters for part in call.parts)
        out.append(f"**{what[0].upper()}{what[1:]}**" + (f" (run {n})" if len(task.runs) > 1 else "") + f", by {code(call.model)}: {total:,} letters" + (" of changes." if what == "the review" else "."))
        out += ["", f"- Whole: {names([part.name for part in by['whole']], 12)}"] if by["whole"] else [""]
        out += [f"- Cut short: {names([part.name for part in by['cut']])}"] if by["cut"] else []
        out += [f"- **No room for:** {names(by_kind([part.name for part in by['left out']]), 12)}"] if by["left out"] else []
        out.append("")
    return ["## What the model was shown", "", "A question has room for a fixed number of letters. What doesn't fit is cut or left out.", "", *out] if out else []


def _left_out(task: Task) -> list[str]:
    gone = [*task.missing, *(f"Run {n}: {one}" for n, run in enumerate(task.runs, 1) for one in run.missing)]
    return ["## What isn't here", "", *(f"- {said(one)}" for one in gone),
            "- The words of a refused plan, the tokens, and what the builder tried before each pull request: GitHub doesn't have them.", ""]


# ---------------------------------------------------------------- what to read first

def first(task: Task, edits: list[tuple[str, str]], build_log: str, pull: dict | None) -> list[str]:
    """What a person should look at, the most important first. Only facts from the trace."""
    out = []
    checked = [span.attributes.get("checked_out") for run in task.runs for span in run.spans if span.name == "5 verify" and span.status == "OK"]
    if pull and checked and checked[-1] and checked[-1] != pull["head"]["sha"]:
        out.append(f"The pull request's last commit ({code(pull['head']['sha'][:7])}) isn't the one that was verified ({code(str(checked[-1])[:7])}).")
    if pull and not checked:
        out.append("No run of the pipeline verified this pull request.")
    for _, what, call in reversed(questions(task)):
        if what == "the review":
            lost = [part.name for part in call.parts if part.shown == "left out"]
            if lost:
                programs = sum(map(program, lost))
                kind = (", all program code" if programs > 1 else ", a program") if programs == len(lost) else f", {programs} of them program code" if programs else ""
                out.append(f"**The review never saw {len(lost)} of the {len(call.parts)} changed files{kind}:** {names(by_kind(lost), 5)}. The changes were cut at {sum(part.letters for part in call.parts):,} letters.")
            break
    for _, what, call in reversed(questions(task)):
        if what == "plan.md" and (lost := [part.name for part in call.parts if part.shown == "left out"]):
            out.append(f"The question for plan.md had no room for {count(len(lost), 'file')} that the documents name: {names(by_kind(lost), 3)}.")
            break
    for n, run in enumerate(task.runs, 1):
        if run.conclusion != "success" and why(run):
            out.append((f"Run {n} of {len(task.runs)}" if len(task.runs) > 1 else "The run") + f" {ENDED.get(run.conclusion, 'ended')}: {why(run)}")
    failed = [span for spans in [task.between, *(run.spans for run in task.runs)] for span in spans if span.name == "check" and span.status == "ERROR"]
    if failed:
        out.append(f"{count(len(failed), 'check')} of a phase failed before the merge.")
    refused = sum(1 for run in task.runs for span in run.spans for rule in span.rules if rule.name == "Complete plan" and not rule.passed)
    if refused:
        out.append(f"{count(refused, 'plan')} {'was' if refused == 1 else 'were'} refused by the rules.")
    doubted = {n for one in task.requirements for n in one.doubted}
    if doubted:
        out.append(f"The review doubts {len(doubted)} of {len({n for one in task.requirements for n in one.behaviours})} behaviours of the spec.")
    if lost := [one for one in task.promises if not one.found]:
        out.append(f"{count(len(lost), 'test')} that the plan promised {'has' if len(lost) == 1 else 'have'} another name or {'is' if len(lost) == 1 else 'are'} missing.")
    if edits:
        out.append("Changed by a person after the model wrote it: " + ", ".join(sorted({f"{name} by {said(who)}" for name, who in edits})) + ".")
    if deviations := len(re.findall(r"^- ", "\n".join(re.findall(r"^\**Deviations?\b.*?\n(.*?)(?=^#|\Z)", build_log, flags=re.M | re.S)), flags=re.M)):
        out.append(f"The builder noted {count(deviations, 'deviation')} from the plan in the build log.")
    return out


def page(task: Task) -> str:
    begin, end = task.runs[0].spans[0].start_time if task.runs else None, max((run.spans[0].end_time for run in task.runs if run.spans[0].end_time), default=None)
    waits = {"merged": "Built and merged.", "open": "The pull request is open.", "closed": "The pull request was closed without a merge.", "no pull request": "There is no pull request yet."}
    lines = [f"# How it was built: {said(task.title)}", "",
             f"**{waits[task.state]}** " + (f"{count(len(task.runs), 'run')} of the pipeline, {day(begin)}" + (f" to {day(end) if end.date() != begin.date() else format(end, '%H:%M')}" if end else "") + ". " if begin else "")
             + " · ".join(filter(None, [link("Pull request " + task.pull_request.rpartition("/")[2], task.pull_request) if task.pull_request else "", link("The documents", task.documents) if task.documents else ""])), "",
             "## Read these first", "", *(f"- {one}" for one in task.first or ["Nothing stands out: every step passed at the first try."]), "",
             *_steps(task), *_tries(task),
             *_requirements(task),
             *_build(task),
             *_rules(task),
             *_asked(task),
             *_left_out(task)]
    return "\n".join(lines).rstrip() + "\n"
