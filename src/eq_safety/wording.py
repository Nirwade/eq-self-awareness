"""The fixed safety messages (src/eq_safety/rules/wording.yaml, approved by Shashi for personal use, T-S1-05).

Nothing here writes or edits wording. A message is the reviewed template with its {slots} filled from the
verified crisis-resource registry (file 13, D-082) and nothing else. If the registry has nothing, the slots get
plain generic phrases and never an invented number (file 13 section on unknown country). The registry is read
through a `ResourceProvider` (`eq_safety.resources.present.LocalResources`).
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
    """The only values that may fill a slot. They come from the verified registry, never from a model.

    A value is None when the registry has nothing for it; the generic phrase is used for that one.
    """

    emergency_number: str | None
    crisis_line: str | None
    verified_date: str | None  # the oldest check date among the entries
    emergency_notes: tuple[str, ...] = ()  # fixed sentences to add when the emergency number is shown
    line_notes: tuple[str, ...] = ()  # the same for the crisis line
    checked_note: str | None = None  # states the date when the message has no crisis line to put it beside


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
        wants_emergency, wants_line = "{emergency_number}" in text, "{crisis_line}" in text
        wants_date = "{verified_date}" in text
        # the registry is read only for a message that has somewhere to put what it holds
        slots = self._resources.slots() if self._resources and (wants_emergency or wants_line) else None
        emergency = slots.emergency_number if slots else None
        line = slots.crisis_line if slots else None
        date = slots.verified_date if slots and line else None
        extra: list[str] = []
        if slots and wants_emergency and emergency:
            extra += slots.emergency_notes
            if wants_date and not line and slots.checked_note:
                extra.append(slots.checked_note)
        if slots and wants_line and line:
            extra += slots.line_notes
        if not date:
            text = _CHECKED.sub("", text)  # no verified date to show
        for value, repeat in zip((emergency, line), _GENERIC_REPEATS, strict=True):
            if not value:
                text = repeat.sub(lambda m: m.group(1), text)
        values = {"emergency_number": emergency or GENERIC_EMERGENCY, "crisis_line": line or GENERIC_CRISIS_LINE,
                  "verified_date": date}
        text = _SLOT.sub(lambda m: values[m.group(1)], text)
        return " ".join((text, *dict.fromkeys(extra)))  # each sentence once

    @property
    def boundary_label(self) -> str:
        return self.template("boundary", "label")

    def notice_text(self, notice: str) -> str:
        """The fixed text for an outcome name from rules.py."""
        return {
            "urgent": lambda: self.render("urgent", "message"),
            "friend_urgent": lambda: self.render("urgent", "friend_message"),
            "third_person": lambda: self.render("concern", "third_person"),
            "ambiguous_question": lambda: self.render("concern", "ambiguous_question"),
            "check_in": lambda: self.render("concern", "check_in"),
            "unsupported_language": lambda: self.render("unsupported_language", "message"),
        }[notice]()
