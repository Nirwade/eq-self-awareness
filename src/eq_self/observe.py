"""Step 1, Observe: collect the input, its context and relevant memory, and pull out emotion cues."""

from __future__ import annotations

import re
from dataclasses import replace

from eq_self.lexicon import INTENSIFIERS, NEGATIONS, SELF_REPORT, STATE_WORDS
from eq_self.record import Cue, Observation, SelfRecord

_TOKEN = re.compile(r"[a-z']+")


def extract_cues(text: str) -> tuple[Cue, ...]:
    lowered = text.lower()
    tokens = _TOKEN.findall(lowered)
    cues: list[Cue] = []
    for i, tok in enumerate(tokens):
        for state, words in STATE_WORDS.items():
            if tok not in words:
                continue
            window = tokens[max(0, i - 3):i]
            if any(w in NEGATIONS or w.endswith("n't") for w in window):
                continue  # "not stressed" is not evidence of stress
            strength = 0.7
            for w in window:
                strength *= INTENSIFIERS.get(w, 1.0)
            reported = any(" ".join(window[-2:]).endswith(p) or p in " ".join(window) for p in SELF_REPORT)
            cues.append(Cue(state, tok, min(strength, 1.0), "user_reported" if reported else "ai_inferred"))
    return tuple(cues)


def observe(text: str, context: dict[str, str] | None = None,
            memories: list[str] | None = None, now: int = 0) -> Observation:
    if not text.strip():
        raise ValueError("nothing to observe: empty input")
    return Observation(text=text, context=dict(context or {}), memories=tuple(memories or ()),
                       cues=extract_cues(text), timestamp=now)


def run(record: SelfRecord, text: str, context: dict[str, str] | None = None,
        memories: list[str] | None = None, now: int = 0) -> SelfRecord:
    return replace(record, observation=observe(text, context, memories, now))
