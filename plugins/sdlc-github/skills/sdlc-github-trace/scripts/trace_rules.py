"""What code decided in a run, and why.

The book's idea: OPA, Open Policy Agent (chapter 7). Whether something may go on is decided by rules outside the program
that asks, and every decision can be shown afterwards: what was needed, what was found, passed or not.
Ours: the pipeline's rules are in its own script. This reads their answers from the logs and gives each one the same shape.
The real OPA would be asked during the run, with the rules written in its own language, Rego, and keep a log of decisions.
"""
from __future__ import annotations

import re

from trace_record import Rule

INCOMPLETE = "##[warning]The plan is incomplete; asking once more: "


def of(command: str, stage: str, said: str) -> list[Rule]:
    """The rules that one command of the pipeline asked, from what it said."""
    if command == "stage" and stage == "plan":
        return plan(said)
    return {"verify": verification, "security": security, "freeze": freeze}.get(command, lambda said: [])(said)


def _sentences(text: str) -> list[str]:
    """The plan's problems, which the log has in one line."""
    return [one.strip() for one in re.split(r"(?<=\.) (?='Phase|No `## |The Coverage )", text) if one.strip()]


def plan(said: str) -> list[Rule]:
    needed = "phases with a marker, targets, a definition of done and a Verify block, and a Coverage row for each Done-when item"
    first = said.partition(INCOMPLETE)[2].partition("\n")[0]
    if "Calling " not in said:
        return []
    out = [Rule("Complete plan", needed, "problems", False, _sentences(first))] if first else []
    left = [line[11:] for line in said.partition(INCOMPLETE)[2].splitlines()[1:] if line.startswith("##[warning]") and "Ollama" not in line]
    return [*out, Rule("Complete plan", needed, "problems" if left else "all of it", not left, left)]


def freeze(said: str) -> list[Rule]:
    problems = re.findall(r"^##\[error\](?!Process completed)(.+)", said, flags=re.M)
    return [Rule("Plan can be built", "a complete plan", "problems", False, problems)] if problems else []


def _last(output: str) -> str:
    return ([line.strip() for line in output.splitlines() if line.strip("=-` ")] or [""])[-1][:160]


def _summary(output: str) -> str:
    """The line in which a test runner sums up, else the last one."""
    lines = [line.strip("= ") for line in output.splitlines() if line.strip("=-` ")]
    sums = [line for line in lines if re.search(r"\b\d+ (passed|failed|errors?|tests?|passing|failing)\b", line)]
    return (sums or lines or [""])[-1][:160]


def verification(said: str) -> list[Rule]:
    """The report of `verify`: scope, frozen files, the contract, and each command it ran."""
    out, report = [], said.partition("# Verification: ")[2]
    if found := re.search(r"^\*\*Scope\*\* .*?: (\d+) file\(s\) changed\. (.*)$", report, flags=re.M):
        outside = re.findall(r"`([^`]+)`", found[2]) if "outside the plan" in found[2] else []
        out.append(Rule("Scope", "only files that the plan names", f"{found[1]} changed files, " + (f"{len(outside)} outside" if outside else "none outside"), not outside, outside))
    if found := re.search(r"^\*\*Frozen files:\*\* (.*)$", report, flags=re.M):
        touched = re.findall(r"`([^`]+)`", found[1])
        out.append(Rule("Frozen files", "no change", f"{len(touched)} changed" if touched else "none changed", not touched, touched))
    if found := re.search(r"^\*\*Contract:\*\* (.*)$", report, flags=re.M):
        changed = re.findall(r"`([^`]+)`", found[1]) if "changed after approval" in found[1] else []
        out.append(Rule("Contract", "intent.md, spec.md and plan.md as approved", f"{len(changed)} changed" if changed else "no approved tag" if found[1].startswith("no ") else "unchanged", not changed, changed))
    results = re.findall(r"^\| (.+?) \| (?:✅ passed|❌ exit (\d+)) \|$", report, flags=re.M)
    for name, code in results:
        output = report.partition(f"<details><summary>{name}: ")[2].partition("\n</details>")[0]
        output = output.split("\n```\n")[-1] if "```" in output else ""
        said_last = _summary(output) if not code or re.search(r"\b[1-9]\d* (failed|errors?|failing)\b", _summary(output)) else _last(output)
        out.append(Rule(name, "exit code 0", f"exit code {code or 0}" + (f": {said_last}" if said_last else ""), not code))
    return out


def security(said: str) -> list[Rule]:
    return [Rule(name, "nothing new on this branch", "nothing" if new.startswith("✅") else new.lstrip("❌ ") + " new", new.startswith("✅"))
            for name, new in re.findall(r"^\| ((?:Secrets|Vulnerable|Misconfig)[^|]*?) \| ([^|]+?) \|", said, flags=re.M)]
