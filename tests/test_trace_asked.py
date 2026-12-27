"""What each question held, put together again by the pipeline's own script, apart from everything else."""
import subprocess
import sys

import pytest

import run_trace
import trace_asked
import trace_page
import trace_stand_in as stand


def trace(monkeypatch, gone=()):
    """The stand-in answers for `gh`; the pipeline's script really runs."""
    github, gh = stand.github(monkeypatch, gone=gone)
    monkeypatch.setenv("GH_TOKEN", "secret")
    return run_trace.trace(github, "14"), gh


def test_the_parts_of_a_question_are_whole_cut_or_left_out(monkeypatch):
    task, gh = trace(monkeypatch)
    asked = {what: call for _, what, call in trace_page.questions(task)}
    assert list(asked) == ["intent.md", "spec.md", "plan.md", "the review"]
    assert [(one.name, one.shown) for one in asked["plan.md"].parts] == [("the instructions", "whole"), ("README.md", "cut"), ("hello.py", "cut"), ("cli.py", "left out")]
    assert ["gh", "api"] == gh.asked[0][:2] and any("ly2xxx/.github/tarball/" + "f" * 40 in one[-1] for one in gh.asked)   # the pipeline as that run used it


def test_both_tries_had_the_same_parts(monkeypatch):
    task, _ = trace(monkeypatch)
    plan = next(one for one in task.runs[0].spans if one.name == "3 plan.md")
    first, second = [one.call.parts for one in task.runs[0].spans if one.parent_id == plan.span_id]
    assert first == second and first


def test_the_page_says_what_had_no_room(monkeypatch):
    page = trace_page.page(trace(monkeypatch)[0])
    assert "**Plan.md** (run 1), by `some-model`: " in page and "- Cut short: `README.md`, `hello.py`\n- **No room for:** `cli.py`" in page
    assert "**The review** (run 2), by `some-model`: 1,000 letters of changes." in page


def test_a_pipeline_that_chooses_what_the_review_sees_is_asked_itself(monkeypatch):
    monkeypatch.setattr(stand, "PIPELINE_PY", stand.PIPELINE_PY + stand.REVIEW_PY)
    task, _ = trace(monkeypatch)
    review = {what: call for _, what, call in trace_page.questions(task)}["the review"]
    assert [(one.name, one.letters, one.shown) for one in review.parts] == [
        ("cli.py", 300, "whole"), ("hello.py", 500, "whole"), ("README.md", 200, "cut"), ("tests/test_hello.py", 0, "left out")]
    assert "**The review never saw 1 of the 4 changed files:** `tests/test_hello.py`" in trace_page.page(task) and not task.missing


def test_changes_that_fit_need_no_script(monkeypatch):
    def never(*_):
        raise AssertionError("asked")
    monkeypatch.setattr(trace_asked, "pipeline", never)
    parts = run_trace.reviewed({}, stand.DIFF, stand.FOLDER, 60000)
    assert [(one.name, one.shown) for one in parts] == [("README.md", "whole"), ("tests/test_hello.py", "whole"), ("hello.py", "whole"), ("cli.py", "whole")]


def test_a_long_review_without_its_script_is_said_and_never_guessed(monkeypatch):
    task, _ = trace(monkeypatch, gone=("/.github/tarball/",))
    assert "What the review was shown: GitHub has none" in task.missing
    assert not {what: call for _, what, call in trace_page.questions(task)}["the review"].parts


def test_only_the_pipelines_own_script_is_ever_run(tmp_path):
    with pytest.raises(trace_asked.Unavailable, match="didn't use ly2xxx/.github"):
        trace_asked.pipeline({"referenced_workflows": [{"path": "someone/else/.github/workflows/sdlc.yml@main", "sha": "a"}]}, tmp_path)


def test_the_script_gets_no_token_and_no_home(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setenv("GH_TOKEN", "secret"), monkeypatch.setenv("OLLAMA_API_KEY", "secret")

    def run(command, **options):
        seen.update(command=command, **options)
        raise subprocess.TimeoutExpired(command, 60)
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(subprocess.TimeoutExpired):
        trace_asked.parts(tmp_path, tmp_path, "plan", stand.FOLDER, {})
    assert seen["command"][:3] == [sys.executable, "-I", "-c"] and "secret" not in str(seen["env"]) and "HOME" not in seen["env"]


def test_without_the_archives_the_rest_is_still_there(monkeypatch):
    task, _ = trace(monkeypatch, gone=("/tarball/",))
    assert task.missing == ["What the model was shown for the documents: GitHub has none", "What the review was shown: GitHub has none"] and len(task.runs) == 2
