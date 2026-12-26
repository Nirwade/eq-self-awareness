# Database integrity review (revision to file 03)

**Where this file and `03_DATA_AND_SCHEMAS.md` disagree, this file wins.** File 03 gave the shape of the data; this file fixes how it is protected. Sections are referenced by task id (T-S2-02, T-S2-03, T-S2-04, T-S2-09, T-S2-10, T-S2-01).

Findings from reviewing file 03 and the existing schema (v3):
- Existing tables use plain text ids with no foreign keys (`memory_versions.memory_id`, `evidence_links.belief_id` and `evidence_id`, `memory_uses.memory_id`). New tables mixed real references and plain text.
- `ns` was a column, not a rule: nothing stopped an edge in one namespace pointing at a node in another.
- Graph edges had no constraint on `src` and `dst`.
- Deletion was described as an ordered pass, not as a crash-safe procedure.
- "Append-only" audit had no mechanism.
- Turn text retention and erasure were not decided.
- Backups, exports, temp files and caches were not in the deletion design.
- Migrations had no backup or restore procedure.

## 1. Reference rules (foreign keys)
1. `PRAGMA foreign_keys = ON` on **every** connection (a connection factory sets it; a test fails if any code opens a raw connection).
2. A reference to another row in the same database **must** be a real foreign key. No plain-text ids for relations.
3. **Exceptions, each named and justified:**
   - `audit_log.memory_id` is deliberately **not** a foreign key: audit rows must survive deletion and hold no content.
   - `edge_events.edge_id` and `deletion_journal.memory_id` are real keys, because their targets are tombstoned, never removed.
4. **Memories, claims, nodes and edges are never hard-deleted.** Deletion makes a **tombstone**: content removed, id and status kept. This keeps every foreign key valid and every audit row meaningful. (The existing store already does this: "deletion leaves an audit entry, not the content".)
5. **Delete actions:** default `ON DELETE RESTRICT`. `CASCADE` only for rows wholly owned by a parent (for example `claim_evidence` rows of a claim). Because parents are tombstoned, cascades are rarely triggered; they exist for test cleanup.
6. **Polymorphic references are not allowed.** `claim_evidence.evidence_id` pointed at either a turn or a memory. Replace with two nullable foreign-key columns plus `CHECK ((turn_id IS NULL) <> (memory_id IS NULL))`. Same for `edge_events.evidence_id` and `outcomes_objective.evidence_id`.
7. **Existing tables get foreign keys by table rebuild** (SQLite cannot add them in place), inside migration v4 with the backup of section 8. Before rebuilding, `PRAGMA foreign_key_check` runs; orphan rows (if any) move to `quarantine_<table>` for review, never silently dropped.

## 2. Namespace isolation
A column is not isolation. Four layers, all required:
1. **Physical:** one SQLite file **per user** (namespace = user). Users cannot see each other even through a bug. Inside a file, `memory_space` separates areas (personal, project, agent).
2. **Composite keys:** every table inside a file has `ns` (the memory space) and its keys are `(ns, id)`. Child references include `ns`:
   `FOREIGN KEY (ns, src) REFERENCES graph_nodes (ns, node_id)`; same for `dst`, claims, claim evidence, recommendations, outcomes. A cross-space edge is then **impossible by constraint**, not by convention.
