# Memory lifecycle: invariants and read-only audit

Status: DRAFT for Shashi's review, 2026-10-26. Nothing in the code was changed to write this.
Method: I read `service.py`, `retrieval.py`, `sqlite_store.py`, `eq_ui/app.py` and `eq_eval/conditions.py`.
I did not run new tests for it. "Code-read" means I saw the code do it, not that a test proves it.

## Why this exists

The 27/27 result uses a writer that is handed the correct operations. It shows that retrieval
works on 84 probes. It does not show that memory is reliable. Before anything else, we say exactly
what must always be true, then check each path against it.

## The invariants

| # | Rule | Status | Evidence and gaps |
|---|------|--------|-------------------|
| I1 | A deleted memory is never returned by search, list or recall. | [CODE-READ] holds | `_visible()` rejects `DELETED`; `_live()` raises `NotFound`; embedding row deleted. Existing tests cover delete, but I did not check that every retrieval path has one. |
| I2 | Deleted content is gone from stored data. | [PARTLY VERIFIED] | Content set to empty, old versions purged, `secure_delete` on, embedding row removed. **Not covered:** the audit `reason` text is free text and could hold the fact; the vector index file after a crash; the SQLite WAL file; the chat window's own history (the browser keeps the transcript until New chat). |
| I3 | A superseded value is never returned as current. | [CODE-READ] holds for updates | `update_content` replaces the content in place; old text lives only in the versions table, which search never reads. **Gap:** this needs the system to know *which* memory a correction refers to. That is the write path, which is not built. |
| I4 | An expired memory is never returned. | **[NOT ENFORCED]** | `expires_at` and `lifetime` are stored, but no retrieval code reads `expires_at`. An expired fact would still be returned. |
| I5 | Archived, don't-raise and restricted memories are hidden unless the user asks. | [CODE-READ] holds | Same `_visible()` filter. |
| I6 | The vector index never disagrees with the database in a harmful way. | [PARTLY VERIFIED] | SQLite is the truth, and every hit is looked up in SQLite and filtered, so a stale index entry for a deleted memory is dropped (a safe design). Weak spots: DB commit and index save are separate steps, so a crash leaves a missing or stale vector (wrong ranking, not a leak). Startup compares only the **count** of vectors, so a same-count mismatch goes unnoticed. |
| I7 | A restart keeps the exact state. | [NOT VERIFIED] | SQLite is persistent, but no test restarts the chat window or the scripted path and compares. |
| I8 | A repeated or retried operation does not create a duplicate. | **[NOT ENFORCED]** | `add_memory` has no idempotency key; adding the same fact twice stores two memories. |
| I9 | The writer turns natural wording into the right operation. | [NOT BUILT] | Not an invariant of the store; this is the extraction problem and is measured separately. |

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
