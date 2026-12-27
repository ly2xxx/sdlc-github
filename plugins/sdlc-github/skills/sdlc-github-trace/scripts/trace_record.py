"""What a trace must look like.

The book's idea: Pydantic (chapter 2), clear objects that can be checked. A class lists its fields and their kinds, and a
field that is missing, unknown or of another kind is refused with its name, so a mistake shows where it is made.
Ours: dataclasses and the one function `checked`, because a skill's script has to run where nothing is installed. The real
library adds much more: converting values, rules for one field, error lists, JSON schemas.
The names are the ones that OpenTelemetry uses (chapter 8); `call`, `rules` and `Task` are ours.
"""
from __future__ import annotations

import hashlib
import json
import types
import typing
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from datetime import datetime

Value = str | bool | int | float | list[str]


@dataclass
class Event:
    """Something that happened at one moment of a step."""
    name: str
    timestamp: datetime
    attributes: dict[str, Value] = field(default_factory=dict)


@dataclass
class Part:
    """One part of a question to the model: a document, a file, a list."""
    name: str
    letters: int   # that the question had of it
    shown: str     # "whole", "cut" or "left out"


@dataclass
class Call:
    """One question to the model. How long it took is its span's time."""
    model: str
    parts: list[Part] = field(default_factory=list)   # empty when it isn't known


@dataclass
class Rule:
    """One thing that code decided: what it needed, what it found, and what was wrong."""
    name: str
    needed: str
    found: str
    passed: bool
    problems: list[str] = field(default_factory=list)


@dataclass
class Span:
    """One step of a run."""
    name: str
    span_id: str
    parent_id: str | None
    start_time: datetime
    end_time: datetime | None = None   # none: it was never seen to end
    status: str = "UNSET"              # "OK", "ERROR", or "UNSET" when it was stopped or left out
    description: str = ""              # what went wrong
    attributes: dict[str, Value] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    call: Call | None = None
    rules: list[Rule] = field(default_factory=list)


@dataclass
class Run:
    """One run of the pipeline: one trace. The first span is the run itself."""
    trace_id: str
    run_url: str
    started_by: str
    conclusion: str
    spans: list[Span]
    missing: list[str] = field(default_factory=list)   # what GitHub no longer has, or doesn't give


@dataclass
class Requirement:
    """One "Done when" item of the intent, and what stands behind it."""
    text: str
    behaviours: list[int]   # their numbers in spec.md
    phases: list[str]
    doubted: list[int]      # the behaviours that the review didn't call met


@dataclass
class Promise:
    """A test that the plan promised."""
    name: str
    phase: str
    found: bool
    closest: str = ""   # the name in the same file that is most like it


@dataclass
class Task:
    """A feature's whole way: every run of the pipeline that worked on it, and what stands behind each requirement."""
    repository: str
    feature: str
    title: str
    documents: str      # the address of intent.md, spec.md and plan.md; "" when there are none
    pull_request: str   # its address; "" when there is none
    state: str          # "merged", "open", "closed", "no pull request"
    runs: list[Run]
    between: list[Span] = field(default_factory=list)   # pull requests that were merged while no run waited for them
    requirements: list[Requirement] = field(default_factory=list)
    promises: list[Promise] = field(default_factory=list)
    verdict: str = ""
    concerns: int = 0
    first: list[str] = field(default_factory=list)      # what to read first, the most important one on top
    missing: list[str] = field(default_factory=list)
    version: int = 1


def new_id(length: int, *parts: object) -> str:
    """The same run always gets the same ids, so two traces of it can be compared."""
    return hashlib.sha256("\n".join(map(str, parts)).encode()).hexdigest()[:length]


def checked(kind: object, value: object, where: str) -> object:
    """`value`, checked to be a `kind`; dataclasses and times are made from what JSON has of them."""
    origin, inside = typing.get_origin(kind), typing.get_args(kind)
    if origin in (typing.Union, types.UnionType):
        for one in inside:
            try:
                return checked(one, value, where)
            except ValueError:
                continue
    elif is_dataclass(kind) and isinstance(value, dict):
        known = typing.get_type_hints(kind)
        if wrong := set(value) - set(known):
            raise ValueError(f"{where}: unknown field {sorted(wrong)[0]}")
        try:
            return kind(**{name: checked(known[name], one, f"{where}.{name}") for name, one in value.items()})
        except TypeError as error:
            raise ValueError(f"{where}: {error}") from None
    elif is_dataclass(kind) and isinstance(value, kind):
        for one in fields(kind):
            checked(typing.get_type_hints(kind)[one.name], getattr(value, one.name), f"{where}.{one.name}")
        return value
    elif origin is list and isinstance(value, list):
        return [checked(inside[0], one, f"{where}.{n}") for n, one in enumerate(value)]
    elif origin is dict and isinstance(value, dict):
        return {checked(str, key, where): checked(inside[1], one, f"{where}.{key}") for key, one in value.items()}
    elif kind is datetime and isinstance(value, (str, datetime)):
        when = datetime.fromisoformat(value) if isinstance(value, str) else value
        if when.tzinfo:
            return when
    elif kind is type(None) and value is None or isinstance(kind, type) and type(value) is kind:
        return value
    raise ValueError(f"{where}: {str(value)[:60]!r} is no {getattr(kind, '__name__', kind)}")


def dump(task: Task) -> str:
    """The trace as JSON, after checking it."""
    return json.dumps(asdict(checked(Task, task, "trace")), ensure_ascii=False, indent=1, default=lambda when: when.isoformat())


def load(text: str) -> Task:
    """A trace that was saved, checked again."""
    return checked(Task, json.loads(text), "trace")