3. **Repository layer:** all SQL lives in repository classes whose methods require `ns` as a parameter; no SQL outside `*/repo.py`. A test scans the source for `SELECT|INSERT|UPDATE|DELETE` outside repositories and fails.
4. **Isolation tests:** a generic test creates two spaces with identical labels and ids, calls every public repository method, and asserts nothing crosses. New repository methods are picked up automatically (the test enumerates them).
Restricted memories (other people's details) carry `restricted = 1` and are excluded by repository defaults, not by caller discipline.

## 3. Table-by-table decisions (new and changed tables)
| Table | Key | Foreign keys | Checks and notes |
|---|---|---|---|
| `turns` | `(ns, turn_id)` | none | `retention` in (`keep`,`redacted`,`erased`,`expired`); `text` empty when erased or expired; `erased_reason` in (`user`,`retention`,`conversation_deleted`); see section 6 |
| `settings` (new) | `(ns, key)` | none | holds `conversation_text_retention_days` and other user settings; value validated against allowed ranges |
| `pinned_conversations` (new) | `(ns, conv_id)` | none | conversations the person chose to keep beyond the retention period |
| `affect_estimates` | `(ns, est_id)` | `(ns, turn_id)` to turns | `json_valid(probs_json)`; probabilities sum to 1 within 1e-6 (checked in repository, tested); band and source enums |
| `person_claims` | `(ns, claim_id)` | `(ns, supersedes)` to person_claims | alpha, beta > 0; layer enum; a claim with `layer='stable'` requires `user_confirmed = 1` (CHECK) |
| `claim_evidence` | `(ns, claim_id, turn_id or memory_id)` | to claims, turns, memories | exactly-one-of check; `day` not null; independence flag (section 9 of file 09) |
| `recommendations` | `(ns, rec_id)` | `(ns, turn_id)` | status enum; `expected_value` between 0 and 1; `expires_at` not null |
| `action_taken`, `feedback_subjective`, `outcomes_objective`, `learning_signals` | by `rec_id` | `(ns, rec_id)` to recommendations | rating 1 to 5 or NULL; result enum includes `unknown`; one learning signal per (rec, outcome version) |
| `outcome_versions` (new) | `(ns, outcome_id, version)` | to outcomes | allows correction without losing the old record (file 09 section 4) |
| `action_values` | `(ns, context_key, action_type)` | none | values between 0 and 1; counts >= 0 |
| `graph_nodes` | `(ns, node_id)` | `(ns, memory_id)` to memories (nullable) | type enum; `label_norm` indexed |
| `node_aliases` | `(ns, node_id, alias_norm)` | to nodes | |
| `graph_edges` | `(ns, edge_id)` | `(ns, src)` and `(ns, dst)` to graph_nodes | weight in [0,1]; `src <> dst`; `valid_to IS NULL OR valid_to >= valid_from`; `origin` in (`user_stated`,`observed`,`ai_hypothesis`) (new column, section 9 of file 09) |
| `edge_evidence` (new) | `(ns, edge_id, unit_id)` | to edges, turns or memories | the **independence ledger**: one row per independent evidence unit |
| `edge_events` | append-only | `(ns, edge_id)` | audit-protected (section 5) |
| `consent`, `permissions` | `(ns, scope)` / `(ns, app, action)` | none | level enum; `confirm_required` default 1; **every action is its own row; no row is created by connecting an app; rows start at `none`; `ai_share:<service>` rows are separate from read rows** (file 10 section 2c) |
| `crisis_resources`, `crisis_resource_checks`, `crisis_source_allowlist` | see file 13 section 4 | checks to resources | verification and status enums; contact and name are parsed fields, never free model text; no page text stored |
| `connector_calls` | `(ns, call_id)` | none | args stored as hash only |
| `checkpoints` | `(ns, conv_id, step)` | none | `json_valid(state_json)`; state never contains raw text of restricted memories |
| `conversation_summaries` | `(ns, conv_id, upto_turn)` | `(ns, upto_turn)` to turns | `stale` flag |
| `summary_items` (new) | `(ns, conv_id, upto_turn, item_no)` | `(ns, turn_id)` to turns | each summary item cites a turn (supports file 09 summary check) |
| `training_manifest` | `(ns, example_id)` | `(ns, source_memory_id)` | CHECK: `eligible = 1` requires `approved_by` and `approved_at` |
| `deletion_journal` (new) | `(ns, del_id)` | `(ns, memory_id)` | state and step columns; section 7 |
| `migrations_applied` (new) | `version` | none | script checksum, applied time, backup file name |
| `exports` (new) | `(ns, export_id)` | none | path, time, scope: so deletion can warn about copies (section 9) |

Mechanical rules for all new tables: `STRICT` tables where the SQLite version supports them (verify version in T-S2-01); integer millisecond times; `json_valid` checks on every JSON column; enums as CHECK lists generated from the Python enums by one script (so code and database cannot drift; a test compares them).

## 4. Indexes (from the queries the design needs)
`turns (ns, conv_id, ts)`; `person_claims (ns, key, status)`; `claim_evidence (ns, claim_id)`; `graph_nodes (ns, type, label_norm)`; `graph_edges (ns, src, status)` and `(ns, dst, status)`; `edge_evidence (ns, edge_id)`; `recommendations (ns, status, context_key, created_at)`; `outcomes_objective (ns, rec_id)`; `affect_estimates (ns, turn_id)`; `deletion_journal (ns, state)`. A test runs `EXPLAIN QUERY PLAN` on each repository query and fails on a full scan of a table expected to be large. Targets (start): graph retrieval under 50 ms at 100,000 edges; recommendation matching under 20 ms with 1,000 open recommendations.

## 5. Protecting the audit log from accidental change
1. **Triggers:** `BEFORE UPDATE` and `BEFORE DELETE` triggers on `audit_log` and `edge_events` call `RAISE(ABORT, 'append-only')`. A migration test confirms they exist; a normal test confirms an UPDATE fails.
2. **Hash chain:** each row stores `prev_hash` and `row_hash = SHA-256(prev_hash || canonical row)`. `eq-memory audit-verify` recomputes the chain and reports the first broken link.
3. **Anchor:** after each session the latest hash is written to a separate read-only file (mode 0444) outside the database. A truncated or rewritten log no longer matches the anchor.
4. **No content in audit rows.** Reasons come from fixed lists (D-065), so an audit row never leaks deleted text.
5. **Honest limit:** this guards against accidents and partial tampering. Someone who can rewrite the whole database file and the anchor can still forge history. The threat model (file 10) treats a local attacker with full file access as out of scope.

## 6. Turn text: limited retention, changeable (D-076)
**Policy:** raw conversation text is **not kept forever**. It is kept for a limited period that the person can change. Memories are separate and have their own lifecycle.

1. **Setting:** `conversation_text_retention_days`. The blueprint gives no number; the starting default is **90 days (confirmed by Shashi, D-076)**, allowed range 7 to 365 days, changeable at any time in `settings`.
2. **Expiry job:** runs at startup and once a day while idle. Every turn older than the setting (by its timestamp) in a conversation that is not pinned changes to `retention = 'expired'`: the text is emptied, `erased_at` and `erased_reason = 'retention'` are set. The row, id, role, timestamp and day stay, so every foreign key and the ordering still hold.
3. **Shortening the setting is irreversible**, so the interface first shows how many turns would be erased and asks for confirmation. Lengthening it never brings back text that already expired.
4. **Pinned conversations:** the person may pin a conversation to keep its text beyond the period. Pins are explicit, listed, and removable. They are the only exception; there is no "keep everything forever" default.
5. **Memories do not expire with their conversation.** A memory, person claim, graph node or edge, outcome record or summary is **not removed, weakened or re-scored** because its source turn text expired. Each keeps the turn id as provenance and gains the flag `source_text_expired`. The assistant may say "I recorded this on that date; the original wording has expired". Verification (file 09 section 6) uses the stored memory, never the original turn text, so it still works.
6. **What the write path must guarantee:** a memory's text is **self-contained** at creation (it makes sense without the original turn). A test checks that a memory still answers its question after its source turn text is erased.
7. **Independence ledger:** evidence units (file 09 section 8.3) keep counting after their turn text expires; the unit's id and day are what matter, not the words.
8. **User deletion is separate and still applies:** deleting a memory asks once whether to also erase the source turn text (default yes); deleting a conversation erases all its turn text immediately.
9. **Backups:** expired text can still exist in a migration backup until that backup is auto-deleted (at most 7 days after verification, section 8). This tail is stated, not hidden.
10. If a full-text search index is ever added, it follows this policy and the sweep.
Schema: `turns.retention`, `turns.erased_reason`, `settings`, `pinned_conversations` (section 3); evidence tables gain `source_text_expired` (derived from `turns.retention`, not stored twice).

**Status (T-S2-04):** built in `src/eq_memory/turns.py`, migration `0007_turns.sql` and the turn methods of `sqlite_store.py`. Tables `turns`, `settings` and `pinned_conversations` carry no `ns` column (one file per memory area, D-093).
- Built: the four states (keep, redacted, erased, expired), the setting with its 7 to 365 range (checked in code and by a database trigger), the expiry job (`TurnLog.open` runs it at startup if due; `run_expiry_if_due` runs it at most once a day), pins, and shortening only after the person confirms the count (`ConfirmationRequired`). The database refuses to delete or overwrite a turn, to change its id, conversation, role or time, and to bring erased text back. Audit rows hold ids and counts, never turn text.
- Tests show a memory, its versions and the evidence link of a belief stay the same and are still found after the source turn text expires; the flag `source_text_expired` is derived from the turn, not stored twice.
- **Not built, stated limits:** (a) nothing writes turns yet: the write path is T-S2-06, and the chat app does not store turns. (b) Claims and edges do not exist yet, so the "claim or edge still works" test is for T-S2-07 and T-S5-G3. (c) No screen for the setting or the confirmation yet; the idle timer that calls `run_expiry_if_due` once a day while EQ stays open is not wired. (d) Item 8 (deleting a memory asks whether to erase its source turn text) belongs to T-S2-09. (e) Migration backups are not cleaned of turn text: text that expired, was erased by hand or went with a deleted conversation can stay in a backup until the purge at the next open removes it (7 days after verification at most), and restoring an older backup brings the text back. The startup job erases expired turns again; turns erased by hand are not re-erased (T-S2-09). (f) The job trusts the computer clock: a clock set far ahead erases old text at startup with no check, and that cannot be undone. (g) The "daily" part is a once-a-day gate on `run_expiry_if_due`; the timer that calls it belongs to the task that wires the app (T-S2-06 or the UI task).

## 7. Deletion: transaction and crash recovery
**Principle:** do everything that lives in the database in one atomic transaction first; then do the things outside the database, each idempotent and recorded, and be able to resume after a crash at any step.

Procedure for `delete(memory_id, reason)`:
1. `BEGIN IMMEDIATE`. Insert `deletion_journal(state='started', step=0)`.
2. In the same transaction: tombstone the memory (content removed, status `deleted`), scrub `memory_versions` content, deactivate evidence links, mark dependent claims and edge evidence as unsupported (apply the rule of section 9 of file 09: a claim or edge loses only this evidence), mark summaries citing it `stale`, mark the training manifest row `deleted` and set `retrain_needed` if it was used, queue turn-text erasure per section 6, write the audit row. `COMMIT`. After this commit, every SQLite-resident layer is consistent, or none changed.
3. Set journal `step = 1` and apply the non-database layers in order: vector index entry; cached summaries and caches (section 9); regenerate stale summaries; erase queued turn text. After each, update the journal step.
4. Run the **sweep** (fingerprints of the deleted text across all locations the policy lists). Only if it passes is the journal set to `done`.
5. **Recovery:** on every start, `recover()` reads journal rows whose state is not `done` and resumes from the recorded step. Every step is idempotent (removing something already removed is a no-op).
6. **Defence in depth:** retrieval joins index hits against the database and drops any id that is tombstoned. A crash between steps 2 and 3 therefore cannot surface deleted content.
7. **Durability settings:** WAL mode with `synchronous = FULL` for the deletion transaction; `PRAGMA secure_delete = ON`; after step 2, `wal_checkpoint(TRUNCATE)` so old pages do not linger in the WAL.
8. **Tests (X-06, T-S2-09):** inject a failure after every numbered step and after every layer in step 3; restart; assert recovery completes, the sweep passes, and no query returns the content at any point after step 2.

## 8. Migrations: backup and recovery
1. Before any migration: `PRAGMA integrity_check` and `foreign_key_check` must pass, or the migration refuses to run.
2. **Backup first:** SQLite online backup API to `backups/<version>-<timestamp>.db`, permissions 0600, same protection as the live database. Backup verified by opening it and running the integrity check.
3. Migration runs in one transaction (`BEGIN EXCLUSIVE`) using the rebuild pattern (create new table, copy, drop old, rename).
4. **Post-checks:** per-table row counts equal the pre-migration counts (plus expected changes), integrity and foreign-key checks pass, application invariants pass.
5. **Failure:** roll back; if the file is damaged, restore the verified backup; report and stop. No partial migration is ever left running.
6. **Migration scripts are immutable;** checksum stored in `migrations_applied`. Downgrade is not supported; the backup is the way back.
7. **Backups are personal data.** Rule: delete a migration backup 7 days after the migration is verified (start). A deletion request that arrives while a backup exists is applied to the backup too, or the backup is purged if its verification window is over.
8. **Restore drill:** T-S2-01 includes a test that restores a backup into a clean location and runs the full invariant suite.

## 9. Copies, exports, temporary files and caches (the deletion inventory)
Everything that can hold personal text or vectors, and what the system does about it:
| Location | Holds | Policy |
|---|---|---|
| Live database, WAL and shared-memory files | everything | tombstone, `secure_delete`, checkpoint (section 7) |
| Vector index files, embeddings table | vectors (can reveal meaning) | entry removed; index rebuilt from records on recovery; hits filtered against tombstones |
| Migration backups | full copy | section 8 item 7 |
| User exports (`eq-memory export`) | chosen content | every export is recorded in `exports`; deletion warns that exported files are outside system control and lists them |
| Temporary files | partial text | one dedicated temp directory inside the data folder; emptied at start and exit; no other temp location used (test) |
| Caches (summaries, prompt assemblies, retrieval caches) | derived text | all caches are keyed by memory id and cleared by the deletion registry |
| Model server (Ollama) | prompts held in memory; verify whether logs record prompts | verify logging behaviour in T-S1-08 and document; no prompt logging enabled |
| Application logs | must contain no private content | redaction policy of file 10, enforced by test |
| Diagnostics database | module names, error classes, scrubbed messages, frames, versions, timings | no content by construction (file 10 section 9); 30-day retention; covered by the canary test |
| Evaluation outputs (`experiments/runs`) | scenario conversations | **synthetic only**; real-data runs write to the private folder, never to tracked paths (test) |
| Training manifests, datasets, adapters | text and learned weights | manifest flags; adapters retrained without deleted data (T-S7-L4); weights cannot be proven free of memorised text, so only retraining counts |
| macOS Time Machine, Spotlight, swap, shell history, screenshots | possible copies | **not controlled by the system.** Mitigations: full-disk encryption (FileVault) on, data folder excluded from Time Machine and Spotlight, documented for the user |
| Git history | must never contain personal data | pre-commit and CI path guard (built); if data is ever committed, the history-rewrite procedure is documented |

### 9a. The policy as built (T-S2-10)
The table above was the design. This is what the code does now. Where they differ, this list is correct.
| Location | Covered by deletion | Checked by the sweep |
|---|---|---|
| Live database and its journal file (no WAL is used) | words, vector and evidence removed; forgotten claims blanked | rows and bytes |
| `person_claims`, `claim_evidence`, `claim_history` | evidence of the memory removed; claims forgotten only if asked | rows and bytes, live file and backups |
| Migration backups, a restore's leftover copy | same wipe as the live file; a leftover is removed at the next open | rows and bytes |
| Conversation text erased, expired or redacted | removed from the live file, then from every backup; a restore applies it again (found by X-06) | not part of a memory deletion's sweep |
| Ongoing activities read from the memory (T-S2-12) | a question still waiting on the person is always blanked; an activity that rests only on the memory is forgotten only if asked (with the claims), otherwise kept and reported; live file and backups | bytes, only for what is forgotten; rows are not checked. A question read from a conversation turn is not blanked when the turn is erased |
| Pending candidate claims and their evidence (T-S2-14) | the words of a guess left with no other source are always blanked, answered or not; ids and evidence rows stay; a guess from a conversation turn is not blanked when the turn is erased | rows, live file and backups; a guess's words are not part of the byte check |
| Lineage links and "origin unknown" marks (T-S2-15) | **kept**: which item was built from which, as ids, codes and times only, never words | database bytes, like the rest of the live file and backups |
| Vector index files | entry removed, file rewritten | bytes |
| Any other file in the data folder (safety state, egress log, stray temporary or cache files) | not changed | bytes |
| User exports | **not changed**; each export is recorded and the deletion result names the files that hold the memory | left out on purpose |
| Diagnostics file (outside the data folder) | holds no content by design | bytes, read only |
| Model server logs (`~/.ollama/logs`) | not changed; the server runs at log level INFO here, and the app sets no prompt log | bytes, read only |
| Temporary files | - | covered as files in the data folder |
| Caches | none exist yet; a new one must register a layer | - |
| Evaluation runs | synthetic data only | not swept |
| Training data and adapters | not built yet (T-S2-11, T-S7-L4) | not swept |
| Time Machine, Spotlight, swap, shell history, screenshots, Git | **not controlled** | not swept |

- [DECISION] A lineage link stays after a deletion on purpose. It shows that an item with that id existed and which message or item it was built from, never what it said. Backups hold the same links; restoring an older backup brings back that backup's links, and links the upgrade can still work out are built again. A link changes nothing by itself: removing what was built from a deleted source is T-S2-16, not built yet.
- [DECISION] Temporary files are written beside their target, inside the data folder, instead of in one dedicated temp directory. The memory database and the backup wipe sort in memory (`temp_store = MEMORY`); other SQLite files (diagnostics) are not set so.
- [DECISION] Export is a command (`eq-memory export`). The exported file belongs to the person; the program never edits or deletes it.
- [DECISION] The export record is a file beside the database (paths and memory ids, no memory text), not a table, so restoring an older backup cannot lose it.
- [DECISION] Other memory areas' databases are not swept: they may rightly hold the same words.
- [NOT DONE] The program does not exclude the data folder from Time Machine or Spotlight. That is the person's step (System Settings, or `tmutil addexclusion`).
- [LIMIT] The byte check looks for runs of six words, or the whole text when it has three to five. An excerpt of fewer than six words from a longer memory is not found, and the deletion can still end as clean. Runs that a kept memory also contains are skipped. Shorter text, and text without spaces, is checked in database rows only. Summaries, paraphrases and other encodings (for example UTF-16) are not found. An export recorded before a file was moved or copied cannot be followed.
- [FIXED 2026-12-25] Deleting a fact's or activity's memories one after another now counts: it "rests only on" a memory when it has no other live source (a conversation turn, erased or not, or a memory not deleted). Forgetting still happens only if the person asks, at the deletion that removes the last source.
- [FIXED 2026-12-25] Only a source that supports a fact keeps it. A memory or turn that only contradicts it does not, and deleting one that only contradicts it never forgets it.
- [LIMIT] Confidence still counts evidence from deleted memories until recounting is built (T-S2-16). Facts whose memories were all deleted before this fix are not cleaned up; none exist, since nothing in the app saves facts.
- [LIMIT] If the same words are also in a saved conversation turn or a kept claim, the sweep reports the database and the deletion ends as `needs_review`.

## 10. What the sweep can and cannot show
A fingerprint sweep (hashed n-grams of the deleted text) can show that the text is absent **from the places it searches**. It cannot prove absence from: copies made by the user, Time Machine or other backups, swap or SSD remnants, memorised weights in a trained model, other applications, or any external service. It can also miss text that was paraphrased by a summary.
**What the system will claim, and no more:**
- G1: the deleted item can no longer be retrieved or shown by the system.
- G2: it was removed from every system-managed location in the inventory above, and the journal shows each step finished.
- G3: a sweep of those locations found no match at completion time.
- **Not claimed:** removal from any location outside the inventory. User-facing wording must state G1 to G3 and name the exceptions; it must never say "completely erased".

## Status of sections 1 and 2 after T-S2-02 (2026-12-13)

Built in migration `0005_integrity.sql` (version 5, not 4): real foreign keys on the existing tables, orphan rows
quarantined, foreign keys on for every memory connection, one namespace per file enforced by triggers, memory rows
never removed or replaced, an isolation test of the reads by id that also fails when a store method is added without being classified.

Not built, and who owns it:
- Keys and checks for claims, nodes, edges, `edge_events`, `deletion_journal` and two-column evidence references:
  the tasks that create those tables.
- One file per user with `(ns, id)` keys (2.1, 2.2): **decided, D-093**. The code keeps one file per memory area,
  so the composite keys are not needed.
- Repository layer (2.3): store methods do not take `ns` (one file holds one space), and SQL lives in
  `sqlite_store.py` and `migrations/`, not `*/repo.py`; a test keeps it there in `eq_memory`. Consent, safety and
  diagnostics keep their own SQL. Owner: the graph tasks, which add the first multi-table repositories.
- A connection from outside the program, with deliberate SQL on row ids, can still remove the namespace row.
- Restricted memories excluded by store defaults (2.4): today only search filters them. Owner: T-S2-10.
- Quarantine tables may hold private text that delete and backup wiping do not reach, and nothing reviews them:
  add to the deletion inventory in T-S2-09/10.
- Stated limits: self-evidence links, links to tombstoned memories and unknown enum values are not refused by
  the database; a belief is not recounted when its orphan link is quarantined.

## Status of section 5 after T-S2-03 (2026-12-13)

Built in migration `0006_audit_chain.sql`: append-only triggers on `audit_log`, a hash chain, an anchor file
`<database>.anchor` (read-only) written after each commit and at close, and `eq-memory audit-verify`.

Not built, or limits:
- `edge_events` does not exist yet. Its triggers and chain moved to T-S5-G3 (Shashi, 2026-12-13).
- Item 4 (reasons from fixed lists) holds for deletion (D-065) and, since T-S2-15 (2026-12-24), for the audit log
  of update and archive too, which records a fixed code. The caller's update reason is kept only in
  `memory_versions`, which deletion empties; an archive reason is not stored.
- The anchor is written after each commit and at close; a crash between the two leaves the last rows unanchored.
- A power loss that undoes the last commit but keeps the newer anchor would be reported as broken until the anchor
  is removed by hand. Two processes writing at once can leave the anchor at a slightly older row.
- `restore` writes no audit row saying history was rolled back. A new database beside an old anchor is reported
  as broken until the anchor file is removed by hand.
- Deleting the anchor file, or restoring a backup, removes the protection against cutting off the newest rows
  until the next session.
