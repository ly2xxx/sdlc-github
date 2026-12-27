"""Every decision of the pipeline's code, with what it needed and what it found."""
import trace_rules as rules
import trace_stand_in as stand


def test_a_refused_plan_has_its_problems_and_then_a_second_try():
    first, second = rules.of("stage", "plan", stand.asking(again=stand.PROBLEMS))
    assert not first.passed and first.problems == ["'Phase 2: Command.' has no **Verify:** block with a fenced command.", "The Coverage table has 2 rows but intent.md has 3 Done-when items."]
    assert second.passed and rules.of("stage", "plan", stand.asking())[0].passed


def test_a_plan_that_is_still_wrong_after_the_second_try():
    said = stand.asking("##[warning]Phase 2 has no Verify block.", again=stand.PROBLEMS)
    assert [(one.passed, one.problems) for one in rules.of("stage", "plan", said)][1] == (False, ["Phase 2 has no Verify block."])


def test_a_verification_that_failed():
    _, _, said, _ = stand.verify(1, "FAILED tests/test_hello.py\n1 failed, 3 passed in 0.10s", "**1 outside the plan:** `setup.cfg`")
    scope, frozen, contract, suite, phase = rules.of("verify", "", said)
    assert (scope.passed, scope.found, scope.problems) == (False, "5 changed files, 1 outside", ["setup.cfg"])
    assert frozen.passed and contract.passed and contract.found == "unchanged"
    assert (suite.name, suite.passed, suite.found) == ("Whole test suite", False, "exit code 1: 1 failed, 3 passed in 0.10s")
    assert (phase.name, phase.passed) == ("Phase 1: Greeting.", True)


def test_a_check_that_fails_without_a_failing_test_says_its_last_line():
    said = stand.VERIFY.format(scope="All inside.", suite="❌ exit 127", word="failed", output="4 passed in 0.10s\nbash: line 2: ruff: command not found")
    assert rules.of("verify", "", said)[3].found == "exit code 127: bash: line 2: ruff: command not found"


def test_frozen_files_and_a_changed_contract():
    said = stand.VERIFY.replace("none touched.", "**modified:** `a.py`, `b.py`").replace("intent.md, spec.md and plan.md match `sdlc/001-say-hello/approved`.", "**changed after approval:** `plan.md`. Run the design stages again instead of editing them.")
    _, frozen, contract, *_ = rules.of("verify", "", said)
    assert (frozen.passed, frozen.problems, contract.passed, contract.problems) == (False, ["a.py", "b.py"], False, ["plan.md"])


def test_the_security_scan():
    found = rules.of("security", "", stand.SECURITY.replace("| ✅ none | 1 |", "| ❌ 2 | 1 |"))
    assert [(one.name, one.passed, one.found) for one in found] == [("Secrets (gitleaks, this branch's commits)", True, "nothing"), ("Vulnerable dependencies (Trivy)", False, "2 new")]


def test_a_command_without_rules():
    assert rules.of("resolve", "", "Feature x on feature/x, starting at intent.") == [] == rules.of("stage", "spec", stand.asking())
    assert rules.of("freeze", "", "##[error]Phase 1 has no Verify block.")[0].problems == ["Phase 1 has no Verify block."]
