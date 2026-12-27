"""What stands behind each requirement, and what the review saw."""
import run_trace
import trace_evidence as evidence
import trace_page
import trace_stand_in as stand


def test_each_requirement_with_its_phases_and_the_reviews_doubts():
    found = evidence.requirements(stand.PLAN_MD, stand.REVIEW)
    assert [(one.text, one.behaviours, one.phases, one.doubted) for one in found] == [
        ("`hello(name)` greets a person", [1, 2], ["1"], []), ("The command prints the greeting", [3], ["2"], [3]), ("The existing tests still pass.", [4], [], [])]


def test_a_promised_test_is_looked_up_and_the_most_similar_name_is_said():
    found = evidence.promises(stand.PLAN_MD, {"tests/test_hello.py": stand.TESTS_PY})
    assert [(one.name, one.phase, one.found, one.closest) for one in found] == [
        ("test_it_says_hello", "1", True, ""), ("test_the_command_prints_the_greeting", "2", False, "test_the_command_prints_a_greeting"), ("test_nothing_like_it", "2", False, "")]


def test_the_review_saw_the_changes_up_to_the_cut_and_never_the_documents():
    parts = evidence.shown(stand.DIFF, stand.FOLDER, 1000)
    assert [(one.name, one.letters, one.shown) for one in parts] == [("README.md", 400, "whole"), ("tests/test_hello.py", 400, "whole"), ("hello.py", 200, "cut"), ("cli.py", 0, "left out")]


def test_numbers_and_sections():
    assert evidence.numbers("1–3, 7 and 9-10") == [1, 2, 3, 7, 9, 10] and evidence.numbers("none") == []
    assert evidence.section("### Verdict\nGood.\n#### Why\nIt is.\n### Concerns\n- one", "Verdict") == "Good.\n#### Why\nIt is.\n" and evidence.section("", "Verdict") == ""
    assert evidence.rows("| a | b |\n| :-- | :-- |\n| 1 \\| 2 | 3 |") == [["1 \\| 2", "3"]]


def test_the_page_leads_from_a_requirement_to_its_pull_request(monkeypatch):
    page = trace_page.page(run_trace.trace(stand.github(monkeypatch)[0], "14"))
    assert "2. The command prints the greeting  \n   [phase 2](https://github.com/someone/greeting/pull/12); 1 behaviour of spec.md; the review doubts 1 of 1: 3\n" in page
    assert "the final verification; 1 behaviour of spec.md; the review doubts nothing" in page
    assert "**The review's verdict:** Meets the spec with concerns. It has [1 concern](https://github.com/someone/greeting/pull/14)." in page
    assert "1 of 3 exist under that name" in page and "no `test_nothing_like_it`\n" in page


def test_without_a_diff_the_rest_is_still_there(monkeypatch):
    task = run_trace.trace(stand.github(monkeypatch, gone=("/compare/",))[0], "14")
    assert task.missing == ["What the review was shown: GitHub has none"] and len(task.requirements) == 3
