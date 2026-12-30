"""Memory rules. Uses only the store interface; knows nothing about SQLite.

Rules enforced here (decisions in brackets):
- every content change keeps the previous version (D-042, D-048 rule 5)
- recalling a memory records a use and never changes confidence (D-048 rule 1)
- the AI's own suggestions are never stored as the user's memories (D-048 rule 3)
- a belief stays linked to its evidence; when evidence goes, the belief is
  weakened or flagged (D-044)
- deletion removes content, keeps an audit entry, and never reuses an ID (D-031)
- identity and goal memories are protected by rule (D-048 rule 2)

The confidence-band thresholds below are provisional starting values, to be
tuned by testing (D-052), not research findings.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import replace

from eq_memory import limits, lineage, sqlite_store, ties
from eq_memory.lifecycle import (
    GONE,
    check_window,
    content_key,
    fingerprint,
    normalise_text,
    time_state,
)
from eq_memory.model import (
    SCHEMA_VERSION,
    Actor,
    AuditRow,
    ConfidenceBand,
    DeleteReason,
    EmotionalLabel,
    EvidenceKind,
    EvidenceLink,
    EvidenceRole,
    IdempotencyRow,
    ImportanceBy,
    Kind,
    Lifetime,
    MemoryRecord,
    NotFound,
    RuleViolation,
    SourceType,
    Status,
    Strength,
    TimeState,
    UseKind,
    UseRow,
    VersionRow,
)
from eq_memory.ranking import suggest_importance
from eq_memory.store import MemoryStore

KIND_WEIGHT = {
    EvidenceKind.OBSERVED: 3,
    EvidenceKind.REPORTED: 2,
    EvidenceKind.USER_BELIEF: 2,
    EvidenceKind.INFERRED: 1,
    EvidenceKind.UNKNOWN: 0,
}
STRENGTH_WEIGHT = {
    Strength.STRONG: 3,
    Strength.POSSIBLE: 2,
    Strength.UNCERTAIN: 1,
    Strength.UNKNOWN: 0,
}
BAND_STRONG_AT = 12
BAND_POSSIBLE_AT = 4
BAND_UNCERTAIN_AT = 1

PROTECTED_KINDS = {Kind.IDENTITY, Kind.GOAL}


def _now_ms() -> int:
    return time.time_ns() // 1_000_000


def new_memory_id(now_ms: int) -> str:
    """Sortable by creation time; random tail makes a repeat practically impossible."""
    return f"mem_{now_ms:012x}{secrets.token_hex(6)}"


def band_for(links: list[EvidenceLink]) -> tuple[ConfidenceBand, int, int]:
    """Confidence band and the counts of active supporting and contradicting links."""
    supports = contradicts = net = 0
    for link in links:
        if not link.active:
            continue
        weight = KIND_WEIGHT[link.evidence_kind] * STRENGTH_WEIGHT[link.strength]
        if link.role is EvidenceRole.SUPPORTS:
            supports += 1
            net += weight
        else:
            contradicts += 1
            net -= weight
    if net >= BAND_STRONG_AT:
        band = ConfidenceBand.STRONGLY_SUPPORTED
    elif net >= BAND_POSSIBLE_AT:
        band = ConfidenceBand.POSSIBLE
    elif net >= BAND_UNCERTAIN_AT:
        band = ConfidenceBand.UNCERTAIN
    else:
        band = ConfidenceBand.UNKNOWN
    return band, supports, contradicts


class MemoryService:
    def __init__(self, store: MemoryStore, clock: Callable[[], int] = _now_ms) -> None:
        self.store = store
        self._clock = clock

    # --- creating and reading -------------------------------------------------

    def add_memory(
        self,
        content: str,
        kind: Kind,
        source_type: SourceType,
        actor: Actor,
        *,
        importance: int | None = None,
        importance_by: ImportanceBy | None = None,
        source_ref: str | None = None,
        protected: bool = False,
        restricted: bool = False,
        dont_raise: bool = False,
        lifetime: Lifetime = Lifetime.MONTHS_YEARS,
        expires_at: int | None = None,
        start_time: int | None = None,
        idempotency_key: str | None = None,
    ) -> MemoryRecord:
        """Create a memory. Retrying with the same key, or adding identical content, returns
        the existing memory instead of a duplicate (D-064)."""
        if not content.strip():
            raise RuleViolation("Memory content is empty")
        check_window(start_time, expires_at)
        key = content_key(content, kind.value, start_time, expires_at)
        print_ = fingerprint("add", key)
        replay = self._replay(idempotency_key, "add", print_)
        if replay is not None:
            return replay
        if actor is Actor.LLM and source_type is SourceType.USER:
            raise RuleViolation("The AI cannot store its own output as the user's memory")
        if importance is None:  # nobody gave one: suggest by rule (D-062)
            importance = suggest_importance(kind.value)
            importance_by = importance_by or ImportanceBy.RULE
        self._check_importance(importance)
        if importance_by is None:
            importance_by = {
                Actor.LLM: ImportanceBy.AI,
                Actor.HUMAN: ImportanceBy.USER,
            }.get(actor, ImportanceBy.RULE)
        now = self._clock()
        by_rule = kind in PROTECTED_KINDS
        twin = self.store.find_by_content_key(key)
        if twin is not None:
            kept = self._kept_for(twin)  # a merged copy's words are the kept memory's fact
            with self.store.transaction():
                self._remember(idempotency_key, "add", twin.memory_id, print_)
                self._audit(twin.memory_id, "duplicate_ignored", actor, "identical content")
                if source_ref != twin.source_ref:  # said again elsewhere: it supports the memory on its own
                    self._link_source(twin.memory_id, source_ref, source_type, now, mark=False)
            return kept
        record = MemoryRecord(
            memory_id=new_memory_id(now),
            namespace=str(self.store.namespace),
            kind=kind,
            content=content,
            source_type=source_type,
            source_ref=source_ref,
            created_at=now,
            importance=importance,
            importance_by=importance_by,
            protected=protected or by_rule,
            dont_raise=dont_raise,
            restricted=restricted,
            emotional_label=None,
            lifetime=lifetime,
            expires_at=expires_at,
            status=Status.ACTIVE,
            confidence_band=ConfidenceBand.UNKNOWN,
            support_count=0,
            contradict_count=0,
            accessibility=None,
            version=1,
            schema_version=SCHEMA_VERSION,
            updated_at=now,
            deleted_at=None,
            start_time=start_time,
            content_key=key,
        )
        with self.store.transaction():
            stored = self.store.insert(record)
            self._remember(idempotency_key, "add", stored.memory_id, print_)
            self._audit(stored.memory_id, "created", actor, f"kind={kind.value}")
            self._link_source(stored.memory_id, source_ref, source_type, now)
            if actor is Actor.HUMAN and source_type is SourceType.USER and source_ref is None:
                self.store.add_memory_statement(stored.memory_id, "added", now)  # they typed it themselves
        return stored

    def get(self, memory_id: str) -> MemoryRecord:
        """Read a record without recording a use."""
        record = self.store.get(memory_id)
        if record is None:
            raise NotFound(memory_id)
        return record

    def recall(self, memory_id: str) -> MemoryRecord:
        """Use a memory: records the use. Confidence is not touched (D-048 rule 1)."""
        record = self._live(memory_id)
        self.store.add_use(UseRow(memory_id, self._clock(), UseKind.RETRIEVED))
        return record

    # --- changing -------------------------------------------------------------

    def update_content(
        self, memory_id: str, new_content: str, actor: Actor, reason: str,
        *, idempotency_key: str | None = None,
    ) -> MemoryRecord:
        """Change the text. The same key, or text that is already the content, changes nothing."""
        if not new_content.strip():
            raise RuleViolation("Memory content is empty")
        print_ = fingerprint("update", memory_id, normalise_text(new_content))
        replay = self._replay(idempotency_key, "update", print_)
        if replay is not None:
            return replay
        record = self._live(memory_id)
        if actor is Actor.LLM and record.source_type is SourceType.USER:
            raise RuleViolation("The AI cannot rewrite the user's own memory")
        key = content_key(new_content, record.kind.value, record.start_time, record.expires_at)
        if key == record.content_key:  # already says this
            with self.store.transaction():
                self._remember(idempotency_key, "update", memory_id, print_)
            return record
        twin = self.store.find_by_content_key(key)
        if twin is not None and twin.memory_id != memory_id:
            raise RuleViolation("Another memory already says exactly this")
        now = self._clock()
        with self.store.transaction():
            self.store.add_version(
                VersionRow(memory_id, record.version, record.content, now, actor, reason)
            )
            updated = replace(
                record, content=new_content, version=record.version + 1, updated_at=now,
                content_key=key,
            )
            self.store.replace(updated)
            self._remember(idempotency_key, "update", memory_id, print_)
            self._audit(memory_id, "updated", actor, "content_changed")  # never the caller's words
            if actor is Actor.HUMAN:  # the new words are theirs, whatever happens to the old message
                self.store.add_memory_statement(memory_id, "edited", now)
        return updated

    def set_time_window(
        self, memory_id: str, actor: Actor, *, start_time: int | None, expires_at: int | None
    ) -> MemoryRecord:
        """Set when a memory starts and when it expires (either may be None)."""
        record = self._live(memory_id)
        check_window(start_time, expires_at)
        key = content_key(record.content, record.kind.value, start_time, expires_at)
        twin = self.store.find_by_content_key(key)
        if twin is not None and twin.memory_id != memory_id:
            raise RuleViolation("Another memory already says exactly this for that time")
        updated = replace(record, start_time=start_time, expires_at=expires_at,
                          content_key=key, updated_at=self._clock())
        with self.store.transaction():
            self.store.replace(updated)
            self._audit(memory_id, "time_set", actor, "time window changed")
        return updated

    def state_of(self, record: MemoryRecord, now: int | None = None) -> TimeState:
        """Past, present or future at `now` (default: the service clock)."""
        return time_state(record.start_time, record.expires_at,
                          self._clock() if now is None else now)

    def expired_memory_ids(self, now: int | None = None, grace_ms: int = 0) -> list[str]:
        """Live memories whose expiry passed at least `grace_ms` ago. Read-only."""
        moment = self._clock() if now is None else now
        return [r.memory_id for r in self.store.iter_records()
                if r.status is not Status.DELETED and r.expires_at is not None
                and moment >= r.expires_at + grace_ms]

    def confirm_ai_inference(self, memory_id: str, actor: Actor) -> MemoryRecord:
        """Only a person can turn an AI inference into a user-confirmed memory (D-043)."""
        record = self._live(memory_id)
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the user can confirm an AI inference")
        if record.source_type is not SourceType.AI_INFERENCE:
            raise RuleViolation("Memory is not an AI inference")
        now = self._clock()
        with self.store.transaction():
            self.store.add_version(
                VersionRow(memory_id, record.version, record.content, now, actor,
                           "confirmed by user")
            )
            updated = replace(
                record, source_type=SourceType.USER, version=record.version + 1,
                updated_at=now,
            )
            self.store.replace(updated)
            self._audit(memory_id, "user_confirmed", actor, "AI inference confirmed")
            self.store.add_memory_statement(memory_id, "confirmed", now)
        return updated

    def set_importance(
        self, memory_id: str, value: int, by: ImportanceBy, actor: Actor
    ) -> MemoryRecord:
        record = self._live(memory_id)
        self._check_importance(value)
        updated = replace(record, importance=value, importance_by=by,
                          updated_at=self._clock())
        with self.store.transaction():
            self.store.replace(updated)
            self._audit(memory_id, "importance_set", actor, f"{value} by {by.value}")
        return updated

    def set_flags(
        self,
        memory_id: str,
        actor: Actor,
        *,
        dont_raise: bool | None = None,
        restricted: bool | None = None,
    ) -> MemoryRecord:
        record = self._live(memory_id)
        updated = replace(
            record,
            dont_raise=record.dont_raise if dont_raise is None else dont_raise,
            restricted=record.restricted if restricted is None else restricted,
            updated_at=self._clock(),
        )
        with self.store.transaction():
            self.store.replace(updated)
            self._audit(
                memory_id, "flags_set", actor,
                f"dont_raise={updated.dont_raise} restricted={updated.restricted}",
            )
        return updated

    def set_emotional_label(
        self, memory_id: str, label: EmotionalLabel | None, actor: Actor
    ) -> MemoryRecord:
        """The label can change over time; earlier labels stay in history (D-049)."""
        record = self._live(memory_id)
        now = self._clock()
        updated = replace(record, emotional_label=label, updated_at=now)
        with self.store.transaction():
            self.store.replace(updated)
            self.store.add_label(memory_id, label.value if label else None, now,
                                 actor.value)
            self._audit(memory_id, "label_set", actor, label.value if label else "none")
        return updated

    def archive(self, memory_id: str, actor: Actor, reason: str) -> MemoryRecord:
        """Moved-past memories are archived and marked don't-raise, not deleted (D-050)."""
        record = self._live(memory_id)
        updated = replace(record, status=Status.ARCHIVED, dont_raise=True,
                          updated_at=self._clock())
        with self.store.transaction():
            if record.dont_raise and record.status is not Status.ARCHIVED:  # the person's mark, not the archive's
                sqlite_store.add_limit_item(self.store.connection, memory_id, {"raise"}, updated.updated_at)
            self.store.replace(updated)
            self._audit(memory_id, "archived", actor, "archived_by_request")  # never the caller's words
        return updated

    # --- evidence -------------------------------------------------------------

    def link_evidence(
        self,
        belief_id: str,
        evidence_id: str,
        role: EvidenceRole,
        kind: EvidenceKind,
        strength: Strength,
        actor: Actor,
    ) -> MemoryRecord:
        if belief_id == evidence_id:
            raise RuleViolation("A memory cannot be its own evidence")
        self._live(belief_id)
        self._live(evidence_id)
        link = EvidenceLink(belief_id, evidence_id, role, kind, strength, True,
                            self._clock())
        with self.store.transaction():
            self.store.put_evidence(link)
            if role is EvidenceRole.SUPPORTS:  # a confirmation is a use (D-062)
                self.store.add_use(
                    UseRow(belief_id, link.added_at, UseKind.CONFIRMED_BY_EVIDENCE)
                )
            self._audit(belief_id, "evidence_linked", actor,
                        f"{role.value} {kind.value}/{strength.value}")
            return self._recompute(belief_id, actor)

    def switch_evidence(self, belief_id: str, evidence_id: str, active: bool, actor: Actor) -> MemoryRecord:
        """Switch a support link off or on. Off, it adds nothing to the belief's counts; nothing is removed, and
        where the belief comes from (`trust.status`) is unchanged."""
        if actor is Actor.LLM:
            raise RuleViolation("The AI cannot switch support links")
        self._live(belief_id)
        link = next((x for x in self.store.evidence_for(belief_id) if x.evidence_id == evidence_id), None)
        if link is None:
            raise NotFound(evidence_id)
        if active:
            self._live(evidence_id)  # a deleted memory supports nothing again
        with self.store.transaction():
            self.store.put_evidence(replace(link, active=active))
            self._audit(belief_id, "evidence_switched", actor, "on" if active else "off")
            return self._recompute(belief_id, actor)

    # --- deleting -------------------------------------------------------------

    def delete(
        self, memory_id: str, actor: Actor, reason: DeleteReason | str,
        *, idempotency_key: str | None = None, tied: bool = True,
    ) -> MemoryRecord:
        """Remove content and old versions. Keep the row's ID and an audit entry.

        `reason` must be one of the fixed `DeleteReason` values, so no content can reach the audit. Its merged copies
        and summaries go too (design 29); `tied=False` is for a caller that has already worked out the whole set.
        """
        try:
            why = DeleteReason(reason)
        except ValueError:
            raise RuleViolation(
                "Delete reason must be one of: " + ", ".join(r.value for r in DeleteReason)
            ) from None
        print_ = fingerprint("delete", memory_id)
        replay = self._replay(idempotency_key, "delete", print_)
        if replay is not None:
            return replay
        record = self._live(memory_id)
        now = self._clock()
        others = self.tied_to(memory_id) if tied else []
        with self.store.transaction():
            limits.erased(self.store, [memory_id, *others], now=now)  # before the words go
            for other in others:
                self.delete(other, actor, why, tied=False)
            self.store.purge_versions(memory_id)
            tombstone = replace(
                record, content="", source_ref=None, status=Status.DELETED,
                deleted_at=now, updated_at=now, accessibility=None, content_key=None,
            )
            self.store.replace(tombstone)
            self.store.scrub_idempotency(memory_id, GONE)
            self._remember(idempotency_key, "delete", memory_id, GONE)
            self._audit(memory_id, "deleted", actor, why.value)
            # Beliefs that used this memory as evidence lose that evidence (D-044).
            for link in self.store.beliefs_using(memory_id):
                if link.active:
                    self.store.put_evidence(replace(link, active=False))
                    self._audit(link.belief_id, "evidence_removed", actor,
                                f"evidence {memory_id} deleted")
                    self._recompute(link.belief_id, actor)
            # This memory's own links no longer count.
            for link in self.store.evidence_for(memory_id):
                if link.active:
                    self.store.put_evidence(replace(link, active=False))
            self.store.recount_support(now)  # claims stop counting what this memory supported
            if tied:
                self.store.restore_untied(now)
        return tombstone

    def tied_to(self, memory_id: str) -> list[str]:
        """The other memories, not yet deleted, that go when this one is deleted."""
        found = ties.goes_with(self.store.memory_ties(), [memory_id]) - {memory_id}
        return sorted(i for i in found
                      if (record := self.store.get(i)) is not None and record.status is not Status.DELETED)

    # --- internals ------------------------------------------------------------

    def _kept_for(self, record: MemoryRecord) -> MemoryRecord:
        """The kept memory a merged copy now stands for; any other record as it is."""
        over = {other: kept for kind, kept, other in self.store.memory_ties() if kind == "merged"}
        seen = {record.memory_id}
        while (kept := over.get(record.memory_id)) is not None and kept not in seen:
            seen.add(kept)
            found = self.store.get(kept)
            if found is None or found.status is Status.DELETED:
                break
            record = found
        return record

    def _link_source(self, memory_id: str, source_ref: str | None, source_type: SourceType, at: int,
                     *, mark: bool = True) -> None:
        """Keep which message a memory came from. `source_ref` is emptied on deletion; the link is not."""
        source = lineage.sources(self.store, turn_id=source_ref)
        if source and lineage.linked(self.store, ("memory", memory_id), source[0]):
            return  # already supports it: the same message again adds nothing
        if source:
            method = {SourceType.USER: "said", SourceType.AI_INFERENCE: "inferred"}.get(source_type, "observed")
            lineage.record(self.store, ("memory", memory_id), [source], method=method, maker="memory-service",
                           maker_version="1", at=at)
        elif mark:
            lineage.mark_unknown(self.store, ("memory", memory_id), at)

    def _live(self, memory_id: str) -> MemoryRecord:
        record = self.store.get(memory_id)
        if record is None or record.status is Status.DELETED:
            raise NotFound(memory_id)
        return record

    def _replay(self, key: str | None, action: str, print_: str) -> MemoryRecord | None:
        """The result of an earlier operation with this key, or None if the key is new."""
        if key is None:
            return None
        row = self.store.get_idempotency(key)
        if row is None:
            return None
        if row.action != action or row.fingerprint not in (print_, GONE):
            raise RuleViolation("This idempotency key was already used for a different request")
        record = self.store.get(row.memory_id)
        if record is None:
            raise NotFound(row.memory_id)
        return record

    def _remember(self, key: str | None, action: str, memory_id: str, print_: str) -> None:
        if key is not None and self.store.get_idempotency(key) is None:
            self.store.put_idempotency(
                IdempotencyRow(key, action, memory_id, print_, self._clock())
            )

    @staticmethod
    def _check_importance(value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 10:
            raise RuleViolation("Importance must be a whole number from 1 to 10")

    def _audit(self, memory_id: str | None, action: str, actor: Actor, reason: str) -> None:
        self.store.add_audit(AuditRow(memory_id, action, actor, reason, self._clock()))

    def _recompute(self, belief_id: str, actor: Actor) -> MemoryRecord:
        """Update a belief's band and counts, and flag it if its evidence is gone."""
        record = self.store.get(belief_id)
        if record is None or record.status is Status.DELETED:
            raise NotFound(belief_id)
        links = self.store.evidence_for(belief_id)
        band, supports, contradicts = band_for(links)
        status = record.status
        if links and supports == 0 and status is Status.ACTIVE:
            status = Status.FLAGGED
            self._audit(belief_id, "flagged", actor, "no supporting evidence remains")
        elif supports > 0 and status is Status.FLAGGED:
            status = Status.ACTIVE
            self._audit(belief_id, "unflagged", actor, "supporting evidence present")
        updated = replace(
            record, confidence_band=band, support_count=supports,
            contradict_count=contradicts, status=status, updated_at=self._clock(),
        )
        self.store.replace(updated)
        return updated
