"""The storage interface (D-058).

The memory rules in `service.py` use only these operations. Any database can
be put behind them. SQLite-specific code lives in `sqlite_store.py` only.
A store holds exactly one namespace.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from typing import Protocol

from eq_memory.model import (
    AuditRow,
    EvidenceLink,
    MemoryRecord,
    Namespace,
    UseRow,
    VersionRow,
)


class MemoryStore(Protocol):
    namespace: Namespace

    def transaction(self) -> AbstractContextManager[None]:
        """All writes inside the block succeed together or not at all."""
        ...

    def insert(self, record: MemoryRecord) -> MemoryRecord:
        """Store a new record and return it with its `slot_id` set."""
        ...

    def get(self, memory_id: str) -> MemoryRecord | None: ...

    def replace(self, record: MemoryRecord) -> None:
        """Overwrite the row of an existing record (matched by memory_id)."""
        ...

    def iter_ids(self) -> Iterator[str]: ...

    def count(self) -> int: ...

    def add_version(self, row: VersionRow) -> None: ...

    def list_versions(self, memory_id: str) -> list[VersionRow]: ...

    def purge_versions(self, memory_id: str) -> None: ...

    def add_use(self, row: UseRow) -> None: ...

    def list_uses(self, memory_id: str) -> list[UseRow]: ...

    def put_evidence(self, link: EvidenceLink) -> None:
        """Insert or replace the link for (belief_id, evidence_id)."""
        ...

    def evidence_for(self, belief_id: str) -> list[EvidenceLink]: ...

    def beliefs_using(self, evidence_id: str) -> list[EvidenceLink]: ...

    def add_label(self, memory_id: str, label: str | None, at: int, by: str) -> None: ...

    def list_labels(self, memory_id: str) -> list[tuple[str | None, int, str]]: ...

    def add_audit(self, row: AuditRow) -> None: ...

    def list_audit(self, memory_id: str | None = None) -> list[AuditRow]: ...

    def close(self) -> None: ...
