"""Step 5, Adjust: turn the evaluation into concrete rules for the next response."""

from __future__ import annotations

from dataclasses import replace

from eq_self.record import Impact, ResponsePlan, SelfRecord, StateEstimate

BASE_RULES = (
    "Never diagnose.",
    "Do not state an inferred emotion as a fact; say 'it sounds like' and invite correction.",
)
_LENGTH = {"short": 50, "medium": 100, "long": 500}


CAREFUL_RULE = "Do not joke. Suggest only small, low-risk steps."


def adjust(state: StateEstimate, impact: Impact, careful: bool = False) -> ResponsePlan:
    """The rule table of design 30. `careful` is careful mode (spec 09 section 7), decided by the safety layer."""
    plan = _plan(state, impact)
    if careful:
        plan = replace(plan, tone="warm and steady", max_words=_LENGTH["short"], rules=(*plan.rules, CAREFUL_RULE))
    return plan


def _plan(state: StateEstimate, impact: Impact) -> ResponsePlan:
    if state.label == "unknown" or state.band in ("unknown", "low"):
        return ResponsePlan("neutral", _LENGTH["long"], False, True, False, BASE_RULES)  # a maximum, D-119
    rules = list(BASE_RULES)
    heavy = state.label in ("stress", "anxiety", "sadness", "anger")
    if heavy:
        rules.append("Keep it short and simple; one next step at a time.")
    if "may overestimate risks" in impact.reasoning_risks:
        rules.append("Offer facts before reassurance.")
    if "may over-commit" in impact.reasoning_risks:
        rules.append("Gently check capacity before agreeing to more.")
    if impact.is_pattern:
        rules.append("Mention the pattern only as a question, and only if the person is open to it.")
    tone = "warm and steady" if heavy else "friendly"
    length = _LENGTH["short"] if heavy and state.band == "high" else _LENGTH["medium"]
    ask = state.source == "ai_inferred"  # a guess should be checked; a stated feeling need not be
    return ResponsePlan(tone, length, heavy and state.band == "high", True, ask, tuple(rules))


def run(record: SelfRecord, careful: bool = False) -> SelfRecord:
    if record.state is None or record.impact is None:
        raise ValueError("adjust needs a state and an impact")
    return replace(record, plan=adjust(record.state, record.impact, careful))
