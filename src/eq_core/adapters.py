"""Adapters: connect a port to something real.

`InMemoryMemory` keeps memories in a dict: for tests and for modules that need a stand-in.
`MemoryServiceAdapter` puts the memory package's `MemoryService` behind `MemoryPort`.

Both follow the port's rules and raise `MemoryRuleError` for a rule break; tests/test_bus_ports.py runs the same
cases against both. The stand-in repeats only the rules the port states, not every rule inside the memory package.

This file is the one place in eq_core that is allowed to know another package (eq_memory), and it imports it only
inside the adapter, never at the top, so `import eq_core` stays light. The import-boundary test enforces that.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

from eq_core.ports import (
    ACTORS,
    DELETE_REASONS,
    KINDS,
    SOURCES,
    MemoryItem,
    MemoryRuleError,
)

if TYPE_CHECKING:
    from eq_memory.service import MemoryService

_SPACES = re.compile(r"\s+")


def _same_wording(text: str) -> str:
    """Case, spacing and end punctuation do not make a fact different (same rule as the memory package)."""
    return _SPACES.sub(" ", unicodedata.normalize("NFKC", text).casefold()).strip().rstrip(" .,;:!?")


def _check_choice(name: str, value: str, allowed: tuple[str, ...]) -> None:
    if value not in allowed:
        raise MemoryRuleError(f"{name} must be one of: {', '.join(allowed)}")


class InMemoryMemory:
    """A MemoryPort that keeps everything in a dict."""

    def __init__(self) -> None:
        self._items: dict[str, MemoryItem] = {}
        self._next = 1

    def remember(
        self, text: str, kind: str = "episodic", source: str = "user", actor: str = "system"
    ) -> MemoryItem:
        if not text.strip():
            raise MemoryRuleError("memory text is empty")
        _check_choice("kind", kind, KINDS)
        _check_choice("source", source, SOURCES)
        _check_choice("actor", actor, ACTORS)
        if actor == "llm" and source == "user":
            raise MemoryRuleError("the AI cannot store its own output as the user's memory")
        wording = _same_wording(text)
        for item in self._items.values():
            if item.kind == kind and _same_wording(item.text) == wording:
                return item
        item = MemoryItem(f"m{self._next}", text, kind)
        self._next += 1
        self._items[item.memory_id] = item
        return item

    def recall(self, memory_id: str) -> MemoryItem | None:
        return self._items.get(memory_id)

    def forget(self, memory_id: str, reason: str = "user_requested", actor: str = "system") -> bool:
        _check_choice("reason", reason, DELETE_REASONS)
        _check_choice("actor", actor, ACTORS)
        return self._items.pop(memory_id, None) is not None

    def count(self) -> int:
        return len(self._items)


class MemoryServiceAdapter:
    """A MemoryPort backed by `eq_memory.MemoryService`. Memory keeps owning its rules; this only translates
    values, passes the actor through (so the memory package's actor rules apply) and turns rule errors into
    `MemoryRuleError`."""

    def __init__(self, service: MemoryService) -> None:
        self._service = service

    def remember(
        self, text: str, kind: str = "episodic", source: str = "user", actor: str = "system"
    ) -> MemoryItem:
        from eq_memory.model import Actor, Kind, MemoryError_, SourceType

        try:
            record = self._service.add_memory(text, Kind(kind), SourceType(source), Actor(actor))
        except (MemoryError_, ValueError) as exc:
            raise MemoryRuleError(str(exc)) from exc
        return MemoryItem(record.memory_id, record.content, record.kind.value)

    def recall(self, memory_id: str) -> MemoryItem | None:
        from eq_memory.model import NotFound, Status

        try:
            record = self._service.recall(memory_id)
        except NotFound:
            return None
        if record.status is Status.DELETED:
            return None
        return MemoryItem(record.memory_id, record.content, record.kind.value)

    def forget(self, memory_id: str, reason: str = "user_requested", actor: str = "system") -> bool:
        from eq_memory.model import Actor, MemoryError_, NotFound

        try:
            self._service.delete(memory_id, Actor(actor), reason)
        except NotFound:
            return False
        except (MemoryError_, ValueError) as exc:
            raise MemoryRuleError(str(exc)) from exc
        return True

    def count(self) -> int:
        from eq_memory.model import Status

        return sum(1 for r in self._service.store.iter_records() if r.status is not Status.DELETED)
