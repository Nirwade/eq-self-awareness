"""Signal (atom) and Link (molecule bond).

Strength is confidence, importance or activation in [0, 1]. Polarity says whether a signal
supports (+1), opposes (-1) or is neutral (0) towards its subject. A Link joins two signal ids;
a positive weight attracts (supports), a negative weight repels (conflicts).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


class LinkError(ValueError):
    pass


def new_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class Signal:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "unknown"
    strength: float = 1.0
    polarity: int = 0
    timestamp: int = 0
    id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        if not self.kind:
            raise ValueError("signal kind must not be empty")
        if not self.id:
            raise ValueError("signal id must not be empty")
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
        if not self.src or not self.dst:
            raise LinkError("a link needs the ids of both ends")
        if not -1.0 <= self.weight <= 1.0:
            raise ValueError("link weight must be between -1 and 1")

    @classmethod
    def between(cls, src: Signal, dst: Signal, weight: float, kind: str = "relates") -> Link:
        """A link built from two real signals, so both ids exist by construction."""
        return cls(src.id, dst.id, weight, kind)

    @property
    def attracts(self) -> bool:
        return self.weight > 0

    @property
    def repels(self) -> bool:
        return self.weight < 0


def check_links(links: Iterable[Link], signals: Iterable[Signal]) -> None:
    """Raise LinkError if any link points at an id that none of the signals has."""
    known = {s.id for s in signals}
    missing = sorted({end for link in links for end in (link.src, link.dst) if end not in known})
    if missing:
        raise LinkError("link refers to unknown signal id(s): " + ", ".join(missing))
