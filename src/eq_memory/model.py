"""Data types for the memory store. No database code lives here (D-058)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

SCHEMA_VERSION = 2
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class Kind(StrEnum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    BEHAVIORAL = "behavioral"
    GOAL = "goal"
    SOCIAL = "social"
    OUTCOME = "outcome"
    IDENTITY = "identity"
    TEMPORAL = "temporal"
    PROJECT = "project"
    AGENT = "agent"


class SourceType(StrEnum):
    USER = "user"
    AI_INFERENCE = "ai_inference"
    DOCUMENT = "document"
    AGENT = "agent"
    SYSTEM = "system"


class Actor(StrEnum):
    SYSTEM = "system"
    LLM = "llm"
    HUMAN = "human"
    PIPELINE = "pipeline"


class ImportanceBy(StrEnum):
    AI = "ai"
    RULE = "rule"
    USER = "user"


class EmotionalLabel(StrEnum):
    PAINFUL = "painful"
    EMBARRASSING = "embarrassing"
    FUN = "fun"
    MOVED_PAST = "moved_past"
    NEUTRAL = "neutral"


class Lifetime(StrEnum):
    TEMPORARY = "temporary"
    DAYS_WEEKS = "days_weeks"
    MONTHS_YEARS = "months_years"
    LONG_TERM = "long_term"


class Status(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    FLAGGED = "flagged"
    DELETED = "deleted"


class ConfidenceBand(StrEnum):
    STRONGLY_SUPPORTED = "strongly_supported"
    POSSIBLE = "possible"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


class EvidenceKind(StrEnum):
    OBSERVED = "observed"
    REPORTED = "reported"
    INFERRED = "inferred"
    USER_BELIEF = "user_belief"
    UNKNOWN = "unknown"


class Strength(StrEnum):
    STRONG = "strong"
    POSSIBLE = "possible"
    UNCERTAIN = "uncertain"
    UNKNOWN = "unknown"


class EvidenceRole(StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"


class UseKind(StrEnum):
    RETRIEVED = "retrieved"
    CONFIRMED_BY_EVIDENCE = "confirmed_by_evidence"


class MemoryError_(Exception):
    """Base class for memory-store errors."""


class RuleViolation(MemoryError_):
    """An operation would break one of the memory rules."""


class NotFound(MemoryError_):
    """The memory does not exist in this namespace."""


class ModelMismatch(MemoryError_):
    """A vector comes from a different embedding model or version than the namespace uses."""


@dataclass(frozen=True)
class Namespace:
    """One user's one memory space. Each namespace has its own storage."""

    user_id: str
    memory_space: str = "personal"

    def __post_init__(self) -> None:
        for value in (self.user_id, self.memory_space):
            if not _NAME.match(value):
                raise ValueError(f"Invalid namespace part: {value!r}")

    def __str__(self) -> str:
        return f"{self.user_id}/{self.memory_space}"


@dataclass(frozen=True)
class MemoryRecord:
    """One memory. `slot_id` is None until the record is stored."""

    memory_id: str
    namespace: str
    kind: Kind
    content: str
    source_type: SourceType
    source_ref: str | None
    created_at: int  # UTC milliseconds
    importance: int  # 1 to 10
    importance_by: ImportanceBy
    protected: bool
    dont_raise: bool
    restricted: bool
    emotional_label: EmotionalLabel | None
    lifetime: Lifetime
    expires_at: int | None
    status: Status
    confidence_band: ConfidenceBand
    support_count: int
    contradict_count: int
    accessibility: float | None  # filled in by MVP-3
    version: int
    schema_version: int
    updated_at: int
    deleted_at: int | None
    slot_id: int | None = None


@dataclass(frozen=True)
class EvidenceLink:
    belief_id: str
    evidence_id: str
    role: EvidenceRole
    evidence_kind: EvidenceKind
    strength: Strength
    active: bool
    added_at: int


@dataclass(frozen=True)
class VersionRow:
    memory_id: str
    version: int
    content: str
    changed_at: int
    changed_by: Actor
    reason: str


@dataclass(frozen=True)
class UseRow:
    memory_id: str
    used_at: int
    how: UseKind


@dataclass(frozen=True)
class AuditRow:
    memory_id: str | None
    action: str
    actor: Actor
    reason: str
    at: int
