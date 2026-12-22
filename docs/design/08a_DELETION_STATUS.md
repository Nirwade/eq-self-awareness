# Deletion: what T-S2-09 built (status note for file 08 sections 7, 9 and 10)

Date: 2026-12-19. Code: `src/eq_memory/delete.py`, migration `0009_deletion_journal.sql`, store methods in
`sqlite_store.py`, backup and restore changes in `migrations/__init__.py`. Tests: `tests/test_deletion.py`.

## What exists
- **The order of a deletion** (`Deletion.delete`): one transaction writes the journal row, removes the words and old
  versions, removes the vector, takes away the evidence and (only if asked) forgets claims that rest on nothing else.
  Then each **layer** runs (the search index file, the backups), each safe to repeat, the journal step moving after
  each. Then the **sweep**. Only a clean sweep ends as `done`.
- **Recovery** (`Deletion.recover()`): finishes every journal row still `started`, from the recorded step. `MemorySearch.open` calls it, so a stopped deletion is finished at the next start; if that fails (disk full) the memory still opens, a warning is logged and the row is tried again next time. Tests stop
  the program after the database step and after every layer, restart, and check that recovery finishes, that the
  sweep is clean, that nothing returns the content at any moment after the database step, and that a second recovery
  does nothing.
- **Layer registry** (`Deletion.register(Layer)`): a cache, a summary table or a manifest adds its layer here; the
  tables do not exist yet (T-S5, T-S2-11), so only the index file and the backups are registered today.
- **Sweep**: salted hashes of every run of three words of the deleted text (and its old versions) are stored in the
  journal while the deletion runs, are emptied when it ends, and are looked for in the database file, its journal
  file and every backup. `MemorySearch.delete` now goes through all of this.
- **Claims that rest only on the deleted memory** are listed in the result. They are kept by default (a derived fact
  outlives its source). With `forget_claims=True` their words are replaced by the marker `forgotten` (the id,
  evidence ids and history stay; an active claim becomes `retracted`), in the live file and, by the same rule, in
  every backup and in a restored file. A claim with any other evidence (another memory or a conversation turn) is
  never forgotten by this. The database refuses to un-forget or change a forgotten claim.
- A conversation turn's deletion never touches a claim (tested in T-S2-07).
- One fix found on the way: searching while a deletion was half done (the vector removed from the database but not
  yet from the index file) raised an error; it now scores such a slot zero and drops it.

## Decisions to confirm [DECISION]
- **Keep or forget is the caller's choice, default keep.** The system does not yet ask the person; whoever builds the
  screen must ask once when `claims_resting_only_on_it` is not empty.
- **`needs_review` is a final state.** If the sweep still finds the words after every layer, the journal ends as
  `needs_review` with the places named, for a person to look at. It can be a kept claim, or another memory that
  legitimately says the same words. Nothing retries it.

## Stated limits (what this does not prove)
- The sweep reads files as text and looks for three-word runs; text split by a different encoding, paraphrases, and
  anything outside the database file, its journal file and the backups (exports, caches, Time Machine, swap, model
  weights) are not seen. File 08 section 10 still applies: the wording to the person is G1 to G3, never "erased".
- Text of fewer than three words, and text without spaces (Chinese, Japanese, emoji only), has no fingerprint, so the sweep is "not run" for it; the deletion itself still happens and the result says so.
- The database uses the rollback journal, not WAL, so there is no WAL checkpoint step; `secure_delete` is on.
- The sweep reads whole files per deletion: fine for a personal file, slow for very large ones or bulk purges.
- Exports, temporary files, caches, the diagnostics database and logs (file 08 section 9) belong to T-S2-10, which
  must add their layers and its own sweep locations. Deleting a memory does not erase the turns that mention it.
- The audit row for a deletion does not name forgotten claims; the journal row (`forgot_claims`) and each claim's
  `retracted` history row record it.
- Wiping a backup takes the claim guard triggers off for one change and puts them back inside one transaction, so a stop in the middle undoes the whole wipe (tested with a killed process); a retry finishes it. A backup already damaged this way before this fix would not be healed.
- A journal file that vanishes while the sweep reads it (another connection finished) is treated as "nothing there".
- A restored file does not have the journal rows written after its backup; the deletions are re-applied by content.
