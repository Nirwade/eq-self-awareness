# T-S1-10 code review v1 (reviewer, 2026-12-08)

Scope: src/eq_core/diagnostics.py, tests/test_diagnostics.py (63 pass), docs/design/18_DIAGNOSTICS.md, pyproject eq-diag entry. ruff clean. Invented data only; scratch dirs only.

Attacks run and result
- Canary through exception message, chained cause, __notes__, diag_code as property / non-string / class attribute with canary: only error class + salted hash8 stored; non-string and bad-shape codes become <redacted>. No canary in frames (stdin file hashed to <path:hash>).
- Canary in module, step, status, kind: <redacted>. File bytes scanned after close: no -journal / -wal left; secure_delete in effect.
- export_to: symlink target refused (O_EXCL, FileExistsError, target untouched), new file mode 0600.
- Purge: NULL ts_ms impossible (NOT NULL constraint). Retention logic works.
- No network use found.

Findings (all NON-serious, 0 serious)
1. --db on a foreign SQLite file: opening it creates our tables and a salt in it, deletes old rows from any table named tasks/failures/timings/resources/versions/models (probed: 2 rows of a foreign "tasks" table deleted), raises an uncaught OperationalError on an incompatible same-named table, and chmods its parent folder to 0700 (a bare file name chmods the current directory). Needs a deliberately wrong --db, CLI only. Fix: refuse files without our meta marker, chmod only a folder we created, catch sqlite3 errors in main.
2. Thread use: connection is check_same_thread=True, so every record_* call from a thread other than the opener is silently dropped (probed: 2 dropped) and summary() raises ProgrammingError. Not documented. Matters when the recorder is wired into a threaded server. Fix: check_same_thread=False plus a lock, or document single-thread use.
3. Shape-only ids: task_id and version/model names accept short free text with hyphens (task_id "CANARY-Zq9-private-note" with a digit was stored and found in the file bytes). The doc says "opaque id"; section 5 only warns about module words. The canary test passes because its planted string does not fit that shape. Fix: tighten _ID to the real task-id pattern; add the id/name case to "Not covered".
4. export --out into a missing directory ends in a raw FileNotFoundError traceback. Cosmetic.
5. Default path is relative to the current directory; running eq-diag elsewhere shows "no diagnostics" or creates a second store.

Other tasks: T-S1-01 review is stale (src/eq_core gained diagnostics.py). T-S0-01 and T-S0-04 have pytest inputs covering src/ and pyproject.toml, so their test coverage is stale and they show unverified until rechecked (not a review problem). No other completed task shows a stale review or visual record.

Verdict: pass, 0 serious.
