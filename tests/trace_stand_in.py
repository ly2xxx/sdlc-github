"""An invented feature, "Say hello", in the place of GitHub: every answer that the trace asks for, without a network.

Its way: run 101 writes the documents (the first plan is refused), waits for two phases (the check of phase 2 fails once),
and fails at the verification. Somebody merges a fix. Run 102 verifies it, a model reviews it, and pull request 14 opens.
Run 100 was skipped, and run 103 worked on another feature. The lines are the ones that the real pipeline writes.
"""
import io
import json
import subprocess
import tarfile
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, unquote

from trace_github import GitHub

REAL = subprocess.run
REPOSITORY, FEATURE = "someone/greeting", "001-say-hello"
DAY = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
BASE, INTENT, SPEC, PLAN, BUILT, FIXED = (f"{n:040x}" for n in range(0xA1, 0xA7))
FOLDER = f"sdlc/features/{FEATURE}"

PLAN_MD = """<!-- sdlc stage=plan -->
# Plan: Say hello

## Phase 1: Greeting.
<!-- phase: 1 -->
**Definition of done**
- [ ] `tests/test_hello.py::test_it_says_hello` passes

## Phase 2: Command.
<!-- phase: 2 -->
**Definition of done**
- [ ] `tests/test_hello.py::test_the_command_prints_the_greeting` passes
- [ ] `tests/test_hello.py::test_nothing_like_it` passes

## Coverage
| Done when | Behaviours | Phase |
| :-- | :-- | :-- |
| `hello(name)` greets a person | 1–2 | Phase 1 |
| The command prints the greeting | 3 | Phase 2 |
| The existing tests still pass. | 4 | the final verification |
"""
LOG_MD = """# Build log
## Phase 1: Greeting
Deviations from the plan:
- The greeting ends with a full stop.
- The name is stripped.
"""
INTENT_MD = "# Intent: Say <b>hello</b>\n"
TESTS_PY = "def test_it_says_hello(): ...\ndef test_the_command_prints_a_greeting(): ...\n"
PROBLEMS = "'Phase 2: Command.' has no **Verify:** block with a fenced command. The Coverage table has 2 rows but intent.md has 3 Done-when items."
REVIEW = """## Ollama review
<!-- sdlc stage=review model=some-model -->
### Verdict
Meets the spec with concerns.

### Spec behaviours
| # | Behaviour | Evidence in the diff | Status |
| :-- | :-- | :-- | :-- |
| 1–2 | Greets | hello.py | ✅ Met |
| 3 | Prints | none | ⚠️ Partly |
| 4 | Tests | none | ✅ Met |

### Concerns
- The command isn't in the diff."""
VERIFY = """# Verification: 001-say-hello

**Scope** (changes since `main`): 5 file(s) changed. {scope}
**Frozen files:** none touched.
**Contract:** intent.md, spec.md and plan.md match `sdlc/001-say-hello/approved`.

| Check | Result |
| :-- | :-- |
| Whole test suite | {suite} |
| Phase 1: Greeting. | ✅ passed |

<details><summary>Whole test suite: {word}</summary>

```bash
python -m pytest -q
```
```
{output}
```
</details>
"""
SECURITY = """| Check | New | Before |
| :-- | :-- | :-- |
| Secrets (gitleaks, this branch's commits) | ✅ none | 0 |
| Vulnerable dependencies (Trivy) | ✅ none | 1 |"""
DIFF = "".join(f"diff --git a/{path} b/{path}\n{'+' * (letters - 2 * len(path) - 18)}\n" for path, letters in
               ((f"{FOLDER}/plan.md", 900), ("README.md", 400), ("tests/test_hello.py", 400), ("hello.py", 500), ("cli.py", 300)))
PIPELINE_PY = '''
from pathlib import Path

def mentioned_files(text, files, budget):
    return [name for name in ("hello.py", "cli.py") if name in files]

def prompt_parts(stage, folder, files, budget, idea):
    import os
    assert "GH_TOKEN" not in os.environ and "HOME" not in os.environ
    text = Path(folder, "intent.md").read_text() if stage != "intent" else ""
    shown = mentioned_files(text, files, budget)[:1]
    return ["You write " + stage, "## README.md (start)\\n" + "r" * 4100, "### " + shown[0] + "\\n" + "x" * 90 + "\\n... (truncated)\\n"], []
'''


# A later version of the pipeline chooses itself what the review sees: here the program files first.
REVIEW_PY = '''
def review_diff(diff, budget):
    import os
    assert "GH_TOKEN" not in os.environ and "HOME" not in os.environ and "plan.md" not in diff
    parts = {part.split(" b/")[1].split("\\n")[0]: part for part in diff.split("diff --git ") if part}
    whole = "".join("diff --git " + parts[name] for name in ("cli.py", "hello.py"))
    return whole + ("diff --git " + parts["README.md"])[:budget - len(whole)], ["README.md"], ["tests/test_hello.py"]
'''


