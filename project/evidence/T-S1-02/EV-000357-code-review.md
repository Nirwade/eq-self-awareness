# T-S1-02 re-review, 2026-12-04, reviewer: passed, 0 serious

Reviewed: src/eq_core/messages.py (sha256 9f08d467...), tests/test_messages.py (e0368d4b...), the 02 section 2.3 note.

## The five serious findings of EV-000344 are fixed
 S1: label must be the leading known state (ties alphabetical), "unknown" only with no known probability;
     state_source "none" exactly then; blank names refused. All earlier counter-examples now refused.
 S2: mixed and note added, band lowered when mixed. The reading "two leading KNOWN states" is right: spec 09's own
     example "I am not sad but angry" (anger 0.512, unknown 0.488) is given as medium; counting unknown would make
     it mixed and low.
 S3: Cue requires experiencer and status; user_reported only for self; strength up to 1.5.
 S4: confidence low or medium, evidence required, user_stated; at most 3 causes; the message is never "high".
 S5: uncertainty is a sentence, the band is confidence.
 Earlier non-serious 1 to 4 (label error naming states, weak privacy coverage, refillable mapping, double read)
 and the blank notice, exact part class and 1e-12 tolerance are fixed too.

## Checks run by me
 Full run 1535 passed, 8 xfailed; ruff clean.
 200000 random Distributions (U 0.5 to 2), each sent as spec 09 would: none refused. Up to 5000 labels pass the
 1e-12 sum. The spec's worked estimates are accepted.
 Failing containers give MessageError without their text; frozen mappings refuse re-init at every depth and still
 copy, deepcopy, pickle (all protocols), hash, asdict and replace.
 18 mutations of the fixes in a scratch copy: 17 caught by tests/test_messages.py.

## Not serious
 1. Surviving mutation: building the frozen mapping from the given object again (not the checked copy) fails no
    test; ShiftingMap's items() is not used by dict(), so the mapping half of that test proves little. Code is right.
 2. "Differ by less than 0.1" uses floats: 0.35 vs 0.25 counts as mixed, 0.45 vs 0.35 does not.
 3. Accepted though spec 09 would not produce them: a cue state "unknown"; strength above 1.0 on a cue that is not
    a direct self report; a zero-probability label kept in probs; the same cause three times; confidence "medium"
    on CauseHypotheses with no causes.
 4. The mixed reading is recorded in the module docstring only; worth a line in spec 09 or the decision log. A mixed
    low state gets band "unknown" while keeping a named label (literal reading); later modules must handle it.
 5. Left by choice, still true: str subclasses, message subclasses, no revalidation on unpickle, repr prints private
    text (T-S1-08 must not log it), memory add without evidence, free-text delete key, unknown keyword echoed in
    TypeError; design gaps (claim source type, estimate method, graph change content and origin, outcome signals,
    safety severity) to decide before their tasks.

## Requirements
 R-P26-16: the message tag only; no retrieval fills it yet. R-P27-18 is not claimed by this change.
