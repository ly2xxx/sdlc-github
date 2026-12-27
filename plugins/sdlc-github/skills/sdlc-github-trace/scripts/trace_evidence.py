"""From each requirement to what stands behind it, and what the reviewer never got to see.

The book's idea: RAG (chapter 6). An answer is only as good as what was found and put in front of the model, so a system
that can be trusted keeps the source of every statement, and knows what it left out.
Ours: the pipeline's plan already says which phase delivers what. Code joins that with the tests that really exist and with
the review's table, and works out which files the review's question had no room for. No model is asked. The real tools
(LlamaIndex) search large collections by meaning; here every source is named, so reading is enough.
"""
from __future__ import annotations

import difflib
import re

from trace_record import Part, Promise, Requirement

OUTSIDE = ("intent.md", "spec.md", "plan.md")   # the review gets these as documents, not in the diff


def section(text: str, heading: str) -> str:
    """What is under a heading, up to the next one of its size or larger."""
    found = re.search(rf"^(##+) {re.escape(heading)}[^\n]*\n(.*)", text, flags=re.M | re.S)
    return re.split(rf"^#{{1,{len(found[1])}}} ", found[2], maxsplit=1, flags=re.M)[0] if found else ""


def rows(text: str) -> list[list[str]]:
    """The cells of a Markdown table, without its heading."""
    cells = [[cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))] for line in text.splitlines() if line.lstrip().startswith("|")]
    return cells[2:]


def numbers(text: str) -> list[int]:
    """"1–3, 7" is 1, 2, 3 and 7."""
    out: list[int] = []
    for first, last in re.findall(r"(\d+)(?:\s*[–-]\s*(\d+))?", text):
        out += range(int(first), min(int(last or first), int(first) + 500) + 1)
    return sorted(set(out))


def phases(plan: str) -> dict[str, dict]:
    """The plan's phases by their number: the name, and what must be true when they are done."""
    out = {}
    for text in re.split(r"^## (?=Phase\b)", plan, flags=re.M)[1:]:
        if number := re.search(r"<!--\s*phase:\s*(\S+)\s*-->", text):
            out[number[1]] = {"name": text.splitlines()[0].partition(":")[2].strip().rstrip("."), "done": re.findall(r"^- \[[ xX]\] (.+)$", text, flags=re.M)}
    return out


def verdicts(review: str) -> dict[int, bool]:
    """Each behaviour's number, and whether the review calls it met."""
    out = {}
    for row in rows(section(review, "Spec behaviours")):
        for number in numbers(row[0]) if len(row) >= 4 else []:
            out[number] = row[-1].startswith("✅")
    return out


def requirements(plan: str, review: str) -> list[Requirement]:
    met, out = verdicts(review), []
    for row in rows(section(plan, "Coverage")):
        if len(row) >= 3:
            behaviours = numbers(row[1])
            out.append(Requirement(row[0], behaviours, re.findall(r"\d+", row[2]) if "hase" in row[2] else [], [n for n in behaviours if met.get(n) is False]))
    return out


def promises(plan: str, files: dict[str, str]) -> list[Promise]:
    """The tests that the plan names in backticks, looked for in `files`, the finished branch's test files."""
    out = []
    for number, phase in phases(plan).items():
        for line in phase["done"]:
            named = re.findall(r"`(?:[\w./-]+::)*(test_\w+)`", line)
            near = "\n".join(text for path, text in files.items() if path in line or path.rpartition("/")[2] in line) or "\n".join(files.values())
            for name in dict.fromkeys(named):
                if any(one.name == name for one in out):
                    continue
                found = any(re.search(rf"\b{name}\b", text) for text in files.values())
                close = [] if found else difflib.get_close_matches(name, re.findall(r"def (test_\w+)", near), 1, 0.7)
                out.append(Promise(name, number, found, close[0] if close else ""))
    return out


def files(diff: str) -> list[tuple[str, str]]:
    """Each changed file with its part of the diff."""
    parts = re.split(r"^(?=diff --git )", diff, flags=re.M)
    return [(path[1], part) for part in parts if (path := re.match(r'diff --git "?a/.+? "?b/(.+?)"?\n', part))]


def changes(diff: str, folder: str) -> str:
    """The diff that the review is about: without the three documents."""
    return "".join(part for path, part in files(diff) if path not in [f"{folder}/{name}" for name in OUTSIDE])


def shown(diff: str, folder: str, budget: int) -> list[Part]:
    """What the review's question had of each changed file, when the pipeline cuts the whole diff at `budget` letters."""
    out, used = [], 0
    for path, part in files(changes(diff, folder)):
        room = max(0, budget - used)
        out.append(Part(path, min(len(part), room), "whole" if len(part) <= room else "cut" if room else "left out"))
        used += len(part)
    return out


def chosen(text: str, cut: list[str], missing: list[str]) -> list[Part]:
    """The same, when the pipeline chose the files itself: what it showed, which are cut, and which are missing."""
    return [Part(path, len(part), "cut" if path in cut else "whole") for path, part in files(text)] + [Part(path, 0, "left out") for path in missing]
