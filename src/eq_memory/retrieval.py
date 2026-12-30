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

import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from eq_memory import forget, limits, trust
from eq_memory.embedding import Embedder
from eq_memory.lifecycle import time_state
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    MemoryRecord,
    ModelMismatch,
    Namespace,
    SourceType,
    Status,
    TimeState,
)
from eq_memory.ranking import (
    DEFAULT,
    RankingConfig,
    accessibility_level,
    accessibility_score,
    boost,
    combine,
    importance_score,
    scale_relevance,
    select_profile,
)
from eq_memory.service import MemoryService, _now_ms
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_memory.vector_index import VectorIndex, make_index

log = logging.getLogger(__name__)

DEFAULT_BACKEND = "turbovec"


@dataclass(frozen=True)
class SearchHit:
    """One result with the breakdown of why it ranked where it did."""

    record: MemoryRecord
    score: float  # final ranking score, 0..1
    relevance: float = 0.0  # cosine similarity to the question
    relevance_scaled: float = 0.0  # scaled across the candidates, 0..1
    importance_scaled: float = 0.0  # (importance - 1) / 9
    boost: float = 0.0  # profile-weighted mean of importance and accessibility
    base_level: float = 0.0  # ACT-R base level B (before the S-curve)
    accessibility: float = 0.0  # B mapped to 0..1
    use_count: int = 0
    profile: str = DEFAULT
    time_state: TimeState = TimeState.PRESENT
    trust: str = "unverified"  # where it comes from (eq_memory.trust)
    active_support: bool = False


