"""Person model v1 (M11): evidence-backed claims in three layers (spec 09 section 9).

A claim says "this is true of the person" and carries a confidence built only from evidence. Evidence counts once
per source type per day. A claim moves up (current, evolving, stable) only on repeated evidence and only with the
person's own yes: repeats decide when to ask, never the answer (D-104). Nothing is ever deleted: closed claims, evidence and history stay.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import replace

from eq_memory import forget, lineage, trust
from eq_memory.model import Actor, AuditRow, NotFound, RuleViolation
from eq_memory.service import _now_ms
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_person import repo
from eq_person.candidates import Candidates
from eq_person.model import (
    DAY_MS,
    DECLINE_QUIET_DAYS,
    DEMOTE_BELOW,
    EXCLUSIVE_KEYS,
    TRANSIENT_LIFETIME_MS,
    Claim,
    ClaimStatus,
    Event,
    EvidenceRow,
    HistoryRow,
    Layer,
    Polarity,
    SourceType,
    confidence,
    day_of,
    evidence_weight,
    may_ask_about_pattern,
    next_layer,
)

FUTURE_SKEW_MS = 5 * 60_000  # evidence may be dated a little ahead of the clock, never further
_TEXT_MAX = 500  # key, value and context are short labels, not conversation text


def _check_text(value: object, what: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > _TEXT_MAX or (not allow_empty and not value.strip()):
        raise RuleViolation(f"A claim {what} is a short piece of text")
    return value.strip()


class PersonModel:
    def __init__(self, store: SqliteMemoryStore, clock: Callable[[], int] = _now_ms) -> None:
        self.store = store
        self._clock = clock  # the only source of time: tests move it, nothing reads the system clock here
        self.candidates = Candidates(self, clock)

    @property
    def _db(self):
        return self.store.connection

    # --- adding evidence ------------------------------------------------------------

    def observe(self, key: str, value: str, source: SourceType, *, turn_id: str | None = None,
                memory_id: str | None = None, context: str = "", at: int | None = None,
                transient: bool = False, exclusive: bool | None = None) -> Claim | None:
        """Evidence that supports the claim (key, value, context). Creates the claim if there is none.

        `transient` marks a passing state ("I'm tired today"): it expires 48 hours after its last support and is
        never promoted. Every other claim is a lasting fact and stays until it is changed, contradicted or removed.
        `exclusive` (by default true for keys like employer) means the key holds one value at a time: when the
        person states a different value, the old claim is closed as superseded, keeps its history and points at the
        new one. Weaker evidence (observed or inferred) for a value the slot does not hold creates no claim and does
        not count against the holder: it waits as a pending candidate (`candidates`), and what is returned is the
        unchanged holder, or None for an empty slot.
        """
        key, value, context = (_check_text(key, "key"), _check_text(value, "value"),
                               _check_text(context, "context", allow_empty=True))
        when = self._when(at)
        self._check_source(turn_id, memory_id)
        slot = key in EXCLUSIVE_KEYS if exclusive is None else exclusive
        if slot and transient:
            raise RuleViolation("A passing state cannot hold a one-value slot such as an employer")
        with self.store.transaction():
            self._close_timed_out(self._clock())  # by the clock, never by a time the caller names
            claim = repo.find_active(self._db, key, value, context)
            if claim is not None and (claim.transient != transient or claim.exclusive != slot):
                raise RuleViolation("This claim already exists as a different kind (passing or lasting, one-value or not)")
            if claim is None:
                holder = repo.find_active_slot(self._db, key, context) if slot else None
                if holder is None and not slot and repo.find_active_slot(self._db, key, context) is not None:
                    raise RuleViolation("This key holds one value at a time; pass exclusive=True")
                if slot and source is not SourceType.USER_STATED:
                    self.candidates.offer(key, value, context, source, turn_id, memory_id, when)
                    return holder
                if holder is not None and when < (repo.last_user_statement_at(self._db, holder.claim_id) or 0):
                    raise RuleViolation("This statement is older than the current value, so it cannot replace it")
                claim = self._create(key, value, context, when, transient, slot, replacing=holder)
            claim = self._record(claim, source, Polarity.SUPPORT, turn_id, memory_id, when)
            if slot and source is SourceType.USER_STATED:
                self.candidates.answered_by_statement(key, value, context, claim, when)
            return claim

    def contradict(self, key: str, value: str, source: SourceType, *, turn_id: str | None = None,
                   memory_id: str | None = None, context: str = "", sibling_value: str | None = None,
                   at: int | None = None) -> Claim | None:
        """Evidence against the active claim (key, value).

        If the contradiction names a context ("not when I'm tired") the claim itself is not weakened: a sibling
        claim for that context is created from `sibling_value` and returned instead.
        """
        key, value = _check_text(key, "key"), _check_text(value, "value")
        context = _check_text(context, "context", allow_empty=True)
        when = self._when(at)
        self._check_source(turn_id, memory_id)
        with self.store.transaction():
            self._close_timed_out(self._clock())
            claim = repo.find_active(self._db, key, value, "")
            if claim is None:
                raise NotFound(f"no active claim {key!r} = {value!r}")
            if context:
                if sibling_value is None:
                    raise RuleViolation("A contradiction with a context needs the value that holds in that context")
                return self.observe(key, sibling_value, source, turn_id=turn_id, memory_id=memory_id,
                                    context=context, at=when)  # None if it is only a guess for a one-value slot
            return self._record(claim, source, Polarity.CONTRADICT, turn_id, memory_id, when)

    def end(self, key: str, value: str, source: SourceType, *, turn_id: str | None = None,
            memory_id: str | None = None, context: str = "", ends_at: int | None = None,
            at: int | None = None) -> Claim:
        """"This was true and stops." Only the person's own words end a claim: now, or on `ends_at` if that is later.
        An ended claim keeps what was true and is no longer current. A weaker hint is only evidence against."""
        if source is not SourceType.USER_STATED:
            return self.contradict(key, value, source, turn_id=turn_id, memory_id=memory_id, context=context, at=at)
        key, value = _check_text(key, "key"), _check_text(value, "value")
        context = _check_text(context, "context", allow_empty=True)
        when = self._when(at)
        self._check_source(turn_id, memory_id)
        if ends_at is not None and (isinstance(ends_at, bool) or not isinstance(ends_at, int) or ends_at < 0):
            raise RuleViolation("An end date is milliseconds since 1970")
        with self.store.transaction():
            now = self._clock()
            self._close_timed_out(now)
            claim = repo.find_active(self._db, key, value, context)
            if claim is None:
                raise NotFound(f"no active claim {key!r} = {value!r}")
            said = ("turn", turn_id) if turn_id is not None else ("memory", memory_id)
            # Where the ending came from. It is not support, so it is never counted.
            lineage.record(self.store, ("claim", claim.claim_id), [], contradicting=[said], method="said",
                           maker="person-model", maker_version="1", at=when)
            if ends_at is not None and ends_at > now:
                claim = replace(claim, ends_at=ends_at, updated_at=now)
                repo.update_claim(self._db, claim)
            else:
                claim = self._close_ended(claim, now if ends_at is None else ends_at, now)
            self.store.add_audit(AuditRow(None, "claim_end_stated", Actor.HUMAN, claim.claim_id, now))
            return claim

    # --- what only the person decides -----------------------------------------------

    def confirm(self, claim_id: str, actor: Actor) -> Claim:
        """The person confirms a claim. Only a human can: without this no claim leaves the current layer."""
        self._human_only(actor, "confirm")
        with self.store.transaction():
            self._close_timed_out(self._clock())
            claim = self._open_claim(claim_id)
            if claim.user_confirmed:
                return claim
            now = self._clock()
            claim = replace(claim, user_confirmed=True, updated_at=now)
            repo.update_claim(self._db, claim)
            repo.add_history(self._db, claim, Event.CONFIRMED, now)
            self.store.add_audit(AuditRow(None, "claim_confirmed", actor, claim.claim_id, now))
            return self._promote(claim, now)

    def pattern_question(self) -> Claim | None:
        """The oldest claim repeated often enough to ask "is this an ongoing thing?", marked as asked.

        Each claim is returned once. No answer means it is not asked again; after a "no" only days more than
        14 days later count towards asking again. Answer with `confirm` or `decline_pattern`.
        """
        with self.store.transaction():
            now = self._clock()
            self._close_timed_out(now)
            for claim in sorted(self.active_claims(), key=lambda c: (c.created_at, c.claim_id)):
                if claim.transient or claim.user_confirmed or claim.layer is not Layer.CURRENT:
                    continue
                days = repo.support_days(self._db, claim.claim_id)
                last = repo.last_pattern_question(self._db, claim.claim_id)
                if last is not None:
                    if last["declined_at"] is None:
                        continue
                    quiet_until = day_of(last["declined_at"] + DECLINE_QUIET_DAYS * DAY_MS)
                    days = [d for d in days if d > quiet_until]
                if may_ask_about_pattern(claim.confidence, days):
                    repo.add_pattern_question(self._db, claim.claim_id, now)
                    return claim
        return None

    def decline_pattern(self, claim_id: str, actor: Actor) -> Claim:
        """The person says it is not an ongoing thing. The claim stays as it is, in the current layer."""
        self._human_only(actor, "answer about")
        with self.store.transaction():
            self._close_timed_out(self._clock())
            claim = self._open_claim(claim_id)
            if claim.transient or claim.user_confirmed:
                raise RuleViolation("There is no pattern question to answer for this claim")
            now = self._clock()
            last = repo.last_pattern_question(self._db, claim_id)
            if last is not None and last["declined_at"] is None:
                repo.decline_pattern_question(self._db, last["question_id"], now)
            else:  # they said so before being asked, or again
                repo.add_pattern_question(self._db, claim_id, now, now)
            self.store.add_audit(AuditRow(None, "pattern_declined", actor, claim.claim_id, now))
            return claim

    def retract(self, claim_id: str, actor: Actor) -> Claim:
        """The person says the claim is wrong. It closes at once, whatever its layer."""
        self._human_only(actor, "retract")
        with self.store.transaction():
            self._close_timed_out(self._clock())
            claim = self._open_claim(claim_id)
            now = self._clock()
            claim = replace(claim, status=ClaimStatus.RETRACTED, updated_at=now)
            repo.update_claim(self._db, claim)
            repo.add_history(self._db, claim, Event.RETRACTED, now)
            self.store.add_audit(AuditRow(None, "claim_retracted", actor, claim.claim_id, now))
            return claim

    # --- reading --------------------------------------------------------------------

    def get(self, claim_id: str) -> Claim:
        return self._with_trust([self._claim(claim_id)])[0]

    def active_claims(self, key: str | None = None, now: int | None = None) -> list[Claim]:
        """Claims in force now. A passing state past its 48 hours, or a claim past its end date, is hidden even if no
        sweep has run."""
        moment = self._clock() if now is None else now
        held = {ident for kind, ident in forget.held(self.store) if kind == "claim"}  # waiting to be forgotten
        return self._with_trust([c for c in repo.list_claims(self._db, key)
                                 if c.status is ClaimStatus.ACTIVE and c.claim_id not in held
                                 and (c.expires_at is None or c.expires_at > moment)
                                 and (c.ends_at is None or c.ends_at > moment)])

    def all_claims(self, key: str | None = None) -> list[Claim]:
        """Every claim including closed ones: the history of what was believed."""
        return self._with_trust(repo.list_claims(self._db, key))

    def _claim(self, claim_id: str) -> Claim:
        claim = repo.get_claim(self._db, claim_id)
        if claim is None:
            raise NotFound(claim_id)
        return claim

    def _with_trust(self, claims: list[Claim]) -> list[Claim]:
        found = trust.statuses(self.store, [("claim", c.claim_id) for c in claims])
        return [replace(c, trust=found["claim", c.claim_id].status) for c in claims]

    def evidence(self, claim_id: str) -> list[EvidenceRow]:
        self.get(claim_id)
        return repo.list_evidence(self._db, claim_id)

    def history(self, claim_id: str) -> list[HistoryRow]:
        self.get(claim_id)
        return repo.list_history(self._db, claim_id)

    def expire_current(self, now: int | None = None) -> int:
        """Close passing states nobody supported within 48 hours. Returns how many."""
        moment = self._clock() if now is None else now
        with self.store.transaction():
            return self._close_timed_out(moment)

    # --- inside ---------------------------------------------------------------------

    def _when(self, at: int | None) -> int:
        now = self._clock()
        when = now if at is None else at
        if isinstance(when, bool) or not isinstance(when, int) or not 0 <= when <= now + FUTURE_SKEW_MS:
            raise RuleViolation("Evidence time must be milliseconds since 1970 and cannot be in the future")
        # A timestamp says when evidence was recorded. Up to 5 minutes ahead is clock drift and is accepted, but it
        # counts as "now": a time ahead of the clock never makes evidence newer or a claim last longer.
        return min(when, now)

    def _check_source(self, turn_id: str | None, memory_id: str | None) -> None:
        if (turn_id is None) == (memory_id is None):
            raise RuleViolation("Evidence must point at exactly one turn or one memory")
        if turn_id is not None and self.store.get_turn(turn_id) is None:
            raise NotFound(f"turn {turn_id}")
        if memory_id is not None and self.store.get(memory_id) is None:
            raise NotFound(f"memory {memory_id}")

    @staticmethod
    def _human_only(actor: Actor, what: str) -> None:
        if actor is not Actor.HUMAN:
            raise RuleViolation(f"Only the person can {what} a claim")

    def _open_claim(self, claim_id: str) -> Claim:
        claim = self._claim(claim_id)
        if claim.status is not ClaimStatus.ACTIVE:
            raise RuleViolation(f"This claim is {claim.status.value}")
        return claim

    def _create(self, key: str, value: str, context: str, when: int, transient: bool, exclusive: bool,
                replacing: Claim | None = None) -> Claim:
        claim_id = f"clm_{when:012x}{secrets.token_hex(6)}"
        if replacing is not None:  # close the old value first: the slot holds one active claim
            self._db.execute("PRAGMA defer_foreign_keys = ON")  # the old row points at the new row, written next
            closed = replace(replacing, status=ClaimStatus.SUPERSEDED, updated_at=when, replaced_by=claim_id)
            repo.update_claim(self._db, closed)
            repo.add_history(self._db, closed, Event.SUPERSEDED, when, replaced_by=claim_id)
        claim = Claim(claim_id, key, value, context, transient, exclusive, Layer.CURRENT, ClaimStatus.ACTIVE,
                      1.0, 1.0, False, when, when, when + TRANSIENT_LIFETIME_MS if transient else None)
        repo.insert_claim(self._db, claim)
        repo.add_history(self._db, claim, Event.CREATED, when)
        return claim

    def _record(self, claim: Claim, source: SourceType, polarity: Polarity, turn_id: str | None,
                memory_id: str | None, when: int) -> Claim:
        day = day_of(when)
        counted = not repo.counted_already(self._db, claim.claim_id, source, polarity, day)
        weight = evidence_weight(source, polarity, claim.layer)
        repo.add_evidence(self._db, claim.claim_id, source, polarity, weight, day, when, counted, turn_id, memory_id)
        self.store.recount_support(self._clock())  # evidence naming something already erased never counts
        alpha, beta = repo.totals(self._db, claim.claim_id)
        expires = claim.expires_at
        if claim.transient and polarity is Polarity.SUPPORT:
            expires = max(expires or 0, when + TRANSIENT_LIFETIME_MS)  # supported again: the 48 hours start over
        claim = replace(claim, alpha=alpha, beta=beta, updated_at=when, expires_at=expires)
        repo.update_claim(self._db, claim)
        repo.add_history(self._db, claim, Event.SUPPORT if polarity is Polarity.SUPPORT else Event.CONTRADICT, when)
        if confidence(alpha, beta) < DEMOTE_BELOW:
            return self._demote(claim, when)
        return self._promote(claim, when)

    def _promote(self, claim: Claim, now: int) -> Claim:
        if claim.transient:
            return claim  # a passing state never becomes a lasting layer
        days = repo.support_days(self._db, claim.claim_id)
        while True:
            layer = next_layer(claim.layer, claim.confidence, claim.user_confirmed, days)
            if layer is claim.layer:
                return claim
            claim = replace(claim, layer=layer, updated_at=now)
            repo.update_claim(self._db, claim)
            repo.add_history(self._db, claim, Event.PROMOTED, now)

    def _demote(self, claim: Claim, now: int) -> Claim:
        claim = replace(claim, status=ClaimStatus.SUPERSEDED, updated_at=now)
        repo.update_claim(self._db, claim)
        repo.add_history(self._db, claim, Event.DEMOTED, now)
        return claim

    def _close_ended(self, claim: Claim, ends_at: int, now: int) -> Claim:
        claim = replace(claim, status=ClaimStatus.ENDED, ends_at=ends_at, updated_at=now)
        repo.update_claim(self._db, claim)
        repo.add_history(self._db, claim, Event.ENDED, now)
        return claim

    def _close_timed_out(self, now: int) -> int:
        closed = 0
        for claim_id in repo.ended_ids(self._db, now):
            claim = self._claim(claim_id)
            self._close_ended(claim, claim.ends_at, now)
            closed += 1
        for claim_id in repo.timed_out_ids(self._db, now):
            claim = replace(self._claim(claim_id), status=ClaimStatus.EXPIRED, updated_at=now)
            repo.update_claim(self._db, claim)
            repo.add_history(self._db, claim, Event.EXPIRED, now)
            closed += 1
        return closed
