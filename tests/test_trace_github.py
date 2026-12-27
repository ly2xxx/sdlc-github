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


def test_all_pages_of_a_list_are_read(monkeypatch):
    github = GitHub("someone/greeting")
    monkeypatch.setattr(github, "json", lambda where, **query: {"jobs": list(range(query["page"] * 100, query["page"] * 100 + (100 if query["page"] < 3 else 7)))})
    assert len(github.every("runs/1/jobs", "jobs", path="a", most=1000)) == 207


@pytest.mark.parametrize("name", ["", "greeting", "a/b/c", "a/b?x=1", "--x"])
def test_a_repository_has_an_owner_and_a_name(name):
    with pytest.raises(ValueError):
        GitHub(name)
