# T-S1-02 independent review v7 (uncommitted changes on HEAD bffe762)
pytest 1589 passed, 8 xfailed; ruff clean.

D-085 Option 1 (mixed band never below low): code matches spec 09 2.6. Probes: 0.38/0.30/unknown 0.32 mixed gives band low (unknown refused); 0.45/0.40 mixed gives low (medium refused); high unmixed stays high. The `and expected != UNKNOWN` guard is unreachable (the label is the leading known state; unknown label only when no known state has probability, then mixed is False): equivalent, not a defect.

check_newly_stored(message, writes, turn) attacks (probe7.py): rejected: wrong turn id (also for an unused write, and for a delete of another turn), duplicate ids (add/add, delete/update), item key differing, text differing (whitespace and case too), item with matching text but different key, delete as the named write, missing write, id with trailing whitespace, turn None / str / UserTurn subclass / other message type, the old two-argument call (TypeError), writes as generator/set/subclassed MemoryWrite (earlier tests). Accepted correctly: add and update for a newly_stored item in RetrievalResult and Observation.
MemoryWrite.turn_id: required non-empty string (blank, int, missing refused). Only users of MemoryWrite are messages.py and its tests (nothing in src/eq_self, eq_memory or others), and the design-table test passes with turn_id added; docs 02 table/note and 09 Provenance tags are consistent with the code.

Mutation (16 mutants): 13 caught, including turn check removed, duplicate check removed, turn_id unchecked, key/text unchecked, delete counted, origin unchecked, floor changes (floor at unknown, no floor, never lowers), turn_id not required, isinstance for writes. Survived: (a) `mixed and expected != UNKNOWN` guard removed (equivalent); (b) turn_id check restricted to non-delete writes (a delete write for another turn would be accepted): no test with a foreign-turn delete; (c) text compared after strip(): no test for whitespace-only differences. (b) and (c) are non-serious test gaps; add one test each.
Non-serious, by design (documented): the check works from the caller's list and cannot find a write the caller omitted.

## Verdict: PASS
Serious findings: none.
