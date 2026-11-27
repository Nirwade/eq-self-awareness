"""Signal (atom) and Link (molecule bond).

Strength is confidence, importance or activation in [0, 1]. Polarity says whether a signal
supports (+1), opposes (-1) or is neutral (0) towards its subject. A Link joins two signal ids;
a positive weight attracts (supports), a negative weight repels (conflicts).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Signal:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "unknown"
    strength: float = 1.0
    polarity: int = 0
    timestamp: int = 0

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("signal kind must not be empty")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError("strength must be between 0 and 1")
        if self.polarity not in (-1, 0, 1):
            raise ValueError("polarity must be -1, 0 or 1")


@dataclass(frozen=True)
class Link:
    src: str
    dst: str
    weight: float
    kind: str = "relates"

    def __post_init__(self) -> None:
        if not -1.0 <= self.weight <= 1.0:
            raise ValueError("link weight must be between -1 and 1")

    @property
    def attracts(self) -> bool:
        return self.weight > 0

    @property
    def repels(self) -> bool:
        return self.weight < 0
