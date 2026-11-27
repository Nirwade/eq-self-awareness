"""Step 4, Evaluate: what could this state do to reasoning and behaviour, and is it a pattern?

A temporary state is never promoted to identity. A pattern needs the same state on at least
MIN_OCCURRENCES separate days (including today), with the same state each time counted once per day.
"""

from __future__ import annotations

from dataclasses import replace

from eq_self.record import Impact, PastEstimate, SelfRecord, StateEstimate

MIN_OCCURRENCES = 3

_REASONING = {
    "stress": ("narrow focus on the immediate problem", "may overlook long-term options"),
    "anxiety": ("may overestimate risks", "may seek reassurance instead of information"),
    "sadness": ("may read neutral events negatively", "low energy for planning"),
    "anger": ("may read intent into others' actions", "may favour a fast reaction"),
    "joy": ("may underestimate risks", "may over-commit"),
    "calm": ("steady reasoning", "little concern"),
}
_BEHAVIOUR = {
    "stress": ("rushing", "dropping low-urgency tasks"),
    "anxiety": ("avoiding", "checking repeatedly"),
    "sadness": ("withdrawing", "postponing"),
    "anger": ("sharp replies", "impulsive decisions"),
    "joy": ("impulsive agreement",),
    "calm": (),
}


def is_pattern(label: str, history: tuple[PastEstimate, ...], today: int | None = None) -> bool:
    days = {h.day for h in history if h.label == label}
    if today is not None:
        days.add(today)
    return len(days) >= MIN_OCCURRENCES


def evaluate(state: StateEstimate, history: tuple[PastEstimate, ...], today: int | None = None) -> Impact:
    if state.label == "unknown" or state.band in ("unknown", "low"):
        return Impact((), (), False, "Not enough evidence to say how this affects reasoning.")
    pattern = is_pattern(state.label, history, today)
    note = (f"'{state.label}' has appeared on {MIN_OCCURRENCES}+ separate days: a possible pattern, still a hypothesis."
            if pattern else f"'{state.label}' is treated as a passing state, not part of who the person is.")
    return Impact(_REASONING.get(state.label, ()), _BEHAVIOUR.get(state.label, ()), pattern, note)


def run(record: SelfRecord, today: int | None = None) -> SelfRecord:
    if record.state is None:
        raise ValueError("evaluate needs a state")
    return replace(record, impact=evaluate(record.state, record.history, today))
