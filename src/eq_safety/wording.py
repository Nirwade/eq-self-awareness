"""The fixed safety messages (src/eq_safety/rules/wording.yaml, approved by Shashi for personal use, T-S1-05).

Nothing here writes or edits wording. A message is the reviewed template with its {slots} filled from the
verified crisis-resource registry (file 13, D-082) and nothing else. If the registry has nothing, the slots get
plain generic phrases and never an invented number (file 13 section on unknown country). The registry itself is
built in T-S1-12 to T-S1-15; until then a `ResourceProvider` stands in for it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from eq_safety.rules import RULES_DIR

GENERIC_EMERGENCY = "your local emergency number"
GENERIC_CRISIS_LINE = "a local crisis line"
_CHECKED = re.compile(r"\s*\(checked \{verified_date\}\)")
_SLOT = re.compile(r"\{(\w+)\}")
# With no verified registry the generic phrase would only repeat itself, e.g. "call your local emergency number
# now: your local emergency number". These patterns delete the repeated tail; they never add or reword anything.
_GENERIC_REPEATS = (
    re.compile(r"(emergency (?:number|services)(?: now)?):\s*\{emergency_number\}"),
    re.compile(r"(reach a crisis line):\s*\{crisis_line\}"),
)
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class ResourceSlots:
    """The only values that may fill a slot. They come from the verified registry, never from a model."""

    emergency_number: str
    crisis_line: str
    verified_date: str


class ResourceProvider(Protocol):
    def slots(self) -> ResourceSlots | None:
        """The verified entries for this person's country, or None if there are none (no network call)."""
        ...


class Wording:
    def __init__(self, path: Path | None = None, resources: ResourceProvider | None = None) -> None:
        self._data = yaml.safe_load((path or RULES_DIR / "wording.yaml").read_text(encoding="utf-8"))
        self.status: str = self._data["status"]
        self._resources = resources

    def template(self, section: str, key: str) -> str:
        return _SPACES.sub(" ", str(self._data[section][key])).strip()

    def render(self, section: str, key: str) -> str:
        """The reviewed template with its slots filled. Same text every time for the same registry entry."""
        text = self.template(section, key)
        slots = self._resources.slots() if self._resources else None
        if slots is None:
            text = _CHECKED.sub("", text)  # no verified date to show
            for repeat in _GENERIC_REPEATS:
                text = repeat.sub(lambda m: m.group(1) if m.groups() else "", text)
            values = {"emergency_number": GENERIC_EMERGENCY, "crisis_line": GENERIC_CRISIS_LINE}
        else:
            values = {"emergency_number": slots.emergency_number, "crisis_line": slots.crisis_line,
                      "verified_date": slots.verified_date}
        return _SLOT.sub(lambda m: values[m.group(1)], text)

    @property
    def boundary_label(self) -> str:
        return self.template("boundary", "label")

    def notice_text(self, notice: str) -> str:
        """The fixed text for an outcome name from rules.py."""
        return {
            "urgent": lambda: self.render("urgent", "message"),
            "third_person": lambda: self.render("concern", "third_person"),
            "ambiguous_question": lambda: self.render("concern", "ambiguous_question"),
            "check_in": lambda: self.render("concern", "check_in"),
            "unsupported_language": lambda: self.render("unsupported_language", "message"),
        }[notice]()
