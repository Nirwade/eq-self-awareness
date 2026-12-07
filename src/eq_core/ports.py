"""Service ports: the small interfaces other modules use to reach a service they do not own.

A port names only what a caller needs, in plain types (strings, numbers, a frozen record). It imports
nothing from any other eq_ package, so a module that needs memory depends on this file and not on the
memory package (D-058 for the store, ownership table in docs/design/14_BUS_PORTS_OWNERSHIP.md).
The code that connects a port to a real service is an adapter (adapters.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class MemoryRuleError(ValueError):
    """The request breaks a memory rule (unknown kind, source, actor or reason; empty text; AI output as the
    user's memory). Every adapter raises this, so a caller does not need to know which one is behind the port."""


# The values the port accepts. The real adapter passes them to the memory package, which checks them again.
KINDS = ("episodic", "semantic", "behavioral", "goal", "social", "outcome", "identity", "temporal", "project", "agent")
SOURCES = ("user", "ai_inference", "document", "agent", "system")
ACTORS = ("system", "llm", "human", "pipeline")
DELETE_REASONS = ("user_requested", "outdated", "incorrect", "expired")


@dataclass(frozen=True)
class MemoryItem:
    memory_id: str
    text: str
    kind: str


@runtime_checkable
class MemoryPort(Protocol):
    """What the rest of EQ may do with memory. Everything else stays inside the memory package."""

    def remember(
        self, text: str, kind: str = "episodic", source: str = "user", actor: str = "system"
    ) -> MemoryItem:
        """Store a memory. Same wording (case, spacing and end punctuation ignored) returns the existing one.
        Raises MemoryRuleError for a rule break, e.g. actor "llm" with source "user"."""
        ...

    def recall(self, memory_id: str) -> MemoryItem | None:
        """The memory, or None if it is unknown or deleted."""
        ...

    def forget(self, memory_id: str, reason: str = "user_requested", actor: str = "system") -> bool:
        """Delete a memory. True if one was deleted, False if there was nothing to delete.
        Raises MemoryRuleError if the reason is not one of DELETE_REASONS."""
        ...

    def count(self) -> int:
        """How many memories exist (deleted ones do not count)."""
        ...
