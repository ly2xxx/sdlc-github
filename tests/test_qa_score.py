import copy
import json

import pytest

import qa_score as q

CLEAN = {
    "version": 1, "repository": "o/r", "target": "PR #3", "commit": "abc",
    "tests": {"status": "passed", "passed": 10, "failed": 0, "skipped": 1},
    "tdd": {"status": "assessed", "changed_source": ["a.py"], "untested": []},
    "static": {"status": "assessed", "errors": 0, "warnings": 0},
    "typescript": {"status": "not_applicable", "note": "no TypeScript"},
    "review": {"status": "assessed", "findings": []},
    "security": {"status": "assessed", "findings": []},
}


def with_(**changes):
    qa = copy.deepcopy(CLEAN)
    for key, value in changes.items():
        qa[key] = value
    return qa


def test_clean_run_scores_100_and_typescript_leaves_the_total():
    r = q.score(CLEAN)
    assert (r["score"], r["grade"], r["applicable"]) == (100, "A", 90)


def test_deductions_follow_the_formula():
    qa = with_(review={"status": "assessed", "findings": [{"severity": "pre_existing"}, {"severity": "nit"}]},
               static={"status": "assessed", "errors": 0, "warnings": 259})
    r = q.score(qa)
    # tests 25 + tdd 10 + static (15 - min(5, 259//25)) 10 + review (20-3-1) 16 + security 20 = 81 of 90
    assert r["earned"] == 81
    assert r["score"] == round(100 * 81 / 90) == 90


def test_failing_tests_cap_at_59():
    r = q.score(with_(tests={"status": "failed", "passed": 9, "failed": 1}))
    assert r["uncapped"] > 59 and r["score"] == 59 and r["grade"] == "D"


def test_not_run_scores_zero_and_stays_in_the_total():
    r = q.score(with_(tests={"status": "not_run", "note": "no database"}))
    assert r["rows"][0][1] == 0 and r["applicable"] == 90 and r["score"] == 59


def test_high_security_finding_caps_and_important_review_caps_at_74():
    assert q.score(with_(security={"status": "assessed", "findings": [{"severity": "high"}]}))["score"] == 59
    r = q.score(with_(review={"status": "assessed", "findings": [{"severity": "important"}]}))
    assert r["uncapped"] == 91 and r["score"] == 74 and r["grade"] == "C"


def test_unknown_severity_is_an_input_error(tmp_path, capsys):
    p = tmp_path / "qa.json"
    p.write_text(json.dumps(with_(review={"status": "assessed", "findings": [{"severity": "major"}]})))
    assert q.main([str(p)]) == 2
    assert "unknown severity" in capsys.readouterr().err


def test_report_explains_every_category_and_gate_sets_exit(tmp_path, capsys):
    p = tmp_path / "qa.json"
    p.write_text(json.dumps(with_(tdd={"status": "assessed", "changed_source": ["a.py", "b.py"], "untested": ["b.py"]})))
    assert q.main([str(p), "--gate", "95"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("**QA score: 96/100, grade A (ready)**")
    for title in q.TITLES.values():
        assert f"| {title} |" in out
    assert "no test change for b.py: -4 each" in out and "| TypeScript | n/a |" in out
    assert q.main([str(p), "--gate", "97"]) == 1


def test_json_summary_line(tmp_path, capsys):
    p = tmp_path / "qa.json"
    p.write_text(json.dumps(CLEAN))
    q.main([str(p), "--json"])
    assert json.loads(capsys.readouterr().out) == {"target": "PR #3", "commit": "abc", "run_at": None,
                                                    "score": 100, "grade": "A"}


def test_template_names_every_category():
    from conftest import SKILLS
    template = json.loads((SKILLS / "sdlc-github-qa/templates/qa.json").read_text())
    assert set(q.TITLES) <= set(template)


@pytest.mark.parametrize("status", ["not_applicable", "not_assessed"])
def test_excluded_review_is_shown_as_na(status):
    r = q.score(with_(typescript={"status": status, "note": "x"}))
    assert [row for row in r["rows"] if row[0] == "typescript"][0][1] is None
