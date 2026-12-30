"""The storage interface (D-058).

The memory rules in `service.py` use only these operations. Any database can
be put behind them. SQLite-specific code lives in `sqlite_store.py` only.
A store holds exactly one namespace.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from typing import Protocol

import numpy as np

from eq_memory.model import (
    AuditRow,
    EvidenceLink,
    IdempotencyRow,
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

    def find_by_content_key(self, key: str) -> MemoryRecord | None:
        """The oldest live memory with this identical-content key, if any."""
        ...

    def memory_ties(self) -> list[tuple[str, str, str]]:
        """(kind, kept or summary, copy or original) for every merge and summary not undone."""
        ...

    def restore_untied(self, now: int) -> None:
        """Put back the copy or original of a tie whose kept memory or summary is deleted."""
        ...

    def get_idempotency(self, key: str) -> IdempotencyRow | None: ...

    def put_idempotency(self, row: IdempotencyRow) -> None: ...

    def scrub_idempotency(self, memory_id: str, marker: str) -> None:
        """Replace the stored fingerprints of a memory's operations, keeping the keys."""
        ...

    def index_version(self) -> int:
        """Counts vector changes; a saved index file is only trusted if it carries this number."""
        ...

    def bump_index_version(self) -> int: ...

    def get_by_slots(self, slot_ids: list[int]) -> dict[int, MemoryRecord]: ...

    def iter_ids(self) -> Iterator[str]: ...

    def count(self) -> int: ...

    def add_version(self, row: VersionRow) -> None: ...

    def list_versions(self, memory_id: str) -> list[VersionRow]: ...

    def purge_versions(self, memory_id: str) -> None: ...

    def add_use(self, row: UseRow) -> None: ...

    def list_uses(self, memory_id: str) -> list[UseRow]: ...

    def uses_for(self, memory_ids: list[str]) -> dict[str, list[int]]:
        """Use times (UTC ms) for many memories at once, oldest first."""
        ...

    def iter_records(self) -> Iterator[MemoryRecord]:
        """Every stored record, including deleted tombstones, in slot order."""
        ...

    def put_evidence(self, link: EvidenceLink) -> None:
        """Insert or replace the link for (belief_id, evidence_id)."""
        ...

    def evidence_for(self, belief_id: str) -> list[EvidenceLink]: ...

    def beliefs_using(self, evidence_id: str) -> list[EvidenceLink]: ...

    def add_label(self, memory_id: str, label: str | None, at: int, by: str) -> None: ...

    def list_labels(self, memory_id: str) -> list[tuple[str | None, int, str]]: ...

    def add_audit(self, row: AuditRow) -> None: ...

    def list_audit(self, memory_id: str | None = None) -> list[AuditRow]: ...

    # --- embeddings: the original vectors; any index is rebuilt from these ---

    def embedding_model(self) -> tuple[str, str, int] | None:
        """(model name, model version, dimension) used by this namespace, if any."""
        ...

    def set_embedding_model(self, name: str, version: str, dim: int) -> None: ...

    def put_embedding(
        self, slot_id: int, vector: np.ndarray, model_name: str, model_version: str
    ) -> None:
        """Store a vector. Raises ModelMismatch if the model is not the namespace's."""
        ...

    def get_embeddings(self, slot_ids: list[int]) -> dict[int, np.ndarray]: ...

    def delete_embedding(self, slot_id: int) -> None: ...

    def clear_embeddings(self) -> None:
        """Remove every vector and the recorded model (used when re-embedding)."""
        ...

    def iter_embeddings(self) -> Iterator[tuple[int, np.ndarray]]: ...

    def count_embeddings(self) -> int: ...

    def close(self) -> None: ...
