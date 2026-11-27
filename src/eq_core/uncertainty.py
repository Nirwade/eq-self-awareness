"""Probability distributions over labels, always keeping room for "unknown"."""

from __future__ import annotations

import math
from dataclasses import dataclass

UNKNOWN = "unknown"


def band_for(p: float) -> str:
    """Plain bands, not false precision. p is the probability of the leading label."""
    if p <= 0:
        return "unknown"
    if p < 0.4:
        return "low"
    if p < 0.65:
        return "medium"
    return "high"


@dataclass(frozen=True)
class Distribution:
    probs: dict[str, float]

    @classmethod
    def from_scores(cls, scores: dict[str, float], unknown_mass: float = 1.0) -> Distribution:
        """Evidence scores become probabilities; the unknown share shrinks as evidence grows."""
        if any(s < 0 for s in scores.values()):
            raise ValueError("scores must not be negative")
        total = sum(scores.values()) + unknown_mass
        probs = {k: v / total for k, v in scores.items() if v > 0}
        probs[UNKNOWN] = unknown_mass / total
        return cls(probs)

    def top(self) -> tuple[str, float]:
        """Leading label that is not 'unknown'; ('unknown', share) when there is no evidence."""
        known = {k: v for k, v in self.probs.items() if k != UNKNOWN}
        if not known:
            return UNKNOWN, self.probs.get(UNKNOWN, 1.0)
        label = max(known, key=known.__getitem__)
        return label, known[label]

    def entropy(self) -> float:
        return -sum(p * math.log2(p) for p in self.probs.values() if p > 0)
