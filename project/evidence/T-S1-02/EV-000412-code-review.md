# T-S1-02 independent review v5 (uncommitted changes on HEAD e40cb9b)
Runs: pytest 1572 passed, 8 xfailed; ruff all checks passed.

Observation.memories change: now tuple of RetrievedItem; plain strings or dicts are rejected with a clear error. Only users of eq_core.messages are the test files; src/eq_self has its own separate Observation class (unaffected). Earlier leak probes still clean for repr/str/logging (the probe's old call with str memories is now correctly refused).

check_newly_stored attacks (probe5.py): add and update writes accepted (list or tuple); delete, missing id, empty writes, wrong id in an Observation all rejected; generator, set, subclassed MemoryWrite, strings, None as writes all refused; None or other message types refused; subclass of RetrievalResult is checked like the base; non-newly_stored items ignored; str memories refused. Error text carries no private text. Deliberate bypass via object.__setattr__ on a frozen message can swap items after checking (the usual Python escape; not a finding).
Gaps (non-serious): duplicate ids (a delete and an add sharing one id) are accepted as the add counts; the check does not compare the write's key/text with the item, nor that the write belongs to this turn (it trusts the writes the caller passes); this is stated in the docs.

Mutation (16 mutants): 13 caught, including delete counted as a write, origin unchecked, Observation unchecked, RetrievalResult unchecked, other message accepted, all()->any(), memories back to str, key instead of id, both tolerances removed, whitespace written_by rule, repr pin removed.
Survived (3, non-serious, test gaps): isinstance instead of exact type for writes (subclassed MemoryWrite accepted); list/tuple restriction removed (generator/set accepted); `update` not counted as a write (only `add`). Add one test each.

Spec/doc: 09 section 2.6 Rounding bullet and Provenance tags, and the 02 note, match the code (tolerance 1e-12 on both edges; three origins; check_newly_stored for RetrievalResult and Observation, add or update only).

## Verdict: PASS
Serious findings: none.
