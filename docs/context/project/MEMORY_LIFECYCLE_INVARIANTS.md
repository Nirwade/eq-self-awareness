# Memory lifecycle: invariants and read-only audit

Status: DRAFT for Shashi's review, 2026-10-26. Nothing in the code was changed to write this.
Method: I read `service.py`, `retrieval.py`, `sqlite_store.py`, `eq_ui/app.py` and `eq_eval/conditions.py`.
I did not run new tests for it. "Code-read" means I saw the code do it, not that a test proves it.

## Why this exists

The 27/27 result uses a writer that is handed the correct operations. It shows that retrieval
works on 84 probes. It does not show that memory is reliable. Before anything else, we say exactly
what must always be true, then check each path against it.

## The invariants

| # | Rule | Status (2026-10-30, after the lifecycle work) | Evidence |
|---|------|--------|-------------------|
| I1 | A deleted memory is never returned by search, list or recall. | [VERIFIED] | `test_lifecycle_store.py`, `test_retrieval.py`, both backends |
| I2 | Deleted content is gone from stored data. | [VERIFIED] for the database, index files and audit | Fixed reason list (a free-text reason is refused); `content_key` and idempotency fingerprints scrubbed; byte scan of every file in the user folder finds no secret. Still open: the chat window keeps its own transcript until "New chat" |
| I3 | A superseded value is never returned as current. | [VERIFIED] for updates | Search after a correction returns only the new value. Choosing which memory a correction refers to is the write path, not built |
| I4 | An expired memory is never returned. | [VERIFIED] | Boundary tests at the exact expiry moment; future memories found and labelled; purge with grace period |
| I5 | Archived, don't-raise and restricted memories are hidden unless the user asks. | [VERIFIED] earlier (MVP-3 tests) | unchanged |
| I6 | The vector index never disagrees with the database in a harmful way. | [VERIFIED] for the simulated crashes | A version number lives in the database and in a file beside the index; a mismatch rebuilds. Two crash tests fail without the fix. Real power-loss and disk-full cases are not tested |
| I7 | A restart keeps the exact state. | [VERIFIED] for memories, versions, deletes, time windows and idempotency keys | `test_restart_keeps_state_and_idempotency`, both backends. Chat window and scripted replay were not restarted |
| I8 | A repeated or retried operation does not create a duplicate. | [VERIFIED] for memory add, update and delete | Same key returns the first result; identical text is not stored twice; a key reused for a different request is refused; a retried add after a delete does not bring the memory back |
| I9 | The writer turns natural wording into the right operation. | [NOT BUILT] | The write path (M2) |

## What the audit does and does not claim

- It shows two real gaps (I4, I8) and two weak areas (I2, I6).
- It does not show the system is safe. Tests for each row are the next step.
- Brain-inspired features (consolidation, summaries, reconsolidation) are out of scope until this table is green.

## Proposed tests (not written yet; for your approval)

One test per invariant, run through every retrieval path (search, list, UI chat, scripted replay):

- I1/I2: add, delete, then scan the SQLite file bytes and the index file for the deleted text.
- I3: update, then confirm search returns only the new value and the versions table is not searched.
- I4: add with `expires_at` in the past (clock injected), confirm it is never returned; also just before and just after expiry.
- I6: simulate a crash between commit and index save (raise inside), reopen, confirm no deleted or stale hit.
- I7: write state, close, reopen, compare record by record.
- I8: decide the rule first (see decisions below), then test it.

## Decisions (Shashi, 2026-10-30)

1. **I4, time lifecycle [DECISION]:** memories are classed as past, present or future from the current time and `expires_at`. Expired (past) memories are hidden at read time, in every retrieval path, and purged later. `expires_at` is evaluated in one shared place. Open detail: an upcoming event needs a start time as well as an end, which the schema does not have yet (only `expires_at`).
2. **I8, idempotency [DECISION]:** a general design principle, not only for memory creation. An operation carries a unique idempotency key, so a retry does nothing new. Applies to memory create and update, ingestion and pipeline reruns, and batch inference and training reruns with fixed parameters. Identical facts do not create duplicates; similar facts with different meanings stay separate. Open detail: "identical" means the same normalised text, never an embedding-similarity cutoff.
3. **I2, delete audit reasons [DECISION]:** a fixed list (`user_requested`, `outdated`, `incorrect`, and others to be agreed). The audit never stores the forgotten fact or any content.

## Built on 2026-10-30 (schema v3) and choices to confirm

Built: `start_time`; `time_state()` (past, present, future) in one place (`lifecycle.py`); expired memories hidden in every search, purge with a grace period; `DeleteReason` (`user_requested`, `outdated`, `incorrect`, `expired`); idempotency keys for add, update and delete; identical-content detection; index version stamp for crash recovery; migration of existing databases (v1 and v2 tested).

Choices I made that you may want to change [ASSUMPTION]:
1. **"Identical"** means the same text after case, spacing and trailing punctuation are ignored, **and** the same kind, start time and expiry. "My dog is called Luna" and "My dog's name is Luna" stay separate.
2. **Updating a memory to say exactly what another memory already says is refused** (it would create a duplicate). The caller must delete one or choose a different text.
3. **A person asking for it (`user_initiated`) can see expired memories**; normal retrieval cannot.
4. **After a delete, its idempotency keys are kept but scrubbed**, so a retried "add" cannot resurrect a forgotten memory.
5. **The reason list is only four items**; I added `expired` for the purge. Agree the final list.
6. **Update reasons are still free text** (they sit in the versions table, which a delete purges, and in the audit). Only delete reasons were restricted, as decided.
7. **A retried delete with no key still reports "not found"**; with a key it returns the first result.
8. **Repeating a fact does not count as a use**, so it does not raise its ranking. Possible later.
9. **The chat window's memory list shows all live memories**, including expired ones, because it is a management view.
