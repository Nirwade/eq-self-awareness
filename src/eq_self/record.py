"""The data that flows through the five stages. Each stage adds one field and never edits another's."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Cue:
    state: str          # e.g. "stress"
    word: str           # the evidence, as written
    strength: float     # 0..1 after intensity words
    source: str         # "user_reported" ("I feel ...") or "ai_inferred"


@dataclass(frozen=True)
class Observation:
    text: str
    context: dict[str, str]
    memories: tuple[str, ...]
    cues: tuple[Cue, ...]
    timestamp: int


@dataclass(frozen=True)
class StateEstimate:
    probs: dict[str, float]
    label: str                   # leading state, or "unknown"
    band: str                    # unknown | low | medium | high
    evidence: tuple[str, ...]
    source: str                  # user_reported | ai_inferred | none


@dataclass(frozen=True)
class CauseHypothesis:
    cause: str
    confidence: str              # low | medium
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Citation:
    line: str                    # the sentence it backs, word for word
    tier: str                    # "tested" on a mood, or a "link" between people only
    source: str                  # authors and year
    link: str


@dataclass(frozen=True)
class Impact:
    reasoning_risks: tuple[str, ...]
    behaviour_risks: tuple[str, ...]
    is_pattern: bool             # True only with sustained evidence over time
    note: str
    sources: tuple[Citation, ...] = ()


@dataclass(frozen=True)
class ResponsePlan:
    tone: str
    max_words: int
    check_in_first: bool
    hedge: bool
    ask_to_confirm: bool
    rules: tuple[str, ...]


@dataclass(frozen=True)
class PastEstimate:
    """One earlier estimate, used to tell a passing state from a lasting pattern."""
    label: str
    day: int
    source: str = "ai_inferred"


@dataclass(frozen=True)
class SelfRecord:
    observation: Observation | None = None
    state: StateEstimate | None = None
    causes: tuple[CauseHypothesis, ...] | None = None
    impact: Impact | None = None
    plan: ResponsePlan | None = None
    history: tuple[PastEstimate, ...] = field(default_factory=tuple)
