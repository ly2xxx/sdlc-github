#!/usr/bin/env python3
"""How a run of the SDLC Pipeline went, from what GitHub keeps. It only reads.

    run_trace.py https://github.com/owner/name/actions/runs/123    a run
    run_trace.py --from trace.json                                 the page again, from a trace that was saved

Writes how-it-was-built.md, a page to read, and trace.json, the same as data, into the folder --out.
It needs Python 3.11 and GitHub's program gh, signed in. Every request it makes is a GET.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

import trace_page
import trace_record
import trace_run
from trace_github import GitHub, Unavailable


class NotFound(Exception):
    """The target isn't something that the pipeline built. Its text is for the person who asked."""


def trace(github: GitHub, text: str) -> trace_record.Task:
    found = re.search(r"/actions/runs/(\d+)", text) or re.fullmatch(r"(\d{8,})", text)
    if not found:
        raise NotFound("Say which run: its number or its address.")
    run = github.json(f"actions/runs/{found[1]}")
    return trace_record.Task(github.repository, "", run["display_title"], "", "", "no pull request", [trace_run.read(github, run)])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?", help="a run: its number or its address")
    ap.add_argument("--repo", default="", help="owner/name; not needed with an address")
    ap.add_argument("--out", type=Path, help="the folder to write to; a new temporary one when left out")
    ap.add_argument("--from", dest="saved", type=Path, help="a trace.json that was saved")
    args = ap.parse_args()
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
            return 1
    out = args.out or Path(tempfile.mkdtemp(prefix="sdlc-trace-"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "how-it-was-built.md").write_text(trace_page.page(task), encoding="utf-8")
    (out / "trace.json").write_text(trace_record.dump(task), encoding="utf-8")
    print(f"{out / 'how-it-was-built.md'}\n{out / 'trace.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
