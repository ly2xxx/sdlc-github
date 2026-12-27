"""One door to GitHub, and it only opens inwards."""
import re

import pytest

import trace_stand_in as stand
from conftest import SKILLS
from trace_github import GitHub, Unavailable

SCRIPTS = sorted((SKILLS / "sdlc-github-trace" / "scripts").glob("*.py"))


def test_every_request_is_a_get_and_the_same_one_is_made_once(monkeypatch):
    github, gh = stand.github(monkeypatch)
    assert github.json("pulls/14") == github.json("pulls/14") and github.requests == 1
    github.log(1010), github.file("tests/test_hello.py", "main"), github.diff("a", "b"), github.archive("a"), github.every("pulls", state="all")
    assert len(gh.asked) == 6 and all(one[:4] == ["gh", "api", "--method", "GET"] and len(one) == 7 for one in gh.asked)


def test_only_the_door_starts_gh():
    for path in SCRIPTS:
        text = path.read_text()
        assert path.name == "trace_github.py" or '"gh"' not in text and "'gh'" not in text and "urlopen" not in text and "http.client" not in text, path.name
        assert not re.search(r"--method\W+(POST|PUT|PATCH|DELETE)|--(raw-)?field|--input", text), path.name


def test_what_isnt_there_is_said_in_words(monkeypatch):
    github, _ = stand.github(monkeypatch)
    with pytest.raises(Unavailable, match="^GitHub has none$"):
        github.json("pulls/99")


def test_a_servers_error_is_tried_again(monkeypatch):
    class Done:
        stdout, stderr, returncode = b"[]", b"gh: Bad gateway (HTTP 502)", 1
    tries = []

    def gh(command, **options):
        tries.append(command)
        Done.returncode = int(len(tries) < 3)
        return Done
    monkeypatch.setattr("trace_github.subprocess.run", gh)
    monkeypatch.setattr("trace_github.time.sleep", lambda seconds: None)
    assert GitHub("someone/greeting").json("pulls") == [] and len(tries) == 3


def test_a_newer_gh_is_told_once_that_logs_have_colours(monkeypatch):
    asked = []

    def gh(command, **options):
        asked.append(command)

        class Done:
            told = "--allow-escape-sequences" in command
            returncode, stdout = int(not told), b"\x1b[36;1mFeature\x1b[0m\x07 x\n" if told else b""
            stderr = b"" if told else b"the response contains terminal escape sequences; pass --allow-escape-sequences to output it anyway"
        return Done
    monkeypatch.setattr("trace_github.subprocess.run", gh)
    github = GitHub("someone/greeting")
    assert (github.log(1), github.log(2)) == ("Feature x\n", "Feature x\n")
    assert [("--allow-escape-sequences" in one, one[-1][-7:]) for one in asked] == [(False, "/1/logs"), (True, "/1/logs"), (True, "/2/logs")]


def test_requests_at_the_same_time_all_learn_it(monkeypatch):
    github = GitHub("someone/greeting")

    def gh(command, **options):
        class Done:
            told = "--allow-escape-sequences" in command
            returncode, stdout, stderr = int(not told), b"x", b"" if told else b"pass --allow-escape-sequences to output it anyway"
        github._raw = ["--allow-escape-sequences"]   # what another request does while this one is on its way
        return Done
    monkeypatch.setattr("trace_github.subprocess.run", gh)
    assert github.log(1) == "x"


def test_all_pages_of_a_list_are_read(monkeypatch):
    github = GitHub("someone/greeting")
    monkeypatch.setattr(github, "json", lambda where, **query: {"jobs": list(range(query["page"] * 100, query["page"] * 100 + (100 if query["page"] < 3 else 7)))})
    assert len(github.every("runs/1/jobs", "jobs", path="a", most=1000)) == 207


@pytest.mark.parametrize("name", ["", "greeting", "a/b/c", "a/b?x=1", "--x"])
def test_a_repository_has_an_owner_and_a_name(name):
    with pytest.raises(ValueError):
        GitHub(name)
