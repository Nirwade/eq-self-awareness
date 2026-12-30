"""Tidying memory (design 29, M09, task T-S2-08): merge repeats, sum up old events, archive what expired, list what
faded. EQ only suggests; the person confirms each merge and each summary. Nothing here erases, except undoing a summary.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

import numpy as np

from eq_memory import forget, limits, lineage, pair_signals, sqlite_store
from eq_memory.model import (
    Actor,
    AuditRow,
    DeleteReason,
    Kind,
    MemoryRecord,
    NotFound,
    RuleViolation,
    SourceType,
    Status,
    VersionRow,
)
from eq_memory.retrieval import MemorySearch

COSINE_AT_LEAST = 0.88  # EXP-05, D-118: suggestions only, the person decides
ENTAILS_AT_LEAST = 0.7  # in both directions
UNDO_MS = 30 * 86_400_000
RUN_EVERY_MS = 86_400_000
LAST_RUN = "consolidation_last_run"
SUMMABLE = {Kind.EPISODIC, Kind.SEMANTIC}


@dataclass(frozen=True)
class Suggestion:
    kept_id: str
    copy_id: str
    cosine: float


@dataclass(frozen=True)
class Merge:
    merge_id: int
    kind: str  # "merged" or "summary"
    kept_id: str
    other_ids: tuple[str, ...]
    at: int


class Consolidator:
    def __init__(self, search: MemorySearch, nli=None, clock: Callable[[], int] | None = None) -> None:
        self.search = search
        self.store = search.store
        self.nli = nli
        self._clock = clock or search.memory._clock

    # --- suggesting ---------------------------------------------------------------------------------------------------

    def suggestions(self) -> list[Suggestion]:
        """Pairs the person may want to merge, the closest first. Changes nothing."""
        held = forget.held(self.store)
        checker = limits.Checker(self.store, self.search.embedder.embed_documents)  # no model reads a limited one
        records = sorted((r for r in self.store.iter_records()
                          if self._open_to_change(r, held) and not checker.reasons(("memory", r.memory_id))),
                         key=lambda r: (r.created_at, r.memory_id))
        vectors = self.store.get_embeddings([r.slot_id for r in records])
        records = [r for r in records if r.slot_id in vectors]
        if len(records) < 2:
            return []
        matrix = np.stack([vectors[r.slot_id] for r in records]).astype(np.float64)
        matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
        close = matrix @ matrix.T
        refused = sqlite_store.refused_pairs(self.store.connection)
        pairs = [(records[i], records[j], float(close[i, j]))
                 for i, j in zip(*np.nonzero(np.triu(close >= COSINE_AT_LEAST, 1)), strict=True)
                 if self._alike(records[i], records[j])
                 and frozenset((records[i].memory_id, records[j].memory_id)) not in refused]
        if not pairs or (nli := self._model()) is None:
            return []
        first, second = [a.content for a, _, _ in pairs], [b.content for _, b, _ in pairs]
        forward, back = nli.probabilities(first, second), nli.probabilities(second, first)
        found = [Suggestion(a.memory_id, b.memory_id, cosine)
                 for (a, b, cosine), ab, ba in zip(pairs, forward, back, strict=True)
                 if min(ab[1], ba[1]) >= ENTAILS_AT_LEAST]
        return sorted(found, key=lambda s: -s.cosine)

    def _model(self):
        if self.nli is None:
            try:
                self.nli = pair_signals.Nli()
            except Exception:  # noqa: BLE001  no model file or library: no suggestions, the rest works
                return None
        return self.nli

    @staticmethod
    def _open_to_change(record: MemoryRecord, held: set) -> bool:
        return (record.status is Status.ACTIVE and not (record.protected or record.restricted or record.dont_raise)
                and ("memory", record.memory_id) not in held)

    @staticmethod
    def _alike(a: MemoryRecord, b: MemoryRecord) -> bool:
        def same(r: MemoryRecord) -> tuple:
            return r.kind, r.source_type, r.start_time, r.expires_at, r.emotional_label  # a label is never lost

        return same(a) == same(b)

    # --- merging ------------------------------------------------------------------------------------------------------

    def merge(self, kept_id: str, copy_id: str, actor: Actor) -> int:
        self._human(actor)
        with self.store.transaction():
            kept, copy = self._pair(kept_id, copy_id)
            now = self._clock()
            self.store.add_version(VersionRow(kept_id, kept.version, kept.content, now, actor, "merged"))
            self.store.replace(replace(kept, version=kept.version + 1, updated_at=now))
            self._set_aside(copy, now)
            [group] = lineage.record(self.store, ("memory", kept_id), [[("memory", copy_id)]], method="merged",
                                     maker="consolidate", maker_version="1", at=now)
            merge_id = sqlite_store.add_merge(self.store.connection, None, "merged", kept_id, copy_id, group,
                                              copy.status.value, copy.dont_raise, now)
            self._audit(kept_id, "merged", actor, f"merge {merge_id}")
        return merge_id

    def refuse(self, kept_id: str, copy_id: str, actor: Actor) -> None:
        """The person said these are not the same: do not offer the pair again."""
        self._human(actor)
        with self.store.transaction():
            for memory_id in (kept_id, copy_id):
                self._there(memory_id)
            sqlite_store.add_merge(self.store.connection, None, "refused", kept_id, copy_id, None, None, None,
                                   self._clock())

    def _pair(self, kept_id: str, copy_id: str) -> tuple[MemoryRecord, MemoryRecord]:
        held = forget.held(self.store)
        kept, copy = self._there(kept_id), self._there(copy_id)
        if (kept_id == copy_id or not self._open_to_change(kept, held) or not self._open_to_change(copy, held)
                or not self._alike(kept, copy) or kept.created_at > copy.created_at):
            raise RuleViolation("These two memories cannot be merged")
        return kept, copy

    # --- summing up ---------------------------------------------------------------------------------------------------

    def summarise(self, ids: Sequence[str], text: str, actor: Actor) -> MemoryRecord:
        """Save the summary the person approved. It rests on all the originals, which are archived."""
        self._human(actor)
        text = text.strip()
        ids = list(dict.fromkeys(ids))
        with self.store.transaction():
            held = forget.held(self.store)
            originals = [self._there(i) for i in ids]
            if not text or len(originals) < 2 or len({r.emotional_label for r in originals}) > 1 or not all(
                    r.kind in SUMMABLE and self._open_to_change(r, held) for r in originals):
                raise RuleViolation("Pick two or more of your own unprotected memories and write a summary")
            now = self._clock()
            before = self.store.count()
            summary = self.search.add_memory(text, Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.SYSTEM)
            if self.store.count() == before:
                raise RuleViolation("A memory already says exactly this")
            if (label := originals[0].emotional_label) is not None:
                self.search.memory.set_emotional_label(summary.memory_id, label, actor)
            [group] = lineage.record(self.store, ("memory", summary.memory_id), [[("memory", i) for i in ids]],
                                     method="inferred", maker="consolidate", maker_version="1", at=now)
            merge_id = None
            for original in originals:
                self._set_aside(original, now)
                merge_id = sqlite_store.add_merge(
                    self.store.connection, merge_id, "summary", summary.memory_id, original.memory_id, group,
                    original.status.value, original.dont_raise, now)
            self._audit(summary.memory_id, "summarised", actor, f"merge {merge_id}")
        return self.store.get(summary.memory_id)

    # --- undoing ------------------------------------------------------------------------------------------------------

    def recent(self) -> list[Merge]:
        """What can still be undone, newest first."""
        found: dict[int, list] = {}
        for row in sqlite_store.merge_rows(self.store.connection, self._clock() - UNDO_MS):
            found.setdefault(row["merge_id"], []).append(row)
        return [Merge(i, rows[0]["kind"], rows[0]["kept_id"], tuple(r["other_id"] for r in rows), rows[0]["at"])
                for i, rows in found.items()]

    def undo(self, merge_id: int, actor: Actor) -> None:
        self._human(actor)
        with self.store.transaction():
            rows = sqlite_store.merge_rows(self.store.connection, self._clock() - UNDO_MS, merge_id)
            if not rows:
                raise NotFound(f"merge {merge_id}")
            held = forget.held(self.store)
            touched = {rows[0]["kept_id"], *(r["other_id"] for r in rows)}
            if any(("memory", i) in held for i in touched):
                raise RuleViolation("Something here is waiting to be forgotten; decide that first")
            now = self._clock()
            kind, kept_id = rows[0]["kind"], rows[0]["kept_id"]
            if kind == "summary" and self.store.get(kept_id).status is not Status.ACTIVE:
                raise RuleViolation("That summary was used again since; undo that first")
            if kind == "summary" and any(
                    tie == "merged" and kept_id in (a, b) for tie, a, b in self.store.memory_ties()):
                raise RuleViolation("That summary was merged since; undo that merge first")
            sqlite_store.set_merge_undone(self.store.connection, merge_id, now)
            for row in rows:
                self.store.put_back(row["other_id"], row["was_status"], bool(row["was_dont_raise"]), now)
            self._audit(kept_id, "merge_undone", actor, f"merge {merge_id}")
        if kind == "summary":  # the summary was only ever these originals: it goes, and nothing with it
            self.search.delete(kept_id, actor, DeleteReason.USER_REQUESTED)

    # --- expiry and fading --------------------------------------------------------------------------------------------

    def run_due(self, now: int | None = None) -> list[str]:
        """At most once a day: archive what expired. Archived, never erased."""
        now = self._clock() if now is None else now
        with self.store.transaction():
            last = self.store.get_setting(LAST_RUN)
            if last is not None and now - int(last) < RUN_EVERY_MS:
                return []
            expired = [r.memory_id for r in self.store.iter_records()
                       if r.status is Status.ACTIVE and not r.protected
                       and r.expires_at is not None and r.expires_at <= now]
            for memory_id in expired:
                self.search.memory.archive(memory_id, Actor.SYSTEM, "expired")
            self.store.put_setting(LAST_RUN, str(now))
        return expired

    def fading(self) -> list[str]:
        """Faded, unprotected memories the person may want to forget. Changes nothing."""
        return [r.memory_id for r, _ in self.search.cleanup_candidates(self._clock()) if r.status is Status.ACTIVE]

    # --- helpers ------------------------------------------------------------------------------------------------------

    def _set_aside(self, record: MemoryRecord, now: int) -> None:
        self.store.replace(replace(record, status=Status.ARCHIVED, dont_raise=True, updated_at=now))

    def _there(self, memory_id: str) -> MemoryRecord:
        record = self.store.get(memory_id)
        if record is None or record.status is Status.DELETED:
            raise NotFound(memory_id)
        return record

    def _audit(self, memory_id: str, action: str, actor: Actor, reason: str) -> None:
        self.store.add_audit(AuditRow(memory_id, action, actor, reason, self._clock()))

    @staticmethod
    def _human(actor: Actor) -> None:
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can merge, sum up or undo")
