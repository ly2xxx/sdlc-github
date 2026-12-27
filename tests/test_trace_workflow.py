"""The page is kept on GitHub by a workflow that only reads."""
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import trace_stand_in as stand
from conftest import ROOT, SKILLS

ACTION = ROOT / "actions" / "sdlc-trace" / "action.yml"
CALLER = (SKILLS / "sdlc-github-trace" / "templates" / "sdlc-trace.yml").read_text()
GH = f"""#!{sys.executable}
import sys
sys.path[:0] = [{str(ROOT / 'tests')!r}, {str(SKILLS / 'sdlc-github-trace' / 'scripts')!r}]
import trace_stand_in
done = trace_stand_in.StandIn()(["gh", *sys.argv[1:]])
sys.stdout.buffer.write(done.stdout), sys.stderr.buffer.write(done.stderr)
sys.exit(done.returncode)
"""


def run(tmp_path: Path, target: str, action: Path = ACTION.parent) -> tuple[int, str, Path]:
    """The action's own step, in a real shell, with the stand-in as the program `gh`."""
    step = ACTION.read_text().partition("      run: |\n")[2].partition("    - uses:")[0]
    (tmp_path / "gh").write_text(GH), (tmp_path / "gh").chmod(0o755)
    env = {"PATH": f"{tmp_path}:{Path(sys.executable).parent}:{os.environ['PATH']}", "TARGET": target, "GH_TOKEN": "x", "GITHUB_REPOSITORY": stand.REPOSITORY,
           "GITHUB_ACTION_PATH": str(action), "RUNNER_TEMP": str(tmp_path), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md")}
    done = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", textwrap.dedent(step)], env=env, cwd=tmp_path, capture_output=True, text=True)
    summary = tmp_path / "summary.md"
    return done.returncode, summary.read_text() if summary.exists() else "", tmp_path / "sdlc-trace"


def test_the_page_goes_into_the_summary_and_both_files_into_the_artifact(tmp_path):
    code, summary, folder = run(tmp_path, "14")
    assert code == 0 and summary.startswith("# How it was built: Say &lt;b&gt;hello&lt;/b&gt;\n") and "## Read these first" in summary
    assert sorted(one.name for one in folder.iterdir()) == ["how-it-was-built.md", "trace.json"] and "/sdlc-trace\n" in ACTION.read_text()


@pytest.mark.parametrize("target, said", [("15", "didn't build pull request 15"), ("--help me", "No feature fits"), ("$(touch hacked); `touch hacked`", "No feature fits")])
def test_what_has_no_trace_is_a_sentence_and_never_a_command(tmp_path, target, said):
    code, summary, _ = run(tmp_path, target)
    assert code == 0 and summary.startswith("# No trace\n\n") and said in summary and not (tmp_path / "hacked").exists()


def test_a_broken_script_is_a_red_run(tmp_path):
    assert run(tmp_path, "14", action=tmp_path / "a" / "b")[:2] == (1, "")


def test_the_workflow_may_only_read():
    allowed = CALLER.partition("\npermissions:\n")[2].partition("\n\n")[0]
    assert re.findall(r"^  ([\w-]+): (\w+)$", allowed, flags=re.M) == [(one, "read") for one in ("actions", "contents", "issues", "pull-requests")]
    assert CALLER.count("permissions:") == 1 and "secrets." not in CALLER and "secrets." not in ACTION.read_text()


def test_nothing_from_outside_is_put_into_a_script():
    assert not re.search(r"^\s+(- )?run:", CALLER, flags=re.M) and not re.search(r"run: \|\n(?: {8}.*\n)*? {8}.*\$\{\{", ACTION.read_text())


def test_it_follows_the_pipelines_workflow_and_not_its_skipped_runs():
    pipeline = (SKILLS / "sdlc-github" / "templates" / "sdlc.yml").read_text()
    assert f"workflows: [{re.search(r'^name: (.+)$', pipeline, flags=re.M)[1]}]" in CALLER
    assert "github.event.workflow_run.conclusion != 'skipped'" in CALLER and "github.event.label.name == 'sdlc-trace'" in CALLER
    assert "ly2xxx/sdlc-github/actions/sdlc-trace@main" in CALLER and ACTION.exists()
