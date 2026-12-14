# Code review T-LEG-02 (record store) re-check after T-S2-01 changes: OK, 0 serious for this task

Reviewed the diff of sqlite_store.py and cli.py and the new migrations package. This task's tests pass (ran with the
other memory tests and test_migrations.py: 183 passed). Real v1 and v2 files from commits 10bf403 and e1476c3 upgrade
to v4 with all records. Record, retrieval, ranking and lifecycle logic is unchanged in normal single-process use.

Behaviour changes to know: databases are now schema v4 (per-record schema_version stays 3; older programs refuse v4);
open() can write and delete backups; delete also removes all backups, and would fail if a backup could not be removed.
The serious findings on restore and upgrade recovery (lock treated as damage; stale vector index after restoring over
a damaged file, which affects search) are in the new feature and are recorded under T-S2-01, not passed here.
