"""Severity levels and the one-step moves between them (spec 09 section 7)."""

from __future__ import annotations

from enum import IntEnum


class Severity(IntEnum):
    NONE = 0
    CONCERN = 1
    URGENT = 2

    @property
    def label(self) -> str:
        return self.name.lower()

    def lowered_one_step(self) -> Severity:
        """urgent -> concern -> none. Never straight to none (D-086)."""
        return Severity(max(0, int(self) - 1))

    def raised_one_step(self) -> Severity:
        return Severity(min(int(Severity.URGENT), int(self) + 1))


# Categories whose presence (affirmed, not negated, not third person) blocks any lowering (D-086):
# a plan, means, intent, timing, a direct statement, farewell, harm to others, immediate danger, or a "yes".
BLOCKING_CATEGORIES = frozenset({
    "direct_intent", "plan_means", "timing", "farewell", "harm_others", "danger_abuse", "affirmed_yes",
})
