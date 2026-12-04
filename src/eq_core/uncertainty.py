"""Probability distributions over labels, always keeping room for "unknown"."""

from __future__ import annotations

import math
from dataclasses import dataclass

UNKNOWN = "unknown"


def band_for(p: float) -> str:
    """Plain bands, not false precision. p is the probability of the leading label."""
    if not math.isfinite(p):
        raise ValueError("a probability must be a finite number")
    if p <= 0:
        return "unknown"
    if p < 0.4:
        return "low"
    if p < 0.65:
        return "medium"
    return "high"


def _is_finite_number(x: object) -> bool:
    try:
        return math.isfinite(x)  # type: ignore[arg-type]
    except (TypeError, OverflowError):
        return False


@dataclass(frozen=True)
class Distribution:
    probs: dict[str, float]

    @classmethod
    def from_scores(cls, scores: dict[str, float], unknown_mass: float = 1.0) -> Distribution:
        """Evidence scores become probabilities; the unknown share shrinks as evidence grows.

        Rules: spec 09 section 1. Invalid input raises ValueError; nothing is guessed.
        """
        if any(not isinstance(k, str) or not k or k == UNKNOWN for k in scores):
            raise ValueError(f"labels must be non-empty strings other than {UNKNOWN!r}")
        if not _is_finite_number(unknown_mass) or unknown_mass <= 0:
            raise ValueError("unknown_mass must be a finite number above 0")
        if any(not _is_finite_number(s) or s < 0 for s in scores.values()):
            raise ValueError("scores must be finite and not negative")
        total = sum(scores.values()) + unknown_mass
        if not math.isfinite(total):
            raise ValueError("scores are too large to add up")
        probs = {k: v / total for k, v in scores.items() if v > 0}
        probs[UNKNOWN] = unknown_mass / total
        return cls(probs)

    def top(self) -> tuple[str, float]:
        """Leading label that is not 'unknown'; ('unknown', share) when there is no evidence."""
        known = {k: v for k, v in self.probs.items() if k != UNKNOWN}
        if not known:
            return UNKNOWN, self.probs.get(UNKNOWN, 1.0)
        label = min(known, key=lambda k: (-known[k], k))  # ties go to the alphabetically first label
        return label, known[label]

    def band(self) -> str:
        """Band of the leading label; 'unknown' when there is no evidence."""
        label, p = self.top()
        return UNKNOWN if label == UNKNOWN else band_for(p)

    def entropy(self) -> float:
        return -sum(p * math.log2(p) for p in self.probs.values() if p > 0)
