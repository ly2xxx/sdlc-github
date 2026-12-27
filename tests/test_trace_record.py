"""A trace has a fixed shape, and a mistake in it is named."""
import json
from datetime import datetime, timezone

import pytest

import trace_record as record
from trace_record import Call, Event, Part, Rule, Run, Span, Task

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


def task() -> Task:
    step = Span("3 plan.md", "b", "a", NOW, NOW, "OK", attributes={"attempt": 1, "phases": ["1", "2"]}, events=[Event("still to build", NOW)],
                call=Call("some-model", [Part("README.md", 10, "cut")]), rules=[Rule("Scope", "in the plan", "1 outside", False, ["setup.cfg"])])
    return Task("someone/greeting", "001-say-hello", "Say hello", "", "", "open", [Run("t", "https://github.com/x", "someone", "success", [Span("the run", "a", None, NOW), step])])


def test_a_trace_is_the_same_after_saving_and_loading():
    assert record.load(record.dump(task())) == task()


@pytest.mark.parametrize("change, said", [
    (lambda t: t["runs"][0]["spans"][1].update(name=3), "trace.runs.0.spans.1.name: '3' is no str"),
    (lambda t: t["runs"][0]["spans"][1].update(colour="red"), "trace.runs.0.spans.1: unknown field colour"),
    (lambda t: t["runs"][0]["spans"][1].pop("span_id"), "span_id"),
    (lambda t: t["runs"][0]["spans"][1].update(start_time="2026-12-01T10:00:00"), "start_time"),   # no time zone
    (lambda t: t["runs"][0]["spans"][1]["rules"][0].update(passed="yes"), "rules.0.passed"),
])
def test_a_wrong_field_is_refused_by_its_place(change, said):
    data = json.loads(record.dump(task()))
    change(data)
    with pytest.raises(ValueError, match=said.replace(".", r"\.")):
        record.load(json.dumps(data))


def test_a_wrong_trace_is_refused_before_it_is_saved():
    wrong = task()
    wrong.runs[0].spans[1].rules[0].passed = 1
    with pytest.raises(ValueError, match="passed"):
        record.dump(wrong)


def test_the_same_run_always_gets_the_same_id():
    assert record.new_id(16, "someone/greeting", 101) == record.new_id(16, "someone/greeting", 101) != record.new_id(16, "someone/greeting", 102)
    assert len(record.new_id(32, 1)) == 32
