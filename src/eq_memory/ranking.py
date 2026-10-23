"""Ranking: how easily a memory comes to mind, and how results are ordered.

Staged design (D-062):
1. Relevance is a gate: only the closest `gate` memories by meaning are ranked.
2. Guards (hidden, restricted, archived) are applied before ranking, in retrieval.
3. The survivors are ordered by relevance, adjusted by a bounded boost from
   importance and accessibility. A named profile, chosen by simple rules,
   sets how importance and accessibility are balanced inside the boost.

Relevance stays in charge: the boost can move a score by at most `boost_share`
(30%). Measured in EXP-003, an equal-weight sum of the three let importance and
recency push the right answer out of the top 10 (24 to 46 points worse than
relevance alone); this form stays within 1 point.

Confidence and emotional labels are NOT ranking terms. Confidence says how
reliable a memory is, and labels say how to handle it (D-048, D-049).

Accessibility is the ACT-R base-level formula (D-052):
    B = ln( sum over uses of (hours since use) ** -d ),  d = 0.5
Creation counts as the first use. Time is real elapsed hours, clamped to a
minimum so a use "just now" does not give an infinite value. A memory with no
use times at all is given the floor value instead of ln(0).

All constants are starting values to be tuned by testing; a change must be
recorded as a decision (D-052).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

MS_PER_HOUR = 3_600_000


@dataclass(frozen=True)
class Weights:
    """How importance and accessibility are balanced inside the boost."""

    importance: float
    accessibility: float


DEFAULT = "default"
GOAL_IDENTITY = "goal_identity"
RECENT = "recent"

PROFILES: dict[str, Weights] = {
    DEFAULT: Weights(1.0, 1.0),  # balanced
    GOAL_IDENTITY: Weights(2.0, 0.5),  # who I am, what I want: importance up
    RECENT: Weights(0.5, 2.0),  # what happened lately: recency up
}


@dataclass(frozen=True)
class RankingConfig:
    gate: int = 100  # candidates kept by relevance before ranking
    boost_share: float = 0.3  # most the boost can move a score
    decay: float = 0.5  # ACT-R decay d
    min_hours: float = 1 / 60  # clamp: one minute
    floor_hours: float = 8766.0  # protected floor = one use this long ago (a year)
    mid_hours: float = 168.0  # accessibility 0.5 = one use this long ago (a week)
    scale: float = 1.0  # steepness of the accessibility curve
    cleanup_below: float = 0.1  # accessibility under which a memory is listed
    profiles: Mapping[str, Weights] = field(default_factory=lambda: dict(PROFILES))

    @property
    def floor_level(self) -> float:
        """B of a single use `floor_hours` ago."""
        return -self.decay * math.log(self.floor_hours)

    @property
    def mid_level(self) -> float:
        return -self.decay * math.log(self.mid_hours)


_RECENT = re.compile(
    r"\b(yesterday|today|tonight|recently|lately|earlier|just now|this (morning|week|"
    r"month)|last (night|week|month|time)|(few|couple of) (days|hours|weeks) ago)\b",
    re.IGNORECASE,
)
_GOAL = re.compile(
    r"\b(goals?|values?|dreams?|ambitions?|aspirations?|purpose|identity|"
    r"who am i|who is he|who is she|long[- ]term|life plan|what do i want)\b",
    re.IGNORECASE,
)


def select_profile(query: str) -> str:
    """Pick a weight profile from the wording of the question (simple rules)."""
    if _RECENT.search(query):
        return RECENT
    if _GOAL.search(query):
        return GOAL_IDENTITY
    return DEFAULT


def base_level(use_times_ms: Sequence[int], now_ms: int, cfg: RankingConfig) -> float:
    """ACT-R base-level activation from the times of every use."""
    total = 0.0
    for t in use_times_ms:
        hours = max((now_ms - t) / MS_PER_HOUR, cfg.min_hours)
        total += hours ** -cfg.decay
    if total <= 0.0:
        return cfg.floor_level  # no uses at all: never take the log of zero
    return math.log(total)


def accessibility_level(
    use_times_ms: Sequence[int], now_ms: int, protected: bool, cfg: RankingConfig
) -> float:
    level = base_level(use_times_ms, now_ms, cfg)
    return max(level, cfg.floor_level) if protected else level


def accessibility_score(level: float, cfg: RankingConfig) -> float:
    """Map the base level to 0..1 with a fixed S-curve (stable across queries)."""
    return 1.0 / (1.0 + math.exp(-(level - cfg.mid_level) / cfg.scale))


def importance_score(importance: int) -> float:
    return (importance - 1) / 9.0


def scale_relevance(values: Sequence[float]) -> list[float]:
    """Min-max scale cosine similarities across the candidate set."""
    low, high = min(values), max(values)
    if high - low < 1e-12:
        return [1.0 for _ in values]
    return [(v - low) / (high - low) for v in values]


def boost(importance: float, accessibility: float, weights: Weights) -> float:
    """Weighted mean of importance and accessibility, 0..1."""
    total = weights.importance + weights.accessibility
    return (weights.importance * importance + weights.accessibility * accessibility) / total


def combine(
    relevance: float, importance: float, accessibility: float, weights: Weights,
    boost_share: float = 0.3,
) -> float:
    """Relevance (scaled 0..1) adjusted by at most `boost_share` of itself."""
    lift = boost(importance, accessibility, weights)
    return relevance * ((1.0 - boost_share) + boost_share * lift)


# Starting importance by kind, used when nobody gives one (decision 6, D-062).
SUGGESTED_IMPORTANCE = {
    "identity": 8,
    "goal": 8,
    "social": 6,
    "project": 6,
    "semantic": 5,
    "behavioral": 5,
    "outcome": 5,
    "agent": 5,
    "episodic": 4,
    "temporal": 4,
}


def suggest_importance(kind: str) -> int:
    return SUGGESTED_IMPORTANCE.get(kind, 5)
