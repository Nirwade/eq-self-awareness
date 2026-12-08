# 18. Local technical diagnostics (T-S1-10)

Status: written by Claude; checked by `tests/test_diagnostics.py`. Code: `src/eq_core/diagnostics.py`, command `eq-diag`. Policy source: file 10 section 9 (D-078).

## 1. What it does
One local SQLite file (default `data/diagnostics.noindex/diagnostics.db`; the `.noindex` name keeps Spotlight out). Folder 0700 (only a folder this code created is changed), file 0600, no journal or WAL file left behind, deleted rows are zeroed (`secure_delete`).

| Table | Typed fields |
|---|---|
| failures | time, module, step, error class, scrubbed message, optional code from our own errors, frames (file, function, line) |
| tasks | task id (must look like `T-S1-10`, `X-24`), status (ok, failed, retried, escalated), attempt, error code |
| timings | module, kind (module or model_call), duration ms, tokens in and out (counts) |
| resources | process memory MB, free disk MB, loaded-model size MB |
| versions | Python, OS, machine, lock-file hash, git commit, key packages, model server version |
| models | model name and digest |

## 2. How content is kept out
1. Every column has a type: a number in a range, an enum, a short opaque id with a digit, a lower-case code word, a version, a hex digest or a code location. A value without that shape is stored as `<redacted>` (numbers as nothing). There is no free-text column.
2. Exception messages are kept only if they are one of eight known harmless messages (for example "database is locked", "timeout"). Anything else becomes `Class:hash8`, a hash salted per store: "the same error again" is visible, the text is not.
3. Stack frames are built from the traceback without local variables or source lines. Files under `src/` or `site-packages/` show the part after that folder; any other file is replaced by `<path:hash8>`.
4. Our own errors may carry `diag_code` (a short code word); nothing else from them is read.
5. A file that is not our store (no marker row in its `meta` table, or not a database) is refused and never written to or changed; `eq-diag --db` on one says so and exits.
6. The store may be used from several threads (one lock around the connection).
7. Recording never raises into the program; a failure to record is counted in `dropped`.
8. No network: the module imports no network library and a test replaces the socket functions with traps while every operation runs.

## 3. Retention and reading
Rows older than 30 days (setting 1 to 365) are deleted when the store opens and on `purge()`.
- `eq-diag summary`: failures by module with counts and last error class, timings, task counts, versions, models.
- `eq-diag show <id>`: one failure with its frames.
- The default store sits in the project's `data/` folder wherever `eq-diag` runs; `EQ_DIAG_DB` or `--db` overrides it.
- `eq-diag export`: prints the whole bundle and says nothing was written. `--out FILE` writes it after showing it, to a new file only (never over an existing one), mode 0600.

## 4. Verified how
Unit and component tests, including the **canary test**: a unique string is planted in exception messages and arguments, a chained exception, a local variable, a file name, module, step, task id, error code, version names and values, model name and digest. The raw bytes of the store folder, the export, the summary and the failure list must not contain it (or its lower-case or hex forms). A second test shows a deleted row's text is gone from the file bytes.

## 5. Not covered
- Caller discipline: typed means shape, not meaning. A lower-case word has the shape of a module name (`module="dana"` would be stored), and a model name, package name or version string of up to 60 characters without spaces is kept as given. Task ids are strict (`T-S1-10` style); hyphenated notes are refused. Callers pass constants (the same limit as the log policy in file 16). A test documents it.
- The salted message hash sits in the same file, so someone with the file could guess a short message and confirm it.
- Only the top exception is recorded; a chained cause is not.
- Time Machine exclusion needs an extended attribute that Python cannot set without running another program; the installer or setup step must do it. Not built yet.
- Nothing yet calls the recorder: wiring it into the modules and the model client comes with those tasks.
- `data/` is git-ignored; the scan and the guard never read it.
