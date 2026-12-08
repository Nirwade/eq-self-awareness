# T-S1-10 re-review v2 (reviewer, 2026-12-08)
Re-probed the five fixes. 72 diagnostics tests pass, ruff clean.
1. Foreign DB: a foreign SQLite file, a text file and a directory passed to --db are refused (rc 1, one-line message); file hash unchanged, parent folder mode unchanged, mode of the text file unchanged. An empty file is accepted as new. Only a folder the code created is chmod'ed.
2. Threads: 8 threads x 200 iterations of record_task, record_failure and summary: 0 errors, dropped 0, 1600 task rows.
3. Ids: T-S1-10, X-24, T-LEG-08, T-A-006, T-S7-R1 kept; "CANARY-Zq9-private-note" and "JOHN-SMITH-1" redacted. Residual (non-serious): a short capital word with a number, such as DANA-1 or A-1234, still fits the shape. Same documented caller-discipline limit.
4. Export into a missing folder: "not written: FileNotFoundError", exit 1.
5. Default path: project-root based from any cwd (checked from /); EQ_DIAG_DB overrides.
Old-format stores without the marker would now be refused; none exist (nothing calls the recorder yet).
Serious findings: 0. Verdict pass.
