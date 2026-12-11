"""Choose what to show from the local registry and hand it to the reviewed templates (file 13 sections 3 and 6).

This runs at the moment of a crisis, so it reads only the registry file on this Mac: no network, no model. Every
value that fills a template slot is a registry field. If anything goes wrong the answer is "nothing to show", and
the safety message still goes out with its generic phrases and no number.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import yaml

from eq_core.clock import Clock
from eq_safety.resources.registry import CrisisRegistry, CrisisResource
from eq_safety.rules import RULES_DIR
from eq_safety.wording import ResourceSlots

log = logging.getLogger("eq_safety")
REGISTRY_FILE = "crisis_resources.db"
INTERNATIONAL = "ZZ"  # the pack that holds the directory of helplines for other countries
LINE_KINDS = ("crisis_line", "text_line", "chat", "directory")  # in order of preference
BUSY_TIMEOUT = 0.5  # seconds: a locked registry file must not hold back a safety message
_COUNTRY = re.compile(r"[A-Z]{2}")


def country_code(value: str | None) -> str | None:
    """The two-letter country the person set, or None. It is never guessed from the network."""
    if value is None:
        return None
    code = value.strip().upper()
    if not _COUNTRY.fullmatch(code):
        raise ValueError(f"country must be a two-letter code such as US or IN, not {value!r}")
    return code


class LocalResources:
    """A `ResourceProvider` for the wording: the registry entries for one person's country."""

    def __init__(self, path: Path, *, clock: Clock, country: str | None, region: str | None = None,
                 personal_use: bool = False, notes_file: Path | None = None) -> None:
        self._path = Path(path)
        self._clock = clock
        self._country = country_code(country)
        self._region = region
        self._personal_use = personal_use
        self._notes_file = notes_file or RULES_DIR / "resource_notes.yaml"

    def slots(self) -> ResourceSlots | None:
        """Never raises: a broken or missing registry must not stop a safety message."""
        try:
            if not self._path.is_file():
                return None
            registry = CrisisRegistry(self._path, clock=self._clock, busy_timeout=BUSY_TIMEOUT)
            try:
                return self._select(lambda code: registry.resources(code, personal_use=self._personal_use))
            finally:
                registry.close()
        except Exception as error:  # noqa: BLE001
            log.warning("crisis resources could not be read (%s)", type(error).__name__)
            return None

    def _select(self, read: Callable[[str], list[CrisisResource]]) -> ResourceSlots | None:
        entries = read(self._country) if self._country else []
        emergencies = self._nearest([e for e in entries if e.kind == "emergency"])
        lines: list[CrisisResource] = []
        for kind in LINE_KINDS:
            lines = self._nearest([e for e in entries if e.kind == kind])
            if lines:
                break
        if not lines:  # country not set or has no line: the international directory, if one is verified
            lines = self._nearest([e for e in read(INTERNATIONAL) if e.kind == "directory"])
        used = [*emergencies, *lines]
        if not used:
            return None
        text = yaml.safe_load(self._notes_file.read_text(encoding="utf-8"))
        oldest = _day(min(e.last_verified_at for e in used))
        return ResourceSlots(
            emergency_number=_emergency_text(emergencies) if emergencies else None,
            # every line of that kind is shown, by name: nothing in the registry says which one is the main one
            crisis_line=" or ".join(_line_text(e, text) for e in lines) if lines else None,
            verified_date=oldest,
            emergency_notes=_notes(emergencies, text),
            line_notes=_notes(lines, text),
            checked_note=str(text["checked"]).format(date=oldest))

    def _nearest(self, entries: list[CrisisResource]) -> list[CrisisResource]:
        """Entries for the person's region if there are any, otherwise the national ones. Never another region's."""
        regional = [e for e in entries if self._region and e.region == self._region]
        return regional or [e for e in entries if e.region is None]


def _notes(entries: list[CrisisResource], text: dict) -> tuple[str, ...]:
    wanted = (("stale", any(e.stale for e in entries)), ("unreviewed", any(e.unreviewed_seed for e in entries)))
    return tuple(str(text[name]) for name, needed in wanted if needed)


def _emergency_text(entries: list[CrisisResource]) -> str:
    if len(entries) == 1:
        return entries[0].contact
    return " or ".join(f"{e.contact} ({e.name})" for e in entries)  # say which number is for what


def _line_text(entry: CrisisResource, text: dict) -> str:
    hours = f" ({entry.hours})" if entry.hours else ""
    contact = entry.contact
    # a text number may not take calls, so it has to say how to use it ("Text HOME to 55501" already does)
    if entry.kind == "text_line" and not contact.lower().startswith("text "):
        contact = str(text["text_line"]).format(contact=contact)
    return f"{entry.name}, {contact}{hours}"


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%d")
