"""Step 3, Analyze: propose possible causes. These are hypotheses with evidence, never conclusions."""

from __future__ import annotations

from dataclasses import replace

from eq_self.lexicon import CAUSE_WORDS
from eq_self.record import CauseHypothesis, Observation, SelfRecord, StateEstimate


def analyze(obs: Observation, state: StateEstimate) -> tuple[CauseHypothesis, ...]:
    if state.label == "unknown":
        return ()
    in_text = obs.text.lower()
    found: list[CauseHypothesis] = []
    for cause, words in CAUSE_WORDS.items():
        hits = [w for w in words if w in in_text]
        from_memory = [w for m in obs.memories for w in words if w in m.lower()]
        if not hits and not from_memory:
            continue
        # said in this message counts for more than a past memory; one hit is never "high"
        confidence = "medium" if hits and (len(hits) > 1 or from_memory) else "low"
        evidence = tuple(f"message: {w}" for w in hits) + tuple(f"memory: {w}" for w in from_memory[:2])
        found.append(CauseHypothesis(cause, confidence, evidence))
    order = {"medium": 0, "low": 1}
    return tuple(sorted(found, key=lambda c: (order[c.confidence], -len(c.evidence))))


def run(record: SelfRecord) -> SelfRecord:
    if record.observation is None or record.state is None:
        raise ValueError("analyze needs an observation and a state")
    return replace(record, causes=analyze(record.observation, record.state))
