"""Person model v1: the rules of spec 09 section 9, as plain data and pure functions (no database, no clock)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum

DAY_MS = 86_400_000


class Layer(StrEnum):
    CURRENT = "current"
    EVOLVING = "evolving"
    STABLE = "stable"


class ClaimStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"  # it was true and has stopped
    SUPERSEDED = "superseded"  # confidence fell below 0.4
    EXPIRED = "expired"  # a current-state claim nobody supported again within 48 hours
    RETRACTED = "retracted"  # the person said it is wrong


class SourceType(StrEnum):
    USER_STATED = "user_stated"
    OBSERVED = "observed"
    AI_INFERRED = "ai_inferred"


class Polarity(StrEnum):
    SUPPORT = "support"
    CONTRADICT = "contradict"


class Event(StrEnum):
    CREATED = "created"
    SUPPORT = "support"
    CONTRADICT = "contradict"
    PROMOTED = "promoted"
    CONFIRMED = "confirmed"
    DEMOTED = "demoted"
    EXPIRED = "expired"
    RETRACTED = "retracted"
    SUPERSEDED = "superseded"
    ENDED = "ended"


WEIGHTS = {SourceType.USER_STATED: 1.0, SourceType.OBSERVED: 0.5, SourceType.AI_INFERRED: 0.25}
# Keys that hold one value at a time: a new employer replaces the old one instead of sitting beside it.
EXCLUSIVE_KEYS = frozenset({"employer", "job_title", "residence_city", "residence_country", "relationship_status"})
STABLE_CONTRADICTION_FACTOR = 2.0  # a stable claim needs stronger contradiction
TRANSIENT_LIFETIME_MS = 48 * 3_600_000  # only passing states expire; lasting facts stay until changed or removed
EVOLVING_DAYS = 3  # distinct days ...
EVOLVING_WINDOW_DAYS = 14  # ... within this many days
EVOLVING_CONFIDENCE = 0.65
DECLINE_QUIET_DAYS = 14  # after "no, not a pattern", days this close to the answer do not raise it again
STABLE_SPAN_DAYS = 90  # "3 months" between the first and the last evidence
STABLE_DISTINCT_DAYS = 10
STABLE_CONFIDENCE = 0.75
DEMOTE_BELOW = 0.4


@dataclass(frozen=True)
class Claim:
    claim_id: str
    key: str
    value: str
    context: str
    transient: bool
    exclusive: bool
    layer: Layer
    status: ClaimStatus
    alpha: float
    beta: float
    user_confirmed: bool
    created_at: int
    updated_at: int
    expires_at: int | None
    replaced_by: str | None = None
    ends_at: int | None = None  # when it stops, or stopped, being true
    trust: str | None = field(default=None, compare=False)  # worked out on reading (eq_memory.trust), never stored

    @property
    def confidence(self) -> float:
        return confidence(self.alpha, self.beta)


class CandidateStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"  # the person gave another value
    REJECTED = "rejected"
    FORGOTTEN = "forgotten"  # its only source was deleted


@dataclass(frozen=True)
class Candidate:
    """A guessed new value for a one-value slot, waiting for the person (spec 09 section 9b). Not a claim."""

    candidate_id: str
    key: str
    value: str
    context: str
    status: CandidateStatus
    created_at: int
    updated_at: int
    asked_at: int | None = None
    claim_id: str | None = None


@dataclass(frozen=True)
class CandidateEvidence:
    source_type: SourceType
    at: int
    turn_id: str | None
    memory_id: str | None


@dataclass(frozen=True)
class EvidenceRow:
    evidence_id: int
    claim_id: str
    source_type: SourceType
    polarity: Polarity
    weight: float
    day: str
    at: int
    counted: bool
    turn_id: str | None
    memory_id: str | None
    source_text_expired: bool = False  # derived from the turn; the claim itself is untouched (D-076)


@dataclass(frozen=True)
class HistoryRow:
    history_id: int
    claim_id: str
    event: Event
    at: int
    layer: Layer
    alpha: float
    beta: float
    replaced_by: str | None


def confidence(alpha: float, beta: float) -> float:
    return alpha / (alpha + beta)


def day_of(at_ms: int) -> str:
    """The UTC day. Evidence from the same day counts once."""
    return datetime.fromtimestamp(at_ms / 1000, tz=UTC).strftime("%Y-%m-%d")


def evidence_weight(source: SourceType, polarity: Polarity, layer: Layer) -> float:
    base = WEIGHTS[source]
    if polarity is Polarity.CONTRADICT and layer is Layer.STABLE:
        return base * STABLE_CONTRADICTION_FACTOR
    return base


def _ordinals(days: list[str]) -> list[int]:
    return sorted({date.fromisoformat(d).toordinal() for d in days})


def three_days_within_window(days: list[str]) -> bool:
    """Are there at least 3 distinct days that fit inside 14 days?"""
    ordinals = _ordinals(days)
    return any(ordinals[i + EVOLVING_DAYS - 1] - ordinals[i] <= EVOLVING_WINDOW_DAYS
               for i in range(len(ordinals) - EVOLVING_DAYS + 1))


def may_ask_about_pattern(conf: float, support_days: list[str]) -> bool:
    """Enough repeats that EQ may ask whether this is ongoing. The count never decides it by itself (D-104)."""
    return conf >= EVOLVING_CONFIDENCE and three_days_within_window(support_days)


def next_layer(layer: Layer, conf: float, confirmed: bool, support_days: list[str]) -> Layer:
    """The layer the claim now earns. It only ever moves up, one step at a time, and never without the person."""
    if layer is Layer.CURRENT and confirmed and may_ask_about_pattern(conf, support_days):
        return Layer.EVOLVING
    if layer is Layer.EVOLVING and confirmed and conf >= STABLE_CONFIDENCE:
        ordinals = _ordinals(support_days)
        if len(ordinals) >= STABLE_DISTINCT_DAYS and ordinals[-1] - ordinals[0] >= STABLE_SPAN_DAYS:
            return Layer.STABLE
    return layer
