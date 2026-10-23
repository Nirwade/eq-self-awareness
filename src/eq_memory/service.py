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

from eq_memory.model import (
    SCHEMA_VERSION,
    Actor,
    AuditRow,
    ConfidenceBand,
    EmotionalLabel,
    EvidenceKind,
    EvidenceLink,
    EvidenceRole,
    ImportanceBy,
    Kind,
    Lifetime,
    MemoryRecord,
    NotFound,
    RuleViolation,
    SourceType,
    Status,
    Strength,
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
    ) -> MemoryRecord:
        if not content.strip():
            raise RuleViolation("Memory content is empty")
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
        )
        with self.store.transaction():
            stored = self.store.insert(record)
            self._audit(stored.memory_id, "created", actor, f"kind={kind.value}")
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
        self, memory_id: str, new_content: str, actor: Actor, reason: str
    ) -> MemoryRecord:
        record = self._live(memory_id)
        if not new_content.strip():
            raise RuleViolation("Memory content is empty")
        if actor is Actor.LLM and record.source_type is SourceType.USER:
            raise RuleViolation("The AI cannot rewrite the user's own memory")
        now = self._clock()
        with self.store.transaction():
            self.store.add_version(
                VersionRow(memory_id, record.version, record.content, now, actor, reason)
            )
            updated = replace(
                record, content=new_content, version=record.version + 1, updated_at=now
            )
            self.store.replace(updated)
            self._audit(memory_id, "updated", actor, reason)
        return updated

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
            self.store.replace(updated)
            self._audit(memory_id, "archived", actor, reason)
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

    # --- deleting -------------------------------------------------------------

    def delete(self, memory_id: str, actor: Actor, reason: str) -> MemoryRecord:
        """Remove content and old versions. Keep the row's ID and an audit entry."""
        record = self._live(memory_id)
        now = self._clock()
        with self.store.transaction():
            self.store.purge_versions(memory_id)
            tombstone = replace(
                record, content="", source_ref=None, status=Status.DELETED,
                deleted_at=now, updated_at=now, accessibility=None,
            )
            self.store.replace(tombstone)
            self._audit(memory_id, "deleted", actor, reason)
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
        return tombstone

    # --- internals ------------------------------------------------------------

    def _live(self, memory_id: str) -> MemoryRecord:
        record = self.store.get(memory_id)
        if record is None or record.status is Status.DELETED:
            raise NotFound(memory_id)
        return record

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
