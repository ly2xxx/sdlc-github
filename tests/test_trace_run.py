"""One run as steps with times, and the page of it."""
import sys

import pytest

import run_trace
import trace_page
import trace_record
import trace_run
import trace_stand_in as stand


def read(monkeypatch, number: int = 101, gone: tuple[str, ...] = ()):
    github, _ = stand.github(monkeypatch, gone=gone)
    return trace_run.read(github, github.json(f"actions/runs/{stand.RUN + number}"))


def test_the_commands_of_a_log_are_found_with_their_settings_and_times():
    text = next(said for one, said in stand.JOBS[stand.RUN + 101] if one["id"] == 1015)
    freeze, wait = trace_run.commands(text)
    assert (freeze.name, freeze.text, wait.name, wait.ok) == ("freeze", "Frozen.", "wait", True) and freeze.end <= wait.start < wait.end
    assert "##[" not in wait.text and "runner" not in freeze.text


def test_a_run_becomes_spans_inside_each_other(monkeypatch):
    run = read(monkeypatch)
    whole, by = run.spans[0], {one.span_id: one for one in run.spans}
    assert [one.name for one in run.spans if one.parent_id == whole.span_id] == ["find the feature", "1 intent.md", "✋ intent.md", "2 spec.md", "3 plan.md", "4 the build", "5 verify"]
    plan = next(one for one in run.spans if one.name == "3 plan.md")
    assert [(one.name, by[one.parent_id].name, one.call.model) for one in run.spans if one.parent_id == plan.span_id] == \
        [("ask the model", "3 plan.md", "some-model"), ("ask the model again", "3 plan.md", "some-model")]
    assert all(one.start_time <= one.end_time and by[one.parent_id].start_time <= one.start_time for one in run.spans[1:])
    assert (run.conclusion, run.spans[-1].status, whole.end_time) == ("failure", "ERROR", run.spans[-1].end_time)
    assert trace_record.load(trace_record.dump(trace_record.Task("a/b", "", "", "", "", "open", [run]))).runs == [run]


def test_a_failed_review_is_seen_though_its_job_is_green(monkeypatch):
    jobs = [(one, text.replace("outcome=success", "outcome=failure") if one["id"] == 1023 else text) for one, text in stand.JOBS[stand.RUN + 102]]
    monkeypatch.setitem(stand.JOBS, stand.RUN + 102, jobs)
    asked = next(one for one in read(monkeypatch, 102).spans if one.name == "ask the model")
    assert asked.status == "ERROR"


def test_a_gateways_address_is_never_in_the_trace(monkeypatch):
    jobs = [(one, text.replace("Wrote it.", "##[error]Ollama at https://gate.example.org didn't answer").replace("=success", "=failure")) for one, text in stand.JOBS[stand.RUN + 102]]
    monkeypatch.setitem(stand.JOBS, stand.RUN + 102, jobs)
    text = trace_record.dump(trace_record.Task("a/b", "", "", "", "", "open", [read(monkeypatch, 102)]))
    assert "gate.example.org" not in text and "Ollama at https://the gateway didn't answer" in text


def test_a_log_that_is_gone_is_said_and_the_rest_stays(monkeypatch):
    run = read(monkeypatch, gone=("jobs/1014/",))
    assert run.missing == ["The log of “3 plan.md”: GitHub has none"] and len([one for one in run.spans if one.name == "3 plan.md"]) == 1


def test_the_page_of_a_run(monkeypatch):
    page = trace_page.page(trace_record.Task(stand.REPOSITORY, "", "Say <b>hello</b>", "", "", "no pull request", [read(monkeypatch)]))
    assert "# How it was built: Say &lt;b&gt;hello&lt;/b&gt;\n" in page and "<" not in page.replace("&lt;", "")
    tree = page.partition("```text\n")[2].partition("```")[0]
    assert "├ 3 plan.md\n 0:02  │  ├ ask the model\n       │  ├ refused by the rules\n 0:02  │  └ ask the model again\n" in tree and "└ 5 verify: failed" in tree
    assert "✋" not in tree   # a gate that opened by itself says nothing
    assert "“5 verify” failed. “Scope” found 5 changed files, 1 outside. “Whole test suite” found exit code 1: 1 failed, 3 passed in 0.10s." in page
    assert "**Run 1, try 1:** refused. 'Phase 2: Command.' has no \\*\\*Verify:\\*\\* block with a fenced command. The Coverage table" in page
    assert "- ❌ **Scope** needed only files that the plan names, found 5 changed files, 1 outside (`setup.cfg`)" in page and "- ✅ **Contract**" in page
    assert max(map(len, tree.splitlines())) < 44   # fits a phone


@pytest.mark.parametrize("text, shown", [
    ("a <img src=x> [b](http://c) @someone *d* | e", r"a &lt;img src=x&gt; \[b\](http://c) @" + "\u200b" + r"someone \*d\* \| e"),
    ("`x` and\n# y\x1b", r"`x` and \# y"), ("one two three four", "one two three …"), ("`cut in the middle", r"\`cut in the …"),
])
def test_words_from_outside_do_nothing_on_the_page(text, shown):
    assert trace_page.said(text, 14 if "…" in shown else 600) == shown


def test_only_githubs_addresses_become_links():
    assert trace_page.link("a", "https://github.com/x/y/pull/1") == "[a](https://github.com/x/y/pull/1)" and trace_page.link("a", "javascript:x") == "a"


def test_the_command_writes_the_page_and_the_trace_and_the_page_again(monkeypatch, tmp_path, capsys):
    stand.github(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["run_trace.py", f"https://github.com/{stand.REPOSITORY}/actions/runs/{stand.RUN + 101}", "--out", str(tmp_path / "a")])
    assert run_trace.main() == 0 and "all of them GET" in capsys.readouterr().out
    page = (tmp_path / "a/how-it-was-built.md").read_text()
    monkeypatch.setattr(sys, "argv", ["run_trace.py", "--from", str(tmp_path / "a/trace.json"), "--out", str(tmp_path / "b")])
    assert run_trace.main() == 0 and (tmp_path / "b/how-it-was-built.md").read_text() == page


def test_what_is_no_run_of_the_pipeline_gets_one_sentence(monkeypatch, capsys):
    stand.github(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["run_trace.py", "nothing", "--repo", stand.REPOSITORY])
    assert run_trace.main() == 1 and capsys.readouterr().err.startswith("No trace: ")
