"""The one door to GitHub, and it only opens inwards.

The book's idea: LiteLLM (chapter 4), one gateway that every call goes through, so that rules, retries and counting are in
one place. There the calls go to models, here to GitHub; the idea is the same.
Ours: every request is a GET, made by GitHub's own program `gh` with the sign-in it already has. This file is the only one
that starts it, so nothing else in the skill can change anything on GitHub. LiteLLM adds what this doesn't need: many
providers behind one interface, budgets and keys for each user.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from urllib.parse import quote, urlencode

RAW_TEXT = "--allow-escape-sequences"   # newer versions of gh want it for logs; older ones don't know it
DIFF, RAW = "application/vnd.github.diff", "application/vnd.github.raw+json"


class Unavailable(Exception):
    """GitHub doesn't have it, or doesn't give it. Its text says why, in a few words."""


def text(answer: bytes) -> str:
    """An answer as text, without the signs that would colour or steer a terminal."""
    return re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", answer.decode("utf-8", "replace"))


class GitHub:
    def __init__(self, repository: str) -> None:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
            raise ValueError(f"{repository!r} is no owner/name")
        self.repository, self.requests, self._kept, self._raw = repository, 0, {}, []

    def get(self, path: str, accept: str = "application/vnd.github+json", /, **query: object) -> bytes:
        """The answer to one GET request. The same request is only made once."""
        path = f"repos/{self.repository}/{path}".rstrip("/") + ("?" + urlencode(query) if query else "")
        if (path, accept) not in self._kept:
            self._kept[path, accept] = self._ask(["gh", "api", "--method", "GET", "-H", f"Accept: {accept}", path])
        return self._kept[path, accept]

    def _ask(self, command: list[str]) -> bytes:
        for wait in (1, 3, 0):
            self.requests += 1
            try:
                done = subprocess.run(asked := [*command[:-1], *self._raw, command[-1]], capture_output=True, timeout=120)
            except FileNotFoundError:
                raise SystemExit("This needs GitHub's program gh, signed in: https://cli.github.com, then `gh auth login`.") from None
            except subprocess.TimeoutExpired:
                raise Unavailable("GitHub didn't answer in two minutes") from None
            if done.returncode == 0:
                return done.stdout
            said = done.stderr.decode(errors="replace").strip()
            if RAW_TEXT in said and RAW_TEXT not in asked:   # another request may have learnt it meanwhile
                self._raw = [RAW_TEXT]   # safe here: the answer isn't shown in a terminal, and `text` takes the signs out
                continue
            if not wait or not re.search(r"HTTP 5\d\d", said):
                break
            time.sleep(wait)
        code = re.search(r"HTTP (\d+)", said)
        why = {"404": "GitHub has none", "410": "GitHub has deleted it", "403": "GitHub doesn't allow it", "406": "it is too large"}
        raise Unavailable(why.get(code[1] if code else "", said.splitlines()[-1][:200] if said else "gh failed"))

    def json(self, path: str, /, **query: object) -> dict | list:
        return json.loads(self.get(path, **query))

    def every(self, path: str, key: str = "", /, most: int = 1000, **query: object) -> list[dict]:
        """All pages of a list."""
        found: list[dict] = []
        for page in range(1, most // 100 + 1):
            answer = self.json(path, per_page=100, page=page, **query)
            some = answer[key] if key else answer
            found += some
            if len(some) < 100:
                break
        return found

    def file(self, path: str, ref: str) -> str:
        return text(self.get(f"contents/{quote(path)}", RAW, ref=ref))

    def log(self, job: int) -> str:
        return text(self.get(f"actions/jobs/{job}/logs"))

    def diff(self, base: str, head: str) -> str:
        """What `head` changed since it left `base`, as git writes it."""
        return self.get(f"compare/{quote(base, safe='')}...{quote(head, safe='')}", DIFF).decode("utf-8", "replace")

    def archive(self, commit: str) -> bytes:
        """Every file at that commit, as a tar.gz."""
        return self.get(f"tarball/{quote(commit, safe='')}")
