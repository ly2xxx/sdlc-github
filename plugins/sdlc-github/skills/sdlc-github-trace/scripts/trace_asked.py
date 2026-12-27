"""What the model was shown when it wrote intent.md, spec.md and plan.md, and when it reviewed a long change.

The book's idea: LiteLLM (chapter 4) and RAG (chapter 6) together: a question to a model is made of parts, there is only
so much room, and whoever wants to understand an answer has to know which parts were there.
Ours: a run doesn't keep its questions. But the same code with the same files makes the same question again. So this gets
the pipeline's own script and the repository as they were, puts the parts together with the script's own function, and
measures them. Nothing is sent to a model. It only does this with the script of ly2xxx/.github, which the skill
sdlc-github runs on this computer too, and gives it no key and no token.
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

from trace_github import GitHub, Unavailable
from trace_record import Part

PIPELINE = "ly2xxx/.github"
MEASURE = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
import sdlc_stage as s
stage, folder, idea, budget = sys.argv[2:6]
files = {os.path.relpath(os.path.join(at, one), ".") for at, _, names in os.walk(".") for one in names}
named, real = [], s.mentioned_files
s.mentioned_files = lambda *a: named.extend(real(*a)) or real(*a)
parts, _ = s.prompt_parts(stage, s.Path(folder), files, int(budget), idea)
print(json.dumps({"parts": [[p.splitlines()[0] if n else "the instructions", len(p), "... (truncated)" in p[-40:]] for n, p in enumerate(parts)], "named": sorted(set(named))}))
"""

REVIEW = """
import json, sys
sys.path.insert(0, sys.argv[1])
import sdlc_stage as s
print(json.dumps(s.review_diff(sys.stdin.buffer.read().decode(), int(sys.argv[2])) if hasattr(s, "review_diff") else None))
"""


def unpack(archive: bytes, folder: Path) -> Path:
    """The files of an archive, without what would land outside `folder`. GitHub puts them all in one folder."""
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(folder, filter="data")
    return next(one for one in folder.iterdir() if one.is_dir())


def pipeline(run: dict, folder: Path) -> Path:
    """The pipeline's script as this run used it."""
    used = next((one for one in run.get("referenced_workflows") or [] if one["path"].startswith(f"{PIPELINE}/")), None)
    if not used:
        raise Unavailable(f"the run didn't use {PIPELINE}")
    return unpack(GitHub(PIPELINE).archive(used["sha"]), folder) / "actions" / "sdlc-stage"


def ask(code: str, *arguments: str, env: dict[str, str] | None = None, cwd: Path | None = None, said: str = "") -> object:
    """What the pipeline's script answers, run apart from this one: without a key, a token or a home."""
    clean = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if key in os.environ}
    done = subprocess.run([sys.executable, "-I", "-c", code, *arguments], cwd=cwd, input=said.encode(), capture_output=True, timeout=60,
                          env={**clean, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})
    if done.returncode:
        raise Unavailable("the pipeline's script couldn't be asked: " + (done.stderr.decode(errors="replace").strip().splitlines() or ["no reason given"])[-1][:200])
    return json.loads(done.stdout)


def review(script: Path, diff: str, budget: int) -> tuple[str, list[str], list[str]] | None:
    """What the review sees of a long change: the text, the files that are cut, and the missing ones.
    None with an older pipeline, which cuts the whole diff at `budget` letters."""
    return ask(REVIEW, str(script), str(budget), said=diff)


def parts(script: Path, repository: Path, stage: str, folder: str, settings: dict[str, str]) -> list[Part]:
    """The parts of one stage's question. `repository` is as it was when the stage began."""
    env = {"SDLC_FEATURE": folder.rpartition("/")[2], "SDLC_DESIGN": settings.get("sdlc_design", ""), "ACTOR": settings.get("actor", ""),
           "TEST_COMMAND": settings.get("test_command", ""), "INSTALL_COMMAND": settings.get("install_command", ""),
           "FEATURES_DIR": settings.get("features_dir", "sdlc/features")}
    budget = settings.get("max_context_chars") or "60000"
    said = ask(MEASURE, str(script), stage, folder, settings.get("idea", ""), budget, env=env, cwd=repository)
    out = []
    for name, letters, cut in said["parts"]:
        name = re.sub(r"^#+ (Design: )?", "", name)
        start = name.endswith(" (start)")   # the pipeline shows the README's first 4,000 letters
        out.append(Part(name.removesuffix(" (start)").partition(" (word for word")[0], letters, "cut" if cut or start and letters > 4000 else "whole"))
    # A document that is quoted section by section isn't also added as a file, so it isn't missing.
    there = {one.name.partition("#")[0] for one in out}
    return out + [Part(name, 0, "left out") for name in said["named"] if name not in there and not name.startswith(folder)]