class MemorySearch:
    """A memory service with semantic search."""

    def __init__(
        self,
        memory: MemoryService,
        embedder: Embedder,
        backend: str = DEFAULT_BACKEND,
        index_path: Path | None = None,
        ranking: RankingConfig | None = None,
        clock: Callable[[], int] = _now_ms,
    ) -> None:
        self.ranking = ranking or RankingConfig()
        self._clock = clock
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
        ranking: RankingConfig | None = None,
    ) -> MemorySearch:
        store = SqliteMemoryStore.open(base_dir, namespace)
        path = Path(base_dir) / namespace.user_id / f"{namespace.memory_space}.tvim"
        try:
            search = cls(MemoryService(store), embedder, backend, path, ranking)
            search._finish_interrupted_deletions()
            return search
        except BaseException:
            store.close()  # a failed open must not keep the database locked
            raise

    # --- setup ----------------------------------------------------------------

    def _finish_interrupted_deletions(self) -> None:
        """A deletion cut short by a stop is finished at the next open (file 08 section 7 item 5). A failure here is
        logged, not raised: the row stays open and is tried again next time."""
        from eq_memory.delete import Deletion

        try:
            Deletion(self).recover()
            forget.Forgetting(self).recover()
            with self.store.transaction():  # a restored backup may hold a copy whose kept memory is deleted
                self.store.restore_untied(self.memory._clock())
        except Exception:  # noqa: BLE001
            log.warning("an interrupted deletion could not be finished yet; it will be tried again")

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
        # A slot whose vector was deleted but is still in the index file (a deletion not yet finished) scores
        # zero here and is dropped later, because its memory is deleted: a stop in the middle must not break search.
        blank = np.zeros(self.embedder.dim, dtype=np.float32)
        return np.stack([found.get(s, blank) for s in slot_ids])

    @property
    def _version_file(self) -> Path | None:
        return None if self._index_path is None else self._index_path.with_name(
            self._index_path.name + ".ver")

    def _saved_version(self) -> int | None:
        path = self._version_file
        try:
            return int(path.read_text()) if path is not None and path.exists() else None
        except (OSError, ValueError):
            return None

    def _save_index(self) -> None:
        """Save the index file, then stamp it with the database's version. A crash in between
        leaves an old stamp, so the next start rebuilds instead of trusting a stale file."""
        self.index.save()
        path = self._version_file
        if path is not None and getattr(self.index, "persistent", False):
            path.write_text(str(self.store.index_version()))
            os.chmod(path, 0o600)

    def _open_index(self) -> VectorIndex:
        stored = [slot for slot, _ in self.store.iter_embeddings()]
        index = make_index(self.backend, self.embedder.dim, self._source,
                           self._index_path, stored)
        persistent = getattr(index, "persistent", False)
        stale = persistent and self._saved_version() != self.store.index_version()
        if len(index) != len(stored) or stale:  # missing, stale or damaged: rebuild from vectors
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
        self.index = index
        self._save_index()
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
            if record.slot_id in self.store.get_embeddings([record.slot_id]):
                return record  # a retry or an identical memory: already embedded and indexed
            vector = self.embedder.embed_documents([record.content])[0]
            self.store.put_embedding(record.slot_id, vector, self.embedder.name,
                                     self.embedder.version)
            self.store.bump_index_version()
        self.index.add([record.slot_id], vector[None, :])
        self._save_index()
        return record

    def update_content(
        self, memory_id: str, new_content: str, actor: Actor, reason: str,
        *, idempotency_key: str | None = None,
    ) -> MemoryRecord:
        before = self.store.get(memory_id)
        with self.store.transaction():
            record = self.memory.update_content(memory_id, new_content, actor, reason,
                                                idempotency_key=idempotency_key)
            if before is not None and record.version == before.version:
                return record  # nothing changed, so the vector is already right
            vector = self.embedder.embed_documents([record.content])[0]
            self.store.put_embedding(record.slot_id, vector, self.embedder.name,
                                     self.embedder.version)
            self.store.bump_index_version()
        self.index.remove(record.slot_id)
        self.index.add([record.slot_id], vector[None, :])
        self._save_index()
        return record

    def delete(
        self, memory_id: str, actor: Actor, reason: DeleteReason | str,
        *, idempotency_key: str | None = None,
    ) -> MemoryRecord:
        """Delete a memory through the journal (see `eq_memory.delete`). Claims that rest only on it are kept."""
        from eq_memory.delete import Deletion

        return Deletion(self).delete(memory_id, actor, reason, idempotency_key=idempotency_key).record

    def purge_expired(self, now: int | None = None, grace_ms: int = 0) -> int:
        """Delete memories expired for at least `grace_ms`. Returns how many were removed."""
        ids = self.memory.expired_memory_ids(now, grace_ms)
        removed = 0
        for memory_id in ids:
            record = self.store.get(memory_id)
            if record is None or record.status is Status.DELETED:
                continue  # already went with one tied to it (design 29)
            self.delete(memory_id, Actor.SYSTEM, DeleteReason.EXPIRED)
            removed += 1
        return len(ids) if removed else 0

    def reembed_all(self, embedder: Embedder) -> int:
        """Move the namespace to a new embedding model. Returns vectors written."""
        slots = [(self.store.get(mid)) for mid in self.store.iter_ids()]
        live = [r for r in slots if r is not None and r.status is not Status.DELETED]
        vectors = embedder.embed_documents([r.content for r in live]) if live else []
        with self.store.transaction():
            self.store.clear_embeddings()
            self.store.bump_index_version()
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
        self,
        query: str,
        k: int = 10,
        user_initiated: bool = False,
        now_ms: int | None = None,
        profile: str | None = None,
        purpose=None,
    ) -> list[SearchHit]:
        """Find memories related to `query`, best first. Does not record a use.

        Stage 1 keeps the closest `ranking.gate` memories by meaning. Hidden
        memories are removed before ranking unless `user_initiated`. Stage 3
        orders the rest by relevance, adjusted by a bounded boost from
        importance and accessibility balanced by `profile` (chosen from the
        wording of the query if not given).

        `purpose` says what the memories are for, so limits can be applied (design 31): None (not stated: nothing
        limited is returned), "view" (shown to the person, no model reads them), "chat", or a set of uses.
        """
        purpose = limits.checked_purpose(purpose)
        if k <= 0 or len(self.index) == 0:
            return []
        cfg = self.ranking
        now = self._clock() if now_ms is None else now_ms
        vector = self.embedder.embed_query(query)
        waiting = {ident for kind, ident in forget.held(self.store) if kind == "memory"}  # held, never returned
        checker = limits.Checker(self.store, self.embedder.embed_documents)

        def allowed(record: MemoryRecord, cosine: float) -> bool:
            return checker.allows(record.memory_id, purpose, query, cosine)

        candidates = [c for c in self._gather(vector, max(cfg.gate, k) + len(waiting), user_initiated, now, allowed)
                      if c[0].memory_id not in waiting]
        if not candidates:
            return []
        name = profile or select_profile(query)
        weights = cfg.profiles[name]
        uses = self.store.uses_for([r.memory_id for r, _ in candidates])
        scaled = scale_relevance([cos for _, cos in candidates])
        hits: list[SearchHit] = []
        for (record, cosine), rel in zip(candidates, scaled, strict=True):
            times = [record.created_at, *uses.get(record.memory_id, [])]
            level = accessibility_level(times, now, record.protected, cfg)
            acc = accessibility_score(level, cfg)
            imp = importance_score(record.importance)
            hits.append(SearchHit(
                record=record, score=combine(rel, imp, acc, weights, cfg.boost_share),
                boost=boost(imp, acc, weights),
                relevance=cosine, relevance_scaled=rel, importance_scaled=imp,
                base_level=level, accessibility=acc, use_count=len(times),
                profile=name,
                time_state=time_state(record.start_time, record.expires_at, now),
            ))
        hits.sort(key=lambda h: (-h.score, h.record.memory_id))
        best = hits[:k]
        found = trust.statuses(self.store, [("memory", h.record.memory_id) for h in best])
        return [replace(h, trust=found["memory", h.record.memory_id].status,
                        active_support=found["memory", h.record.memory_id].active_support) for h in best]

    def _gather(
        self, vector: np.ndarray, want: int, user_initiated: bool, now: int,
        allowed: Callable[[MemoryRecord, float], bool] = lambda record, cosine: True,
    ) -> list[tuple[MemoryRecord, float]]:
        """The `want` closest visible memories with their cosine similarity."""
        fetch = max(3 * want, 30)
        while True:
            raw = self.index.search(vector, fetch)
            records = self.store.get_by_slots([slot for slot, _ in raw])
            found: list[tuple[MemoryRecord, float]] = []
            for slot, cosine in raw:
                record = records.get(slot)
                if record is not None and self._visible(record, user_initiated, now) and allowed(record, cosine):
                    found.append((record, cosine))
                    if len(found) == want:
                        return found
            if len(raw) < fetch or fetch >= len(self.index):
                return found
            fetch *= 4

    def cleanup_candidates(
        self, now_ms: int | None = None, threshold: float | None = None,
        limit: int = 100,
    ) -> list[tuple[MemoryRecord, float]]:
        """Faded, unprotected memories a person may want to review.

        Read-only: this never changes or deletes anything (D-031). Returns
        (record, accessibility 0..1), least accessible first.
        """
        cfg = self.ranking
        now = self._clock() if now_ms is None else now_ms
        limit_score = cfg.cleanup_below if threshold is None else threshold
        live = [r for r in self.store.iter_records()
                if r.status is not Status.DELETED and not r.protected]
        found: list[tuple[MemoryRecord, float]] = []
        for start in range(0, len(live), 500):
            chunk = live[start : start + 500]
            uses = self.store.uses_for([r.memory_id for r in chunk])
            for record in chunk:
                times = [record.created_at, *uses.get(record.memory_id, [])]
                acc = accessibility_score(accessibility_level(times, now, False, cfg), cfg)
                if acc < limit_score:
                    found.append((record, acc))
        found.sort(key=lambda item: (item[1], item[0].memory_id))
        return found[:limit]

    @staticmethod
    def _visible(record: MemoryRecord, user_initiated: bool, now: int) -> bool:
        if record.status is Status.DELETED:
            return False
        if user_initiated:
            return True
        if time_state(record.start_time, record.expires_at, now) is TimeState.PAST:
            return False  # expired: hidden at read time, purged later (D-063)
        return not (
            record.dont_raise or record.restricted or record.status is Status.ARCHIVED
        )

    def close(self) -> None:
        self.store.close()
