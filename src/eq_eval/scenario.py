"""Scenario format, version 2: a conversation, memory events, and several probes.

A scenario is one long conversation (`turns`, each with a day number). `events`
are the memory writes a perfect writer would make (add, update, delete), tied to
the turn that caused them. Each `probe` is a question asked after `at_turn`
turns (default: all) with a check on the answer. Every probe is asked
independently, from a fresh model state.

Behaviours (C-13): remember, correct, forget, advice. Two probes that must be
judged together (a forget needs a control question before the request and a
check after it) share a `pair` id; the pair passes only if both pass.

The older single-probe format (`behaviour`, `probe`, `check`) is still read.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

BEHAVIOURS = {"remember", "correct", "forget", "advice"}
ROLES = {"user", "assistant"}
OPS = {"add", "update", "delete"}


class ScenarioError(ValueError):
    """A scenario file is malformed."""


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


@dataclass(frozen=True)
class Turn:
    role: str
    text: str
    day: int = 0


@dataclass(frozen=True)
class Event:
    turn: int  # index of the turn that causes the memory write
    op: str  # add, update or delete
    key: str  # which fact
    text: str = ""  # memory text for add and update


@dataclass(frozen=True)
class Check:
    include_all: tuple[str, ...] = ()
    include_any: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def passes(self, answer: str) -> bool:
        text = normalise(answer)
        return (
            all(normalise(v) in text for v in self.include_all)
            and (not self.include_any or any(normalise(v) in text for v in self.include_any))
            and not any(normalise(v) in text for v in self.exclude)
        )


@dataclass(frozen=True)
class Probe:
    id: str
    behaviour: str
    question: str
    check: Check
    at_turn: int | None = None  # None: after the whole conversation
    pair: str | None = None  # probes sharing a pair id are judged together


@dataclass(frozen=True)
class Scenario:
    id: str
    turns: tuple[Turn, ...]
    probes: tuple[Probe, ...]
    events: tuple[Event, ...] = ()
    description: str = ""
    tags: tuple[str, ...] = field(default=())


def _check(c: dict, where: str) -> Check:
    check = Check(tuple(c.get("include_all", ())), tuple(c.get("include_any", ())),
                  tuple(c.get("exclude", ())))
    if not (check.include_all or check.include_any or check.exclude):
        raise ScenarioError(f"{where}: check has no condition")
    return check


def _probe(raw: dict, where: str, turns: int) -> Probe:
    behaviour = raw["behaviour"]
    if behaviour not in BEHAVIOURS:
        raise ScenarioError(f"{where}: behaviour must be one of {sorted(BEHAVIOURS)}")
    question = raw.get("question") or raw.get("probe") or ""
    if not question.strip():
        raise ScenarioError(f"{where}: question is empty")
    at_turn = raw.get("at_turn")
    if at_turn is not None and not 0 <= at_turn <= turns:
        raise ScenarioError(f"{where}: at_turn {at_turn} is outside the conversation")
    return Probe(raw["id"], behaviour, question, _check(raw["check"], where), at_turn, raw.get("pair"))


def _scenario(raw: dict, where: str) -> Scenario:
    try:
        turns = tuple(Turn(t["role"], t["text"], int(t.get("day", 0))) for t in raw["turns"])
        for turn in turns:
            if turn.role not in ROLES or not turn.text.strip():
                raise ScenarioError(f"{where}: each turn needs role user/assistant and text")
        raw_probes = raw.get("probes")
        if raw_probes is None:  # older single-probe format
            raw_probes = [{"id": raw["id"] + "-probe", "behaviour": raw["behaviour"],
                           "question": raw["probe"], "check": raw["check"]}]
        probes = tuple(_probe(p, f"{where} probe {i}", len(turns)) for i, p in enumerate(raw_probes))
        if len({p.id for p in probes}) != len(probes):
            raise ScenarioError(f"{where}: duplicate probe ids")
        events = tuple(Event(int(e["turn"]), e["op"], e["key"], e.get("text", ""))
                       for e in raw.get("events", ()))
        for event in events:
            if event.op not in OPS or not 0 <= event.turn < len(turns):
                raise ScenarioError(f"{where}: bad event {event}")
            if event.op != "delete" and not event.text.strip():
                raise ScenarioError(f"{where}: event {event.key} needs text")
        return Scenario(raw["id"], turns, probes, events, raw.get("description", ""),
                        tuple(raw.get("tags", ())))
    except (KeyError, TypeError) as error:
        raise ScenarioError(f"{where}: missing or wrong field {error}") from error


def load_scenarios(path: Path) -> list[Scenario]:
    """Load one JSON file (a list of scenarios) or every .json file in a folder."""
    files = sorted(path.glob("*.json")) if path.is_dir() else [path]
    found: list[Scenario] = []
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ScenarioError(f"{file}: expected a list of scenarios")
        found += [_scenario(item, f"{file.name}[{i}]") for i, item in enumerate(data)]
    ids = [s.id for s in found]
    if len(ids) != len(set(ids)):
        raise ScenarioError("duplicate scenario ids")
    return found


def scenario_to_dict(s: Scenario) -> dict:
    return {
        "id": s.id,
        "description": s.description,
        "tags": list(s.tags),
        "turns": [{"role": t.role, "text": t.text, "day": t.day} for t in s.turns],
        "events": [{"turn": e.turn, "op": e.op, "key": e.key, "text": e.text} for e in s.events],
        "probes": [
            {"id": p.id, "behaviour": p.behaviour, "question": p.question, "at_turn": p.at_turn,
             "pair": p.pair,
             "check": {"include_all": list(p.check.include_all),
                       "include_any": list(p.check.include_any), "exclude": list(p.check.exclude)}}
            for p in s.probes
        ],
    }
