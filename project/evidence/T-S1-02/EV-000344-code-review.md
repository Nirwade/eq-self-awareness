# T-S1-02 code review, 2026-12-04, reviewer: REJECTED, 5 serious

Reviewed: src/eq_core/messages.py, tests/test_messages.py, the note in docs/design/02_ARCHITECTURE.md 2.3,
against design 02, 03, 09. All 18 messages of the 2.3 table exist with the table's fields (four renamed, noted).
The problems are in what validation lets through, refuses, or cannot carry.

## Serious (acceptance: all messages with validation; invalid messages rejected)

S1. StateEstimate accepts estimates whose label is not the leading state (spec 09 section 1 top(), design 04 M12
"Label = top state"; the class docstring itself speaks of the leading label). All accepted:
 - probs stress 0.1, joy 0.6, unknown 0.3 with label "stress";
 - probs stress 0.99, unknown 0.01 with label "unknown", band "unknown";
 - label "stress" with probability 0.0; a label made of spaces.
 Related: state_source "none" with a named state is accepted. Fix: label must be a highest known label (ties:
 decide and test), "unknown" only when no known label has probability above 0; names non-empty.

S2. A StateEstimate the spec requires is rejected. Spec 09 2.6: when the top two are within 0.1 and both at least
 0.2, set "mixed" and lower the band one level. from_scores({stress:3.0, anxiety:2.8}) gives 0.441 / 0.412;
 the required band "low" raises 'StateEstimate.band must be "medium"'. There is also no mixed flag, and no place
 for the note other_person_only / negated_only of the same section.

S3. Cue cannot carry experiencer or status (spec 09 section 2 Output: "Observation (cues with experiencer and
 status)"; 2.2, 2.4: other / quoted / unknown cues are excluded but kept; negated cues are recorded as negated and
 add nothing). Both are refused as unexpected arguments, so "I am not sad" or "my colleague is stressed" can only
 travel as an ordinary cue of the user. The class repeats the prototype record in eq_self.

S4. Cause rules are not checked (spec 09 section 3: "Never high", "up to 3", "Each cause lists its evidence ids").
 Accepted: confidence "high", empty evidence, five or more causes. CauseHypothesis also cannot carry
 user_stated (3.6).

S5. Recommendation.uncertainty accepts only a band. Spec 09 5.5 says each recommendation carries "an uncertainty
 sentence" and gives two different ones (too few observations; exploration). Both are refused, and the message has
 no other field meant for them. The design table does not say it is a band, and the 2.3 note records no such
 decision. Fix: accept the sentence, or record a decision saying where it goes.

## Not serious (listed separately; first four worth fixing in the same pass)
 1. An error repeats caller data: StateEstimate.label lists the keys of probs in "must be one of: ...", although the
    module says errors never repeat a value. Shown with a private string as a key. Name no keys.
 2. The privacy test is weak: assert "text" in str(err) is satisfied by the modality list; it covers one field only.
 3. A "frozen" mapping can be changed after validation: msg.probs.__init__({"stress": 99}) works.
 4. _items checks the given list, then copies it in a second pass; a list that answers differently the second time
    stores unchecked values. Copy first, then check. (_mapping has the same shape; FrozenDict(value) reads again.)
 5. A subclass of Cue (or of another part) that skips __post_init__ is accepted inside a message; a str subclass can
    pass the non-empty test; a subclass of a message gets a new kind; unpickling does not validate again.
 6. TypeError for an unknown keyword repeats its name; errors from a custom mapping pass through unwrapped.
 7. Dataclass repr prints private text (UserTurn.text, MemoryWrite.text and so on). T-S1-08 must not log reprs.
 8. Also accepted: MemoryWrite add without evidence; delete whose key is free text; SafetyVerdict notice of spaces.
 9. Sum tolerance is 1e-6; spec 09 section 1 says 1e-12 for Distribution output.
10. Design gaps outside the 2.3 table, to decide before their tasks: PersonClaimUpdate has no source type
    (03 person_claims.source, 09 section 9 weights); StateEstimate no method (03 affect_estimates); GraphChange no
    node/edge content or origin (09 8.2); OutcomeRecord no "signals" (09 4.5); SafetyVerdict no severity (09 7).

## Requirements
 R-P05-09: fair once the above is fixed. R-P26-16: only the message tag exists; no retrieval fills it yet, so
 completion must not be read as the system keeping the distinction. R-P27-18 is not over-claimed: nothing in the
 diff claims it, and it has other unfinished tasks including X-07 (EXP-07).

## Checks run by me
 Probes in the scratchpad (probe_msg.py, probe_msg2.py). Full tests and ruff: see below.
 Full run: 893 passed, 8 xfailed; ruff: all checks passed. The tests pass and do not exercise S1 to S5
 (the valid StateEstimate example happens to have the leading label and is not mixed).
