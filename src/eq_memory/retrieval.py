"""Retrieval: connects records, embeddings and the vector index (MVP-2).

Rules (D-048, D-044, D-031):
- Deleted memories are never returned, and their vectors are removed.
- Archived, "don't bring this up" and restricted memories are returned only
  when the search is `user_initiated` (the user raised the topic).
- A namespace uses one embedding model and version. Vectors from another
  model are refused; use `reembed_all` to move to a new model.
- The index is never the only copy: it can be rebuilt from stored vectors.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from eq_memory.embedding import Embedder
from eq_memory.model import (
    Actor,
    Kind,
    MemoryRecord,
    ModelMismatch,
    Namespace,
    SourceType,
    Status,
)
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_memory.vector_index import VectorIndex, make_index

DEFAULT_BACKEND = "turbovec"


@dataclass(frozen=True)
class SearchHit:
    record: MemoryRecord
    score: float


class MemorySearch:
    """A memory service with semantic search."""

    def __init__(
        self,
        memory: MemoryService,
        embedder: Embedder,
        backend: str = DEFAULT_BACKEND,
        index_path: Path | None = None,
    ) -> None:
        self.memory = memory
        self.store = memory.store
        self.embedder = embedder
        self.backend = backend
        self._index_path = index_path
        self._check_model()
        self.index: VectorIndex = self._open_index()

    @classmethod
    def open(
        cls,
        base_dir: Path,
        namespace: Namespace,
        embedder: Embedder,
        backend: str = DEFAULT_BACKEND,
    ) -> MemorySearch:
        store = SqliteMemoryStore.open(base_dir, namespace)
        path = Path(base_dir) / namespace.user_id / f"{namespace.memory_space}.tvim"
        return cls(MemoryService(store), embedder, backend, path)

    # --- setup ----------------------------------------------------------------

    def _check_model(self) -> None:
        current = self.store.embedding_model()
        if current is not None and current[:2] != (self.embedder.name, self.embedder.version):
            raise ModelMismatch(
                f"This memory was embedded with {current[0]} {current[1]}; "
                f"got {self.embedder.name} {self.embedder.version}. "
                "Use reembed_all to switch models."
            )

    def _source(self, slot_ids: Sequence[int]) -> np.ndarray:
        found = self.store.get_embeddings(list(slot_ids))
        return np.stack([found[s] for s in slot_ids])

    def _open_index(self) -> VectorIndex:
        stored = [slot for slot, _ in self.store.iter_embeddings()]
        index = make_index(self.backend, self.embedder.dim, self._source,
                           self._index_path, stored)
        if len(index) != len(stored):  # missing, stale or damaged: rebuild from vectors
            index = self._build_fresh()
        return index

    def _build_fresh(self) -> VectorIndex:
        index = make_index(self.backend, self.embedder.dim, self._source,
                           self._index_path, fresh=True)
        batch_ids: list[int] = []
        batch_vecs: list[np.ndarray] = []
        for slot, vector in self.store.iter_embeddings():
            batch_ids.append(slot)
            batch_vecs.append(vector)
            if len(batch_ids) >= 10_000:
                index.add(batch_ids, np.stack(batch_vecs))
                batch_ids, batch_vecs = [], []
        if batch_ids:
            index.add(batch_ids, np.stack(batch_vecs))
        index.save()
        return index

    def rebuild_index(self) -> None:
        """Drop the index and rebuild it from the stored vectors."""
        self.index = self._build_fresh()

    # --- changing memories ------------------------------------------------------

    def add_memory(
        self, content: str, kind: Kind, source_type: SourceType, actor: Actor, **options
    ) -> MemoryRecord:
        with self.store.transaction():
            record = self.memory.add_memory(content, kind, source_type, actor, **options)
            vector = self.embedder.embed_documents([record.content])[0]
            self.store.put_embedding(record.slot_id, vector, self.embedder.name,
                                     self.embedder.version)
        self.index.add([record.slot_id], vector[None, :])
        self.index.save()
        return record

    def update_content(
        self, memory_id: str, new_content: str, actor: Actor, reason: str
    ) -> MemoryRecord:
        with self.store.transaction():
            record = self.memory.update_content(memory_id, new_content, actor, reason)
            vector = self.embedder.embed_documents([record.content])[0]
            self.store.put_embedding(record.slot_id, vector, self.embedder.name,
                                     self.embedder.version)
        self.index.remove(record.slot_id)
        self.index.add([record.slot_id], vector[None, :])
        self.index.save()
        return record

    def delete(self, memory_id: str, actor: Actor, reason: str) -> MemoryRecord:
        with self.store.transaction():
            record = self.memory.delete(memory_id, actor, reason)
            self.store.delete_embedding(record.slot_id)
        self.index.remove(record.slot_id)
        self.index.save()
        return record

    def reembed_all(self, embedder: Embedder) -> int:
        """Move the namespace to a new embedding model. Returns vectors written."""
        slots = [(self.store.get(mid)) for mid in self.store.iter_ids()]
        live = [r for r in slots if r is not None and r.status is not Status.DELETED]
        vectors = embedder.embed_documents([r.content for r in live]) if live else []
        with self.store.transaction():
            self.store.clear_embeddings()
            for record, vector in zip(live, vectors, strict=True):
                self.store.put_embedding(record.slot_id, vector, embedder.name,
                                         embedder.version)
            if not live:
                self.store.set_embedding_model(embedder.name, embedder.version,
                                               embedder.dim)
        self.embedder = embedder
        self.rebuild_index()
        return len(live)

    # --- searching ------------------------------------------------------------

    def search(
        self, query: str, k: int = 10, user_initiated: bool = False
    ) -> list[SearchHit]:
        """Find memories related to `query`. Does not record a use."""
        if k <= 0 or len(self.index) == 0:
            return []
        vector = self.embedder.embed_query(query)
        fetch = max(3 * k, 30)
        hits: list[SearchHit] = []
        while True:
            raw = self.index.search(vector, fetch)
            records = self.store.get_by_slots([slot for slot, _ in raw])
            hits = []
            for slot, score in raw:
                record = records.get(slot)
                if record is not None and self._visible(record, user_initiated):
                    hits.append(SearchHit(record, score))
                    if len(hits) == k:
                        return hits
            if len(raw) < fetch or fetch >= len(self.index):
                return hits
            fetch *= 4

    @staticmethod
    def _visible(record: MemoryRecord, user_initiated: bool) -> bool:
        if record.status is Status.DELETED:
            return False
        if user_initiated:
            return True
        return not (
            record.dont_raise or record.restricted or record.status is Status.ARCHIVED
        )

    def close(self) -> None:
        self.store.close()
