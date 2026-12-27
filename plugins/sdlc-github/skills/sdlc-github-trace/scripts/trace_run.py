"""One run of the pipeline as one trace.

The book's idea: OpenTelemetry (chapter 8). A run is one trace; each step in it is a span with a start, an end, a status,
and the step it belongs to, so that time and failures can be followed from the whole down to one question.
Ours: the real thing has the program itself report its steps while it runs. This reads them afterwards from what GitHub
keeps of a run, its jobs and their logs, so the pipeline doesn't know about it and can't be broken by it. What it adds:
exact times in small steps, and tools that search and draw traces (Jaeger).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import trace_rules
from trace_github import GitHub, Unavailable
from trace_record import Call, Event, Run, Span, new_id

SETTINGS = ("STAGE", "SDLC_IDEA", "SDLC_FEATURE", "SDLC_DESIGN", "SDLC_START", "SDLC_BUILDER", "BASE_REF", "FEATURES_DIR",
            "MAX_CONTEXT_CHARS", "TEST_COMMAND", "INSTALL_COMMAND", "ACTOR")   # the only ones that are read
STATUS = {"success": "OK", "failure": "ERROR", "timed_out": "ERROR", "startup_failure": "ERROR"}


@dataclass
class Command:
    """What one command of the pipeline's script said in a job's log."""
    name: str
    settings: dict[str, str]
    lines: list[tuple[datetime, str]]
    start: datetime
    end: datetime
    ok: bool

    @property
    def text(self) -> str:
        return "\n".join(line for _, line in self.lines)


def when(text: str) -> datetime:
    """GitHub's times: whole seconds in its lists, seven decimals in its logs."""
    return datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", text).replace("Z", "+00:00"))


def commands(log: str) -> list[Command]:
    """The commands of the pipeline's scripts in a job's log, without what GitHub and other steps wrote."""
    lines = []
    for line in log.lstrip("\ufeff").splitlines():
        stamp, _, text = line.partition(" ")
        if re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:.]+Z", stamp):
            lines.append((when(stamp), text))
    out, n = [], 0
    while n < len(lines):
        script = re.match(r'##\[group\]Run python3 "\$GITHUB_ACTION_PATH/(\w+)\.py"', lines[n][1])
        n += 1
        if not script:
            continue
        settings, start = {}, lines[n - 1][0]
        while n < len(lines) and lines[n][1] != "##[endgroup]":
            name, _, value = lines[n][1].strip().partition(": ")
            settings[name.rstrip(":")] = value
            n += 1
        first = n = n + 1
        while n < len(lines) and not lines[n][1].startswith(("##[end-action ", "##[group]Run ", "Post job cleanup.")):
            n += 1
        said = lines[first:n]
        ended = lines[n][1] if n < len(lines) else ""
        ok = "outcome=success" in ended if ended.startswith("##[end-action ") else not any(t.startswith("##[error]") for _, t in said)
        if script[1] == "sdlc_stage":
            name = settings.get("COMMAND", "")
        else:
            name = "security" if script[1] == "security_scan" else script[1]
        hidden = settings.get("OLLAMA_HOST", "")   # a gateway's address stays where it is
        said = [(at, text.replace(hidden, "the gateway") if hidden else text) for at, text in said]
        out.append(Command(name, {key: settings.get(key, "") for key in SETTINGS}, said, start, lines[min(n, len(lines) - 1)][0], ok))
    return out


def short(name: str) -> str:
    """A job's name as the page has it: "sdlc / 1 · Ollama writes intent.md" is "1 intent.md"."""
    name = name.rpartition(" / ")[2]
    known = {"Resolve the feature": "find the feature", "4 · ⏸ Hand off and wait for the build": "4 the build",
             "5 · Security scan": "5 security scan", "5 · Verify the build": "5 verify",
             "5 · Ollama reviews the build": "5 review", "6 · ✋ Open the pull request": "6 open the pull request"}
    return known.get(name) or re.sub(r"^✋ Review (\S+)$", r"✋ \1", re.sub(r"^(\d) · Ollama writes (\S+).*$", r"\1 \2", name))


