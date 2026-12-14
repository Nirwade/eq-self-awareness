# Code review T-S2-01 (independent reviewer): NOT OK, 3 serious

Probes ran on temporary directories only; nothing under data/ was touched. The 9 related test files pass (183 tests).
The five acceptance criteria work on the plain path, including upgrades of real v1 and v2 files built from commits
10bf403 and e1476c3, and 40 concurrent opens of a v3 file.

## Serious
S1. upgrade() can overwrite a healthy live database. `_healthy_file` returns False for any sqlite3 error, including
"database is locked". After COMMIT (and in the except path) that leads to `_put_back` -> `restore`, replacing the live
file with the pre-upgrade backup. Reproduce: make a v3 file; wrap `_healthy_file` so that, before the post-commit check
on the live file, a second connection commits a meta row and then holds BEGIN EXCLUSIVE; call upgrade(). After about
10 s: "upgraded database failed its checks; the backup was restored", version back to 3, the other process's committed
row gone from the live file (it is only in a -v0 raw copy). Fix: restore only on a real integrity failure; treat
busy, I/O and permission errors as "cannot check", leave the file alone and report.
S2. restore() does not detect a database in use and treats a locked one as damaged. Reproduce: connection W does
BEGIN EXCLUSIVE and an UPDATE; call restore(). It succeeds, raw-copies the main file (without its journal) as -v0,
unlinks W's live rollback journal and replaces the file; W then gets "disk I/O error". A raw copy taken mid-commit can
be inconsistent (from the code, not reproduced). "Close EQ first" is only help text; the eq_ui instance lock
(.eq-chat.lock) is not taken by the CLI. Fix: take that lock and an exclusive SQLite lock first, refuse if busy.
S3. Search crashes after restoring over a damaged or missing database. index_version becomes backup+1, which equals
the stale .tvim.ver stamp after one later add, so the old index is trusted. Reproduce (backend turbovec): add A;
make_backup; add B; close; overwrite personal.db with junk; restore; open; search "beta secret" -> KeyError: 2.
Persists across restarts until `rebuild`. The docstring/test claim that restore forces an index rebuild is false in
this case (the tests only cover a readable live file and never search). Fix: restore() removes .tvim and .tvim.ver.

## Should fix
F1. A crash during restore leaves personal.db.restoring, a full plaintext copy. Nothing purges it, and it survives a
memory delete (reproduced: os._exit at os.replace, then delete; the deleted text is still in the file). Spec 08 s8/s9.
F2. purge_versions removes all backups inside the delete transaction. If delete_embedding (or audit) then raises, the
memory stays and every backup is gone. Purge after COMMIT. It also removes the "saved" copy of a restore on any
unrelated delete, although that may be the only copy of memories added after the backup; spec 08 s8 item 7 says to
apply the deletion to the backup within the window.
F3. open() purges backups older than 7 days without checking the live file. Reproduced: corrupt the audit_log root
page; the database still opens, is unhealthy, and the old good backup is deleted.
F4. "Kept at most BACKUP_DAYS days" is not true: purge runs only on open (never for an idle or long-running app).
F5. restore accepts a backup with schema_version 99; the program then cannot open the database. Refuse > latest_version.
F6. CLI catches only ValueError: a locked database or missing folder gives a traceback (OperationalError, OSError).
F7. "Nothing is thrown away": for a damaged file the hot journal is deleted, not saved with it.

## Minor
restore(db, db.with_name(db.name + ".restoring")) unlinks the source it was asked to restore. No fsync before
os.replace. Spec says BEGIN EXCLUSIVE and a "full invariant suite" drill; code uses IMMEDIATE (adequate) and the drill
checks integrity and orphan embeddings only. No test covers v1/v2 upgrade backups.
