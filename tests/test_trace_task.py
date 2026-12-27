"""A feature's whole way: all its runs, its phases with their checks, and every way to ask for it."""
import pytest

import run_trace
import trace_page
import trace_stand_in as stand

RUN = f"https://github.com/{stand.REPOSITORY}/actions/runs/{stand.RUN + 101}"


@pytest.mark.parametrize("target", ["14", "#14", "12", "10", "Trace 14", "001", stand.FEATURE, RUN, str(stand.RUN + 102), str(stand.RUN + 202),
                                    f"https://github.com/{stand.REPOSITORY}/pull/14", f"https://github.com/{stand.REPOSITORY}/issues/10"],
                         ids=["pull request", "with a sign", "a phase's", "issue", "an issue's title", "number", "name", "run's address", "run", "a phase's check", "address", "issue's address"])
def test_every_way_to_name_a_feature(monkeypatch, target):
    github, _ = stand.github(monkeypatch)
    assert run_trace.target(github, target)[0] == stand.FEATURE


@pytest.mark.parametrize("target, why", [
    ("15", "didn't build pull request 15: its branch is someone/typo"), ("99", "Number 99 in someone/greeting: GitHub has none"), ("00", "No feature fits '00'"),
    ("; rm -rf /", "No feature fits"), (str(stand.RUN + 300), "is one of “CI”"), (str(stand.RUN + 100), "was skipped"), ("002", "There are no documents of 002-say-goodbye"),
])
def test_what_the_pipeline_didnt_build_gets_one_sentence(monkeypatch, target, why):
    github, _ = stand.github(monkeypatch)
    with pytest.raises((run_trace.NotFound, run_trace.Unavailable), match=why.replace("(", r"\(")):
        run_trace.trace(github, target)


def test_the_runs_of_the_feature_in_their_order_and_no_others(monkeypatch):
    task = run_trace.trace(stand.github(monkeypatch)[0], "14")
    assert [run.run_url.rpartition("/")[2] for run in task.runs] == [str(stand.RUN + 101), str(stand.RUN + 102)]
    assert (task.title, task.state, task.pull_request) == ("Say <b>hello</b>", "merged", f"https://github.com/{stand.REPOSITORY}/pull/14")


def test_a_phase_is_inside_the_run_that_waited_for_it(monkeypatch):
    task = run_trace.trace(stand.github(monkeypatch)[0], "14")
    build = next(one for one in task.runs[0].spans if one.name == "4 the build")
    phases = [one for one in task.runs[0].spans if one.parent_id == build.span_id]
    assert [(one.name, one.attributes["title"]) for one in phases] == [("phase 1", "Greeting"), ("phase 2", "Command")]
    assert phases[1].start_time == phases[0].end_time   # one after the other
    checks = [one for one in task.runs[0].spans if one.parent_id == phases[1].span_id]
    assert [(one.name, one.status) for one in checks] == [("check", "ERROR"), ("check", "OK")]
    assert [one.name for one in task.between] == ["phase 2-fix", "check"]   # merged while no run waited


def test_the_page_tells_the_whole_way(monkeypatch):
    page = trace_page.page(run_trace.trace(stand.github(monkeypatch)[0], "14"))
    assert "### Run 1 of 2: failed" in page and "### Run 2 of 2: finished" in page
    first, _, second = page.partition("### Run 2 of 2")
    assert "Then [phase 2-fix](https://github.com/someone/greeting/pull/13) was merged: the greeting @\u200beveryone sees." in first and "was merged" not in second.partition("## ")[0]
    assert "13:00  │  └ phase 2\n 0:30  │     └ check: failed\n" in page
    assert "[Pull request 12](https://github.com/someone/greeting/pull/12), passed its check after 1 failed one." in page
    assert "“Whole test suite” found exit code 127: bash: line 2: ruff: command not found." in page


def test_a_run_that_failed_before_the_first_document_has_a_page_too(monkeypatch):
    task = run_trace.trace(stand.github(monkeypatch)[0], str(stand.RUN + 103))
    assert (task.title, task.documents, task.state, len(task.runs)) == ("002-say-goodbye", "", "no pull request", 1)
    assert "The documents" not in trace_page.page(task)


def test_a_log_that_cant_be_read_is_said_and_never_hidden(monkeypatch):
    with pytest.raises(run_trace.NotFound, match=f"The log of run {stand.RUN + 101} can't be read, .*: GitHub has none"):
        run_trace.target(stand.github(monkeypatch, gone=("jobs/1010/",))[0], "10")
    task = run_trace.trace(stand.github(monkeypatch, gone=("jobs/1010/",))[0], "14")
    assert len(task.runs) == 1 and task.missing[0].startswith("1 run of the pipeline from that time, because the log can't be read: GitHub has none.")


def test_an_old_feature_whose_logs_are_all_gone_still_has_its_phases(monkeypatch):
    page = trace_page.page(run_trace.trace(stand.github(monkeypatch, gone=("/logs",))[0], "14"))
    assert "## The steps" not in page and "- **Phase 1: Greeting.** [Pull request 11]" in page and "3 runs of the pipeline from that time" in page


def test_a_document_that_a_person_changed(monkeypatch):
    github, _ = stand.github(monkeypatch)
    assert run_trace.trace_task.edited(github, stand.FOLDER, "main") == [("spec.md", "Someone")]