def questions(trace: str, parent: Span, command: Command) -> list[Span]:
    """Each question to the model. It ends where the log goes on with something else."""
    out: list[Span] = []
    for n, (at, text) in enumerate(command.lines):
        if text.startswith("Calling "):
            model = re.sub(r" \(think=.*\)$", "", text[8:])
            span = Span("ask the model" + (" again" if out else ""), new_id(16, trace, parent.span_id, n), parent.span_id, at, call=Call(model))
            rest = [(t, line) for t, line in command.lines[n + 1:] if not line.startswith(f"  {model}: ")]
            span.end_time = rest[0][0] if rest else command.end
            failed = rest[0][1] if rest and re.match(r"##\[(warning|error)\]Ollama ", rest[0][1]) else ""
            span.status, span.description = ("ERROR", failed.partition("]")[2]) if failed else ("OK", "")
            out.append(span)
    if out and not command.ok and out[-1].status == "OK":
        out[-1].status = parent.status if parent.status != "OK" else "ERROR"
    return out


def step(trace: str, job: Span, command: Command) -> list[Span]:
    """What happened inside one command: its rules on the job's own span, and spans for what took time."""
    asked = questions(trace, job, command)
    job.rules += trace_rules.of(command.name, command.settings["STAGE"], command.text)
    job.attributes |= {key.lower().replace("sdlc_idea", "idea"): value for key, value in command.settings.items() if value} | {"command": command.name}
    if command.name == "review":
        job.attributes["said"] = command.text.partition("## Ollama review")[2]
    for at, text in command.lines:
        if found := re.match(r"\d\d:\d\d:\d\d \S+@([0-9a-f]+): (?:still to build: phase (.+)|every phase is logged)$", text):
            job.events.append(Event("still to build", at, {"commit": found[1], "phases": (found[2] or "").split(", ") if found[2] else []}))
        elif found := re.match(r"Feature (\S+) on \S+ starting at (\w+)\.", text):
            job.attributes |= {"feature": found[1], "from": found[2]}
        elif found := re.match(r"Pull request: (https://\S+)$", text):
            job.attributes["pull_request"] = found[1]
    if found := re.search(r"##\[error\](?!Process completed)(.+)", command.text):
        job.description = found[1]
    return asked


def read(github: GitHub, run: dict, attempt: int = 0) -> Run:
    """The trace of one run, from what GitHub says about it (`run`) and its jobs' logs."""
    attempt = attempt or run["run_attempt"]
    trace = new_id(32, github.repository, run["id"], attempt)
    jobs = github.every(f"actions/runs/{run['id']}/attempts/{attempt}/jobs", "jobs")
    whole = Span("the run", new_id(16, trace), None, when(run["run_started_at"]), None, STATUS.get(run["conclusion"], "UNSET"))
    whole.attributes = {"title": run["display_title"], "event": run["event"], "attempt": attempt}
    out = Run(trace, run["html_url"], run["triggering_actor"]["login"], run["conclusion"] or run["status"], [whole])
    for job in sorted(jobs, key=lambda job: (job["started_at"], job["id"])):
        if job["conclusion"] == "skipped":
            continue
        span = Span(short(job["name"]), new_id(16, trace, job["name"]), whole.span_id, when(job["started_at"]),
                    when(job["completed_at"]) if job["completed_at"] else None, STATUS.get(job["conclusion"], "UNSET"))
        if span.end_time and span.end_time < span.start_time or job["runner_id"] in (0, None) and job["conclusion"] == "cancelled":
            continue   # it never started
        out.spans.append(span)
        if span.name.startswith("✋") or not job["steps"]:
            continue
        try:
            log = github.log(job["id"])
            said = commands(log)
        except Unavailable as why:
            out.missing.append(f"The log of “{span.name}”: {why}")
            continue
        if commit := re.search(r"^\S+ '?([0-9a-f]{40})'?$", log, flags=re.M):
            span.attributes["checked_out"] = commit[1]
        if said:
            span.start_time, span.end_time = said[0].start, said[-1].end   # without GitHub starting the machine
        for command in said:
            out.spans += step(trace, span, command)
    ends = [one.end_time for one in out.spans[1:] if one.end_time]
    whole.end_time = max(ends, default=None) if run["status"] == "completed" else None
    return out
