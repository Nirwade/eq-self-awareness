T-S2-05 review (independent; tests written by the lead, no source changed).
Verified: git diff on src is empty. 15 tests pass, ruff clean. The filter is MemorySearch._visible, reached from _gather for both backends.
Mutation checks on a scratch copy of src (not the repo): removing the PAST check -> 11 of 15 fail; changing expiry >= to > -> 3 fail; ignoring the _visible result -> 11 fail; expiry not read from the store -> 13 fail; clock ignored when now_ms is None -> 1 fail; time_state label dropped -> 2 fail. Both acceptance lines hold: expired memory never returned by search without user_initiated; test fails if the filter is removed.
Real probe: expired memory hidden at now >= expires_at, shown at 1 ms before; a future-start memory is returned and labelled FUTURE (D-063 only requires hiding the past).
Not serious, for the lead to fix or accept:
1. test_live_memories_are_found_even_when_many_expired_ones_match_better uses 40 expired memories but the gate is 100, so a post-filter implementation passes it. With 130 expired it fails on that mutation (checked). Use more than ranking.gate (e.g. 130).
2. MemoryService.recall(memory_id) (and MemoryServiceAdapter.recall in eq_core) returns an expired memory and records a use. D-063 point 2 says every retrieval path. No production caller uses it today, so not serious, but the port is a way in. Hide in recall or record as a limit.
3. cleanup_candidates, eq_ui list_memories, eq_eval stored_memories and adapter count() list expired memories. These are person-facing review and management or measurement paths, consistent with D-063 point 4; not documented as such.
4. test_the_test_has_teeth only checks the harness (it patches _visible with its own copy). The real teeth come from the other tests, shown by the mutations above.
Decision: user_initiated=True returning expired memories is consistent with D-063 point 4; reading "never returned" as normal retrieval is fair.
