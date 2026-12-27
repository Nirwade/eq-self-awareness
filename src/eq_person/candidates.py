"""Pending candidate claims (spec 09 section 9b, task T-S2-14).

When only observed or AI-inferred evidence points at a new value for a one-value slot (another employer), the value
waits here. It is not a claim: nothing that reads claims sees it, and it does not count against the current value.
The person is asked once; only their answer changes what is true of them. SQL is in repo.py.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from eq_memory import forget
from eq_memory.model import Actor, AuditRow, NotFound, RuleViolation, Status
from eq_person import repo
from eq_person.model import (
    Candidate,
    CandidateEvidence,
    CandidateStatus,
    Claim,
    Polarity,
    SourceType,
)

if TYPE_CHECKING:
    from eq_person.service import PersonModel


class Candidates:
    def __init__(self, model: PersonModel, clock: Callable[[], int]) -> None:
        self._model, self._clock = model, clock

    @property
    def _db(self):
        return self._model.store.connection

    # --- reading --------------------------------------------------------------------

    def get(self, candidate_id: str) -> Candidate:
        found = repo.get_candidate(self._db, candidate_id)
        if found is None:
            raise NotFound(candidate_id)
        return found

    def pending(self) -> list[Candidate]:
        return repo.list_candidates(self._db, CandidateStatus.PENDING)

    def all(self) -> list[Candidate]:
        return repo.list_candidates(self._db)

    def evidence(self, candidate_id: str) -> list[CandidateEvidence]:
        self.get(candidate_id)
        return repo.candidate_evidence(self._db, candidate_id)

    # --- asking and answering -------------------------------------------------------

    def next_question(self) -> Candidate | None:
        """The oldest guess nobody has been asked about, marked as asked: it is returned this once."""
        with self._model.store.transaction():
            self._model._close_timed_out(self._clock())
            held = {ident for kind, ident in forget.held(self._model.store) if kind == "candidate"}
            for candidate in self.pending():
                if candidate.asked_at is None and candidate.candidate_id not in held:
                    asked = replace(candidate, asked_at=self._clock())
                    repo.update_candidate(self._db, asked)
                    return asked
        return None

    def confirm(self, candidate_id: str, actor: Actor, *, turn_id: str | None = None,
                memory_id: str | None = None) -> Claim:
        """The person says the guess is right. Their answer (the turn or memory given) is the evidence that makes it
        the active claim; a previous value is superseded and keeps its history."""
        return self._accept(candidate_id, actor, None, turn_id, memory_id)

    def correct(self, candidate_id: str, value: str, actor: Actor, *, turn_id: str | None = None,
                memory_id: str | None = None) -> Claim:
        """The person gives the right value instead."""
        return self._accept(candidate_id, actor, value, turn_id, memory_id)

    def reject(self, candidate_id: str, actor: Actor) -> Candidate:
        """The guess is wrong. Kept, so the same evidence does not ask again."""
        self._model._human_only(actor, "reject")
        with self._model.store.transaction():
            now = self._clock()
            self._model._close_timed_out(now)
            rejected = replace(self._open(candidate_id), status=CandidateStatus.REJECTED, updated_at=now)
            repo.update_candidate(self._db, rejected)
            self._model.store.add_audit(AuditRow(None, "candidate_rejected", actor, candidate_id, now))
            return rejected

    def _accept(self, candidate_id: str, actor: Actor, value: str | None, turn_id: str | None,
                memory_id: str | None) -> Claim:
        self._model._human_only(actor, "confirm")
        with self._model.store.transaction():
            candidate = self._open(candidate_id)
            corrected = value is not None and value.strip() != candidate.value
            rows = repo.candidate_evidence(self._db, candidate_id)
            if any((turn_id and row.turn_id == turn_id) or (memory_id and row.memory_id == memory_id) for row in rows):
                raise RuleViolation("What the guess was made from is not the person's answer to it")
            # observe() replaces the old value, history kept, and closes this and the slot's other guesses.
            claim = self._model.observe(candidate.key, value if corrected else candidate.value,
                                        SourceType.USER_STATED, context=candidate.context, turn_id=turn_id,
                                        memory_id=memory_id, exclusive=True)
            if not corrected:
                for row in rows:
                    if row.memory_id is not None and self._gone(row.memory_id):
                        continue  # a deleted memory supports nothing
                    claim = self._model._record(claim, row.source_type, Polarity.SUPPORT, row.turn_id,
                                                row.memory_id, row.at)
            claim = self._model.confirm(claim.claim_id, actor)
            status = self.get(candidate_id).status
            self._model.store.add_audit(AuditRow(None, f"candidate_{status.value}", actor, candidate_id,
                                                 self._clock()))
            return claim

    # --- what the person model calls ------------------------------------------------

    def offer(self, key: str, value: str, context: str, source: SourceType, turn_id: str | None,
              memory_id: str | None, when: int) -> None:
        """Keep a guess for the person to answer. Never a claim."""
        if memory_id is not None and self._gone(memory_id):
            return  # nothing is learned from a deleted memory
        candidate = repo.find_pending(self._db, key, value, context)
        if candidate is None:
            if repo.rejected_from(self._db, key, value, context, turn_id, memory_id):
                return
            candidate = Candidate(f"cnd_{when:012x}{secrets.token_hex(6)}", key, value, context,
                                  CandidateStatus.PENDING, when, when)
            repo.insert_candidate(self._db, candidate)
        repo.add_candidate_evidence(self._db, candidate.candidate_id, source, when, turn_id, memory_id)

    def answered_by_statement(self, key: str, value: str, context: str, claim: Claim, when: int) -> None:
        """The person said the slot's value themselves: guesses made up to then need no question."""
        for candidate in self.pending():
            if (candidate.key, candidate.context) != (key, context) or candidate.created_at > when:
                continue
            status = CandidateStatus.CONFIRMED if candidate.value == value else CandidateStatus.CORRECTED
            repo.update_candidate(self._db, replace(candidate, status=status, claim_id=claim.claim_id,
                                                    updated_at=self._clock()))

    # --- inside ---------------------------------------------------------------------

    def _gone(self, memory_id: str) -> bool:
        record = self._model.store.get(memory_id)
        return record is None or record.status is Status.DELETED

    def _open(self, candidate_id: str) -> Candidate:
        candidate = self.get(candidate_id)
        if candidate.status is not CandidateStatus.PENDING:
            raise RuleViolation(f"This guess is already {candidate.status.value}")
        return candidate
