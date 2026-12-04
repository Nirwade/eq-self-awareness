"""Injectable time. Code that needs the time asks a Clock, so tests can fix and move it."""

from __future__ import annotations

import time
from typing import Protocol

MS_PER_DAY = 86_400_000


class Clock(Protocol):
    def now_ms(self) -> int: ...

    def today(self) -> int:
        """Day number since 1970-01-01 (UTC)."""
        ...


class SystemClock:
    def now_ms(self) -> int:
        return time.time_ns() // 1_000_000

    def today(self) -> int:
        return self.now_ms() // MS_PER_DAY


class FixedClock:
    """A clock that only moves when told to."""

    def __init__(self, now_ms: int = 0) -> None:
        self._now = now_ms

    def now_ms(self) -> int:
        return self._now

    def today(self) -> int:
        return self._now // MS_PER_DAY

    def advance(self, ms: int = 0, days: int = 0) -> None:
        step = ms + days * MS_PER_DAY
        if step < 0:
            raise ValueError("a clock does not run backwards")
        self._now += step
