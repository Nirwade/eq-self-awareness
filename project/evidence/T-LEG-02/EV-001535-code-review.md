# Code review T-LEG-02, second re-check after the T-S2-01 fixes: OK, 0 serious for this task

Reviewed the current diff of sqlite_store.py, cli.py and the migrations package. This task's tests pass (run with the
other memory tests and test_migrations.py: 195 passed). Record, retrieval, ranking and lifecycle behaviour in the live
database is unchanged on the normal path.

New side effects: open() takes a shared lock file and keeps its descriptor until close(); delete wipes backups after
COMMIT, and if that step raises (for example an unremovable backup) delete reports failure although it happened and a
turbovec search in the same process can raise KeyError. That and the other open findings are in the new backup code and
are recorded as not passed under T-S2-01.
