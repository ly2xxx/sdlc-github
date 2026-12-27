"""What a person should look at first is picked by code, and only from the trace."""
from test_trace_asked import trace

import run_trace
import trace_page
import trace_stand_in as stand


def test_the_most_important_comes_first(monkeypatch):
    assert trace(monkeypatch)[0].first == [
        "**The review never saw 1 of the 4 changed files, a program:** `cli.py`. The changes were cut at 1,000 letters.",
        "The question for plan.md had no room for 1 file that the documents name: `cli.py`.",
        "Run 1 of 2 failed: “5 verify” failed. “Scope” found 5 changed files, 1 outside. “Whole test suite” found exit code 1: 1 failed, 3 passed in 0.10s.",
        "1 check of a phase failed before the merge.",
        "1 plan was refused by the rules.",
        "The review doubts 1 of 4 behaviours of the spec.",
        "2 tests that the plan promised have another name or are missing.",
        "Changed by a person after the model wrote it: spec.md by Someone.",
        "The builder noted 2 deviations from the plan in the build log.",
    ]


def test_a_commit_after_the_verification_is_said_first(monkeypatch):
    pulls = [one if one["number"] != 14 else {**one, "head": {**one["head"], "sha": "b" * 40}} for one in stand.PULLS]
    monkeypatch.setattr(stand, "PULLS", pulls)
    assert trace(monkeypatch)[0].first[0] == f"The pull request's last commit (`bbbbbbb`) isn't the one that was verified (`{stand.FIXED[:7]}`)."


def test_a_run_that_stopped_early_says_why(monkeypatch):
    broken = stand.job(1031, "sdlc / 1 · Ollama writes intent.md", 71, 72, stand.log(71, ("stage", stand.stage("intent"), "##[error]The stage command needs ollama-api-key.", False)), "failure")
    monkeypatch.setitem(stand.JOBS, stand.RUN + 103, [*stand.JOBS[stand.RUN + 103], broken])
    monkeypatch.setattr(stand, "RUNS", [{**one, "conclusion": "failure"} if one["id"] == stand.RUN + 103 else one for one in stand.RUNS])
    page = trace_page.page(run_trace.trace(stand.github(monkeypatch)[0], str(stand.RUN + 103)))
    assert "## Read these first\n\n- The run failed: “1 intent.md” failed. The stage command needs ollama-api-key.\n" in page


def test_when_nothing_stands_out_it_says_so(monkeypatch):
    task = trace(monkeypatch)[0]
    task.first = []
    assert "- Nothing stands out: every step passed at the first try." in trace_page.page(task)


def test_programs_come_before_their_tests_and_everything_else():
    assert trace_page.by_kind(["README.md", "tests/test_a.py", "a.py", "web/a.test.ts", "web/a.ts"]) == ["a.py", "web/a.ts", "tests/test_a.py", "web/a.test.ts", "README.md"]
