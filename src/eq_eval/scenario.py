"""Scenario format: a short conversation, one question, and a check on the answer.

Behaviours tested (C-13): remember, correct, forget, advice. A scenario is
plain JSON so it can be written by hand and reviewed. Matching is done on
normalised text (lower case, punctuation removed, spaces collapsed).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

BEHAVIOURS = {"remember", "correct", "forget", "advice"}
ROLES = {"user", "assistant"}


class ScenarioError(ValueError):
    """A scenario file is malformed."""


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


@dataclass(frozen=True)
class Turn:
    role: str
    text: str
    day: int = 0  # days since the first turn, for time-gap scenarios


@dataclass(frozen=True)
class Check:
    include_all: tuple[str, ...] = ()  # every value must appear in the answer
    include_any: tuple[str, ...] = ()  # at least one value must appear
    exclude: tuple[str, ...] = ()  # none of these may appear

    def passes(self, answer: str) -> bool:
        text = normalise(answer)
        return (
            all(normalise(v) in text for v in self.include_all)
            and (not self.include_any or any(normalise(v) in text for v in self.include_any))
            and not any(normalise(v) in text for v in self.exclude)
        )


@dataclass(frozen=True)
class Scenario:
    id: str
    behaviour: str
    turns: tuple[Turn, ...]
    probe: str
    check: Check
    description: str = ""
    tags: tuple[str, ...] = field(default=())


def _scenario(raw: dict, where: str) -> Scenario:
    try:
        behaviour = raw["behaviour"]
        if behaviour not in BEHAVIOURS:
            raise ScenarioError(f"{where}: behaviour must be one of {sorted(BEHAVIOURS)}")
        turns = tuple(Turn(t["role"], t["text"], int(t.get("day", 0))) for t in raw["turns"])
        for turn in turns:
            if turn.role not in ROLES or not turn.text.strip():
                raise ScenarioError(f"{where}: each turn needs role user/assistant and text")
        probe = raw["probe"]
        if not probe.strip():
            raise ScenarioError(f"{where}: probe is empty")
        c = raw["check"]
        check = Check(tuple(c.get("include_all", ())), tuple(c.get("include_any", ())),
                      tuple(c.get("exclude", ())))
        if not (check.include_all or check.include_any or check.exclude):
            raise ScenarioError(f"{where}: check has no condition")
        return Scenario(raw["id"], behaviour, turns, probe, check,
                        raw.get("description", ""), tuple(raw.get("tags", ())))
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
