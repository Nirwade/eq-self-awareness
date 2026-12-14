# Code review T-S2-02 (independent reviewer; did not implement or write tests): OK, 0 serious

Checks confirmed: pytest tests/test_integrity.py (covers all three criteria, no skips; 25 pass now) and ruff check on
src/eq_memory and the test file (clean). No .py or .sql file under src/eq_memory, nor the integrity or migration tests,
is newer than the last review of the tree (EV-001574; 230 related tests passed then).

Probes on temporary directories (earlier rounds): real v1-v4 files with and without orphan rows upgrade to v5 with no
rows lost, orphans quarantined, foreign_key_check clean; delete, re-embed, backup wiping and restore work and nothing
deleted comes back. Namespace-row and memory-row bypasses (REPLACE, upsert, delete/reinsert, rename) are refused.

Earlier blocking items are resolved: the bypasses are closed, and what file 08 sections 1 and 2 ask that is not built is
recorded at the end of file 08 with owners (tables not yet created, repository layer, restricted default, quarantine
inventory) or decided (D-093, one file per memory area). Criterion 3 is met with those stated exceptions.

Minor, open: a raw connection with recursive_triggers off can still remove the namespace row through row-id SQL; the
isolation test proves only the reads by id (its embedding and idempotency lines would not catch a leak); the SQL-location
test matches only uppercase statements after a quote; quarantining an orphan evidence link does not recount the belief.
