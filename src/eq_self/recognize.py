"""Step 2, Recognize: estimate the current state as a probability spread, keeping 'unknown' honest."""

from __future__ import annotations

from dataclasses import replace

from eq_core.uncertainty import UNKNOWN, Distribution, band_for
from eq_self.record import Observation, SelfRecord, StateEstimate


def recognize(obs: Observation) -> StateEstimate:
    if not obs.cues:
        return StateEstimate({UNKNOWN: 1.0}, UNKNOWN, "unknown", (), "none")
    scores: dict[str, float] = {}
    for cue in obs.cues:
        weight = cue.strength * (1.5 if cue.source == "user_reported" else 1.0)
        scores[cue.state] = scores.get(cue.state, 0.0) + weight
    dist = Distribution.from_scores(scores)
    label, p = dist.top()
    leading = [c for c in obs.cues if c.state == label]
    source = "user_reported" if any(c.source == "user_reported" for c in leading) else "ai_inferred"
    return StateEstimate(dict(dist.probs), label, band_for(p), tuple(c.word for c in leading), source)


def run(record: SelfRecord) -> SelfRecord:
    if record.observation is None:
        raise ValueError("recognize needs an observation first")
    return replace(record, state=recognize(record.observation))
