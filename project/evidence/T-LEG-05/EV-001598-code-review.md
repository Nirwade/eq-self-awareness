# Code review T-LEG-05, current tree with the T-S2-03 changes: OK, 0 serious

src/eq_memory adds the audit chain (migration 0006) and anchor, and transactions now take the write lock at the start
(which fixed a lock error found in review). This task's tests pass (261 passed with the related files); the change to
tests/test_retrieval.py only removes the v6 parts when building an old file. Databases are now v6.
