T-S2-05 re-check. Only tests/test_expiry_read_time.py changed; src diff empty. 15 tests pass, ruff clean.
Mutation "filter after the top 100" now fails the many-expired test on both backends (2 failed). Removing the PAST check still fails 11 of 15.
Docstring now lists the deliberate exceptions (user_initiated, cleanup_candidates, recall, list_memories, stored_memories, count). Should-fix items 1, 3, 4 closed; item 2 (recall) recorded as a stated limit.
