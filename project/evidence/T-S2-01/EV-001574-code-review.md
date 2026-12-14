# Code review T-S2-01, current tree with the T-S2-02 changes (independent reviewer): OK, 0 serious

T-S2-02 changes under src/eq_memory: a connect() factory (foreign keys and recursive triggers on) used for every open;
migration 0005; quarantine rows count as kept in the row-count rule; a repeated failed upgrade keeps one backup.
None of the five criteria stops holding. Probes on temporary directories with real v1-v4 files (with and without orphan
rows): upgrade to v5 with no rows lost, backup made first, delete wipes it, every backup restores without bringing the
deleted memory back; v5 backups are wiped (not removed) and restore; damaged-file restores, wipe-after-crash, locked
backups and concurrent openers behave as before. 230 tests in the 10 related files pass, ruff clean.

Notes, not serious: one backup is made per upgrade run, before all pending migrations (which share one transaction), not
one per numbered file. _drop_if_repeat discards the new backup when an older one has the same version even if contents
differ; the rolled-back live file is still there (from the code). Limits of EV-001539 still stand.
