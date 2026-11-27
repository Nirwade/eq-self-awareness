"""Conflict detection: two signals about the same subject that pull in opposite directions."""

from __future__ import annotations

from dataclasses import dataclass

from eq_core.signal import Signal


@dataclass(frozen=True)
class Conflict:
    subject: str
    supporting: Signal
    opposing: Signal


def find_conflicts(signals: list[Signal]) -> list[Conflict]:
    by_subject: dict[str, list[Signal]] = {}
    for s in signals:
        subject = s.payload.get("subject")
        if subject and s.polarity != 0:
            by_subject.setdefault(subject, []).append(s)
    found: list[Conflict] = []
    for subject, group in by_subject.items():
        pos = [s for s in group if s.polarity > 0]
        neg = [s for s in group if s.polarity < 0]
        for a in pos:
            for b in neg:
                found.append(Conflict(subject, a, b))
    return found