def at(minutes: float) -> str:
    return (DAY + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(start: float, *steps: tuple[str, dict, str, bool], commit: str = BASE) -> str:
    """A job's log: what each command of the pipeline said, one line each second."""
    now, lines = DAY + timedelta(minutes=start), []

    def write(*said: str) -> None:
        nonlocal now
        for one in said:
            lines.append(f"{now:%Y-%m-%dT%H:%M:%S}.1234567Z {one}")
            now += timedelta(seconds=1)

    write("Current runner version: '2.300.0'", "##[group]Run actions/checkout@v4", "##[endgroup]", commit)
    for command, settings, said, ok in steps:
        script, name = ("security_scan", "") if command == "security" else ("sdlc_stage", ' "$COMMAND"')
        write(f'##[group]Run python3 "$GITHUB_ACTION_PATH/{script}.py"{name}', "env:", f"  COMMAND: {command}", "  OLLAMA_HOST: gate.example.org",
              *(f"  {key}: {value}" for key, value in settings.items()), "##[endgroup]", *said.splitlines(),
              *([] if ok else ["##[error]Process completed with exit code 1."]), f"##[end-action id=x;outcome={'success' if ok else 'failure'};duration_ms=1]")
    write("Post job cleanup.")
    return "\ufeff" + "\n".join(lines) + "\n"


def asking(answer: str = "", again: str = "") -> str:
    """The lines of a question to the model, with its progress."""
    out = "Calling some-model\n  some-model: 10 thinking and 5 answer characters so far\nWrote it."
    return "\n".join(filter(None, (out, f"##[warning]The plan is incomplete; asking once more: {again}\n{out}" if again else "", answer)))


def job(number: int, name: str, start: float, end: float, text: str = "", conclusion: str = "success") -> tuple[dict, str]:
    return ({"id": number, "name": name, "conclusion": conclusion, "status": "completed", "started_at": at(start), "completed_at": at(end),
             "runner_id": 1, "steps": [{}] if text else []}, text)


def resolve(number: int, minute: float, feature: str, start: str) -> tuple[dict, str]:
    return job(number, "sdlc / Resolve the feature", minute, minute + 0.5, log(minute, ("resolve", {}, f"Feature {feature} on feature/{feature}, starting at {start}.", True)))


def stage(name: str) -> dict:
    return {"STAGE": name, "SDLC_IDEA": "Say hello", "SDLC_FEATURE": FEATURE, "MAX_CONTEXT_CHARS": "60000"}


def verify(code: int, output: str, scope: str = "All inside the plan's targets.") -> tuple[str, dict, str, bool]:
    return "verify", {}, VERIFY.format(scope=scope, suite=f"❌ exit {code}" if code else "✅ passed", word="failed" if code else "passed", output=output), not code


RUN = 90_000_000_000   # real numbers of runs have eleven digits, so nobody mixes them up with a pull request
JOBS = {
    RUN + 101: [resolve(1010, 0, FEATURE, "intent"),
          job(1011, "sdlc / 1 · Ollama writes intent.md", 1, 2, log(1, ("stage", stage("intent"), asking(), True))),
          job(1012, "sdlc / ✋ Review intent.md", 2, 2.1),
          job(1013, "sdlc / 2 · Ollama writes spec.md", 3, 4, log(3, ("stage", stage("spec"), asking(), True))),
          job(1014, "sdlc / 3 · Ollama writes plan.md", 5, 7, log(5, ("stage", stage("plan"), asking(again=PROBLEMS), True), )),
          job(1015, "sdlc / 4 · ⏸ Hand off and wait for the build", 8, 30, log(8, ("freeze", {}, "Frozen.", True), ("wait", {}, f"10:08:00 feature/{FEATURE}@{PLAN[-7:]}: still to build: phase 1, 2\n" * 1300
                                                                                  + f"10:29:00 feature/{FEATURE}@{BUILT[-7:]}: every phase is logged", True))),
          job(1016, "sdlc / 5 · Verify the build", 31, 32, log(31, verify(1, "FAILED tests/test_hello.py\n1 failed, 3 passed in 0.10s", "**1 outside the plan:** `setup.cfg`"), commit=BUILT), "failure"),
          job(1017, "sdlc / 5 · Ollama reviews the build", 33, 33, conclusion="skipped")],
    RUN + 102: [resolve(1020, 60, FEATURE, "build"),
          job(1021, "sdlc / 5 · Security scan", 61, 62, log(61, ("security", {}, SECURITY, True))),
          job(1022, "sdlc / 5 · Verify the build", 61, 62, log(61, verify(0, "4 passed in 0.10s"), commit=FIXED)),
          job(1023, "sdlc / 5 · Ollama reviews the build", 63, 64, log(63, ("review", {"MAX_CONTEXT_CHARS": "1000"}, asking(REVIEW), True), commit=FIXED)),
          job(1024, "sdlc / 6 · ✋ Open the pull request", 65, 66, log(65, ("pr", {}, f"Pull request: https://github.com/{REPOSITORY}/pull/14", True)))],
    RUN + 103: [resolve(1030, 70, "002-say-goodbye", "intent")],
    RUN + 201: [job(2010, "check / Phase check", 14, 15, log(14, verify(0, "2 passed in 0.01s")))],
    RUN + 202: [job(2020, "check / Phase check", 24, 25, log(24, verify(127, "bash: line 2: ruff: command not found")), "failure")],
    RUN + 203: [job(2030, "check / Phase check", 27, 28, log(27, verify(0, "4 passed in 0.10s")))],
    RUN + 204: [job(2040, "check / Phase check", 50, 51, conclusion="success")],   # its log is gone
}


def run(number: int, minute: float, conclusion: str, event: str = "workflow_dispatch", branch: str = "main", workflow: int = 1) -> dict:
    return {"id": number, "created_at": at(minute), "run_started_at": at(minute), "conclusion": conclusion, "status": "completed", "run_attempt": 1, "event": event,
            "display_title": "SDLC · Say hello · from issue · claude", "html_url": f"https://github.com/{REPOSITORY}/actions/runs/{number}", "head_branch": branch,
            "head_sha": BASE, "workflow_id": workflow, "name": "SDLC Pipeline" if workflow == 1 else "SDLC Phase Check" if workflow == 2 else "CI", "triggering_actor": {"login": "someone"},
            "referenced_workflows": [{"path": "ly2xxx/.github/.github/workflows/sdlc.yml@main", "sha": "f" * 40}]}


RUNS = [run(RUN + 100, -1, "skipped", "issues"), run(RUN + 101, 0, "failure", "issues"), run(RUN + 102, 60, "success"), run(RUN + 103, 70, "success"),
        run(RUN + 201, 14, "success", "pull_request", f"phase/{FEATURE}/1", 2), run(RUN + 202, 24, "failure", "pull_request", f"phase/{FEATURE}/2", 2),
        run(RUN + 203, 27, "success", "pull_request", f"phase/{FEATURE}/2", 2), run(RUN + 204, 50, "success", "pull_request", f"phase/{FEATURE}/2-fix", 2),
        run(RUN + 300, 5, "success", "push", workflow=3)]


def pull(number: int, head: str, base: str, title: str, opened: float, merged: float, sha: str = FIXED) -> dict:
    return {"number": number, "title": title, "state": "closed", "html_url": f"https://github.com/{REPOSITORY}/pull/{number}", "created_at": at(opened),
            "merged_at": at(merged), "closed_at": at(merged), "head": {"ref": head, "sha": sha}, "base": {"ref": base, "sha": BASE}}


PULLS = [pull(11, f"phase/{FEATURE}/1", f"feature/{FEATURE}", f"{FEATURE}: phase 1 - Greeting", 13, 16),
         pull(12, f"phase/{FEATURE}/2", f"feature/{FEATURE}", f"{FEATURE}: phase 2 - Command", 23, 29),
         pull(13, f"phase/{FEATURE}/2-fix", f"feature/{FEATURE}", f"{FEATURE}: the greeting @everyone sees", 49, 55),
         pull(14, f"feature/{FEATURE}", "main", "Say hello", 66, 90), pull(15, "someone/typo", "main", "A typo", 80, 81)]


def commit(sha: str, parent: str, message: str, minute: float, who: str = "github-actions[bot]") -> dict:
    return {"sha": sha, "parents": [{"sha": parent}], "commit": {"message": message, "author": {"name": who}, "committer": {"date": at(minute)}}}


COMMITS = [commit(FIXED, PLAN, "Fix the spec by hand", 50, "Someone"), commit(PLAN, SPEC, f"sdlc({FEATURE}): plan\n\nfrom the spec", 6),
           commit(SPEC, INTENT, f"sdlc({FEATURE}): spec\n\nfrom the intent", 3.5), commit(INTENT, BASE, f"sdlc({FEATURE}): intent\n\nfrom the idea", 1.5)]
FILES = {f"{FOLDER}/intent.md": INTENT_MD, f"{FOLDER}/spec.md": "# Spec\n", f"{FOLDER}/plan.md": PLAN_MD, f"{FOLDER}/build-log.md": LOG_MD, "tests/test_hello.py": TESTS_PY}


def archive(files: dict[str, str]) -> bytes:
    """What GitHub sends for a repository's files at one commit."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in files.items():
            one = tarfile.TarInfo(f"someone-greeting-abc/{name}")
            one.size = len(text.encode())
            tar.addfile(one, io.BytesIO(text.encode()))
    return out.getvalue()


class StandIn:
    """Answers the commands that `GitHub` would run, and remembers them. Any other program really runs."""

    def __init__(self, gone: tuple[str, ...] = ()) -> None:
        self.asked, self.gone = [], gone   # `gone`: parts of addresses that GitHub no longer has

    def __call__(self, command: list[str], **options: object):
        if command[0] != "gh":
            return REAL(command, **options)

        class Done:
            returncode, stdout, stderr = 0, b"", b""
        self.asked.append(command)
        path, _, query = command[-1].partition("?")
        answer = None if any(one in command[-1] for one in self.gone) else self.answer(unquote(path), dict(parse_qsl(query)), command[command.index("-H") + 1])
        if answer is None:
            Done.returncode, Done.stderr = 1, b"gh: Not Found (HTTP 404)"
        else:
            Done.stdout = answer if isinstance(answer, bytes) else answer.encode() if isinstance(answer, str) else json.dumps(answer).encode()
        return Done

    def answer(self, path: str, query: dict[str, str], accept: str) -> object:
        if path == f"repos/ly2xxx/.github/tarball/{'f' * 40}":
            return archive({"actions/sdlc-stage/sdlc_stage.py": PIPELINE_PY})
        path = path.removeprefix(f"repos/{REPOSITORY}/")
        kind, _, rest = path.partition("/")
        if path == "actions/workflows":
            return {"workflows": [{"id": 9, "path": ".github/workflows/sdlc-trace.yml"}, {"id": 1, "path": ".github/workflows/sdlc.yml"}, {"id": 2, "path": ".github/workflows/sdlc-phase.yml"}]}
        if path.startswith("actions/workflows/"):
            wanted = int(rest.split("/")[1])
            return {"workflow_runs": [one for one in reversed(RUNS) if one["workflow_id"] == wanted and query.get("branch", one["head_branch"]) == one["head_branch"]
                                      and query.get("event", one["event"]) == one["event"]]}
        if path.startswith("actions/jobs/"):
            return next((text for jobs in JOBS.values() for one, text in jobs if one["id"] == int(rest.split("/")[1]) and text), None)
        if path.startswith("actions/runs/"):
            number = int(rest.split("/")[1])
            if path.endswith("/jobs"):
                return {"jobs": [one for one, _ in JOBS.get(number, [])]}
            return next((one for one in RUNS if one["id"] == number), None)
        if kind == "contents":
            if path == "contents/sdlc/features":
                return [{"name": FEATURE, "type": "dir"}, {"name": "002-say-goodbye", "type": "dir"}, {"name": "README.md", "type": "file"}]
            return FILES.get(rest)
        if kind == "git":
            return [{"ref": "refs/heads/feature/002-say-goodbye"}]
        if kind == "issues":
            if rest == "10":
                return {"title": "Say hello", "created_at": at(-0.1)}
            return {"title": "", "pull_request": {}} if any(one["number"] == int(rest) for one in PULLS) else None
        if kind == "pulls":
            if rest:
                return next((one for one in PULLS if one["number"] == int(rest)), None)
            return [one for one in PULLS if query.get("base", one["base"]["ref"]) == one["base"]["ref"] and query.get("head", "").partition(":")[2] in ("", one["head"]["ref"])]
        if kind == "commits":
            if FEATURE not in query["path"]:
                return []
            name = query["path"].rpartition("/")[2].removesuffix(".md")
            return COMMITS if query["path"] == FOLDER else [one for one in COMMITS if f": {name}\n" in one["commit"]["message"] or name in one["commit"]["message"] and one["commit"]["author"]["name"] == "Someone"]
        if kind == "compare" and accept.endswith("diff"):
            return DIFF
        if kind == "tarball":
            return archive({"README.md": "r", "hello.py": "x", "cli.py": "y"})
        return None


def github(monkeypatch, repository: str = REPOSITORY, gone: tuple[str, ...] = ()) -> tuple[GitHub, StandIn]:
    """A GitHub whose program `gh` is the stand-in."""
    stand_in = StandIn(gone)
    monkeypatch.setattr("trace_github.subprocess.run", stand_in)
    return GitHub(repository), stand_in
