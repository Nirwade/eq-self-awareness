# MVP backlog (agile plan)

> 2026-10-23: partly superseded by `docs/context/project/PROJECT_PLAN.md`. Where the two differ, the project plan wins. MVP-0 to MVP-3 remain the record of what was built; MVP-4 onward are reorganised into the plan's milestones.

Visual roadmap: [ROADMAP.png](ROADMAP.png) (drawn from this file by `scripts/make_roadmap.py`; update both when status changes).

Started 2026-10-15. Decisions behind it: D-054 (vector index), D-055 (built to scale from the start), D-056 (project and agent memory). This file is the working plan. The research roadmap's six build stages (v0.3) are placed inside it.

## How we work

- One MVP at a time. An MVP is done only when its acceptance checks have been run and the evidence is recorded here.
- Each MVP ends with a short review: what was finished, what is missing or unfinished, what problems came up. Open problems are fixed or written down before the next MVP starts.
- New decisions go in the decision log. Experiments are recorded under `experiments/`.
- Status values: NOT STARTED, IN PROGRESS, DONE (verified), BLOCKED.

## Design rules that apply to every MVP (D-055)

These exist from the first line of code, not as a later retrofit.

1. **Namespaces.** Every record and every index belongs to a `user_id` and a `memory_space`. There is no global memory. One user's data can be exported, deleted or moved without touching another's.
2. **Backends behind interfaces.** Vector index, record store and embedding model are each used through a small interface, so one can be swapped (for example TurboVec for another index, SQLite for Postgres) without changing the memory logic.
3. **Records are the truth.** Original memory records and original embeddings are stored separately from any compressed index. An index can always be rebuilt from them.
4. **Versioned everything.** Each embedding stores the model name and version that made it. Each stored record has a schema version. Changing the embedding model means re-embedding from records, which must be possible.
5. **Stable IDs.** Memory IDs are never reused. Deletion leaves an audit entry (what was deleted, when, why), not the content.
6. **Deletion reaches every layer** (D-031): record, vector index, derived summaries, and the training-data list.
7. **Growth is measured.** Each MVP reports counts, size on disk, and query time, so growth problems show early.
8. **Free and open source first** (cost control). Anything paid needs a decision first.

## MVP list

### MVP-0: Ingest and extract. DONE (2026-09-26)

Evidence: S-002 to S-005; 35 tests pass.
Known gaps: no normalize stage; no undo for ingest.

### MVP-1: Memory record store. DONE (2026-10-15, S-007)

Research stage 1. A local store for memory records with namespaces.

Scope:
- Record fields (from deep dives 1, 2, 14): id, namespace, kind, content, source (user, AI inference, document), created time, list of use times, importance, confidence, accessibility, user emotional label, "don't bring this up" flag, restricted flag, links to evidence, version history, lifetime.
- Kinds: episodic, semantic, behavioral, goal, social, outcome, identity, temporal (D-041), plus the project and agent kinds (MVP-6).
- Evidence links: a belief points to the episodes that support it. Removing evidence weakens or flags the belief (D-044).
- Storage: SQLite behind a record-store interface (free, in the Python standard library, one file per namespace).

Acceptance checks:
1. Create, read, update and delete work, and every update keeps the previous version (D-042, D-048 rule 5).
2. Deleting an episode flags every belief that depended only on it (D-044).
3. Recalling a record never changes its confidence (D-048 rule 1).
4. The AI's own suggestion is stored as an AI inference, never as a user memory (D-048 rule 3).
5. Two namespaces cannot read each other's records.
6. A deleted record leaves an audit entry and no content.

Decisions needed first: exact schema; SQLite versus another store; how evidence strength is stored (the D-043 labels).

### MVP-1 review (2026-10-15)

Evidence: `uv run pytest` 59 passed (35 earlier + 24 in `tests/test_memory.py`); `uv run ruff check` clean. All six acceptance checks have tests. Growth check (`experiments/mvp1_growth/growth.py`, M5): 100k records, 31 MB, 2.2 s to insert, 0.03 ms per lookup; 1M records, 311 MB, 21 s, 0.12 ms per lookup.

Unfinished or missing, with where it goes:

| Item | Detail | Goes to |
|---|---|---|
| Expiry is stored, not enforced | `expires_at` and `lifetime` exist; nothing acts on them yet | MVP-5 |
| `accessibility` unused | Column exists and is empty | MVP-3 |
| Evidence must be a memory record | A document cannot be evidence yet; it would first need a record | MVP-7 (decide: evidence reference to a document ID, or a record per document) |
| Band thresholds are provisional | Weights and cut-offs in `service.py` are starting values | Tune in MVP-3 with realistic cases |
| Deleted rows keep metadata | Kind, importance, timestamps and use times stay; content, source reference and old versions are removed | Decide before public release whether use times and label history must be purged too |
| Deletion tested on the main file only | Backups and exports do not exist yet | When export is built |
| One process only | No concurrency tests | Before any server use |
| No migration tool | Opening a file with another schema version is refused | When the schema first changes |
| Each recall commits on its own | 0.4 ms per recall because of disk sync; batch later | MVP-3 |
| No command-line or API entry point | Only the Python API | Decide with MVP-2 |
| Encryption at rest | Gate: required before another person's data is stored (D-058) | Gate |

### MVP-2: Vector retrieval. DONE (2026-10-15, S-008)

Research stage 2, first half. Find memories related to a question.

Scope:
- Vector index interface with TurboVec 4-bit plus re-ranking as the default and FAISS Flat as the exact reference and fallback (D-054).
- An embedding model, chosen by a short comparison of free local models. Not decided yet.
- Search limited to allowed IDs, so "don't bring this up" and restricted memories are excluded before ranking.
- Rebuild the index from the records.

Acceptance checks:
1. Re-run EXP-001 on real embeddings of real memory-like text. Recall@10 after re-ranking is at least 0.98 against exact search.
2. Query time at 100k vectors stays under 10 ms; memory use is measured.
3. Removing a record removes it from search results at once.
4. An index deleted from disk can be rebuilt from the records with identical results.
5. Switching to the FAISS backend needs no change outside the backend module.

### MVP-2 review (2026-10-15)

Evidence: S-008. 97 tests pass (77 plus 20 meaning tests in `tests/test_semantic_search.py`), ruff clean. Embedding model chosen by measurement (D-061). The command line works: `uv run eq-memory add`, `search`, `delete`, `rebuild`, `stats`.

Unfinished or missing, with where it goes:

| Item | Detail | Goes to |
|---|---|---|
| Meaning tests added after review | The unit tests use a stand-in that matches whole words only, so they test mechanics. `tests/test_semantic_search.py` runs the real model on singular/plural, synonyms and rephrasings with natural wording: 10 cases on both backends all rank the right memory first. The cases are easy (ten distinct topics). | Keep adding cases from real use |
| Search quality is modest | The right memory was in the top 10 for 88% of test questions and first for 48%. The test is hard and partly ambiguous, but jargon and indirect wording clearly miss. | Follow-up after MVP-3: try hybrid keyword plus vector search, a larger model (Qwen3-Embedding-0.6B, mxbai-large) and a re-ranker. Re-measure on real memories. |
| Test set is synthetic and small | 200 memories | Add real (private, local) memories when available |
| Scale test used noise-expanded vectors | 100k vectors derived from 200 real ones | Re-run when there are real memories |
| One-by-one adds are slow for bulk | Each add embeds, writes and saves the index | Bulk import path when the document pipeline feeds memory (MVP-7) |
| Search does not record a use | Caller must call `recall` | Wire into scoring in MVP-3 |
| Index is saved after every change | Durable but costs a disk sync per change | Batch saves if it becomes a bottleneck |
| Embedding is not multilingual | English only (D-060) | When another language is needed: new model, then `reembed_all` |
| Single process only | No concurrency tests | Before any server use |
| Model files are downloaded on first use | About 130 MB; needs network once | Document for installation |
| Encryption at rest | Applies to vectors and the index file as well as records | Gate (D-058) |

### MVP-3: Strength, fading and retrieval scoring. DONE (2026-10-15, S-009)

Research stage 2, second half; formulas from deep dive 14 and D-052.

Scope: accessibility from use times (ACT-R, d = 0.5), real-hour fading with a floor for protected memories, retrieval score of accessibility, importance and relevance with equal weights, AI-suggested importance with override.

Acceptance checks: with fixed timestamps the ranking and fading match hand-calculated values exactly; protected memories never drop below the floor; flagged memories are never surfaced unprompted.

### MVP-3 review (2026-10-15)

Evidence: S-009 and D-062. 126 tests pass, ruff clean. The ranking is staged (relevance gate of 100, guards, relevance-led ranking with a bounded importance and accessibility boost, three profiles) and every result carries its breakdown. The equal-weight design from D-052 failed the approved quality check and was replaced after measurement (EXP-003).

Unfinished or missing, with where it goes:

| Item | Detail | Goes to |
|---|---|---|
| Value of importance and recency untested on real use | The test used random importance and ages, so they could only hurt or be neutral | Re-measure with real usage; tune boost share, profiles and curve |
| Profile choice is keyword rules | Misses paraphrases ("what am I working toward?") | Test more wordings; consider an AI intent step only if rules prove too crude |
| No time filter | "What did we discuss yesterday?" only raises recency; it does not filter by date | New small task after MVP-4 |
| Importance suggestion is by kind only | The AI scorer needs a cost and model decision | Before MVP-5, with the sleep job |
| Accessibility is computed at query time | Fine up to 1M records; cleanup scans every record | Cache during the sleep job (MVP-5) |
| Use lists grow without limit | Exact sum over every use | Compact in MVP-5 |
| Search does not record uses | The caller must call `recall` when a memory is actually used | Wire up when a conversation layer exists |
| Expiry and lifetime unused | Stored only | MVP-5 |

### MVP-4: Outcome learning. NOT STARTED

Research stage 3. Rescorla–Wagner value updates per context, silence never updates anything (D-041), adaptive learning rate.

Acceptance checks: repeated failures in one context lower that strategy's value there but not in another; old values can return; silence changes nothing.

### MVP-5: Sleep consolidation. NOT STARTED

Research stage 4. Daily job plus manual run (D-052).

Acceptance checks: running it twice on the same input gives the same result; every consolidated memory points to its source episodes; nothing is deleted without being listed for the user first.

### MVP-6: Project memory and agent memory. NOT STARTED

Two memory policies on the shared storage and retrieval (D-056). See the table below.

Acceptance checks: each policy has its own update, priority and forgetting rules, tested separately; both use the same record store and index interfaces; a project namespace and an agent namespace cannot read personal memory unless explicitly allowed.

### MVP-7: Pipeline: normalize and the quality, privacy and review stages. NOT STARTED

Return to the document pipeline (ingest, extract, normalize, quality, relevance, PII, dedup, review) once memory MVPs 1 to 3 work. Normalize may start earlier (D-028).

### Later MVPs (not scheduled)

Slow learning with adapters and replay (research stage 5, needs a GPU). Weak-evidence check and guidance with a safety boundary (stage 6). Dataset 1 design. Crisis handling. Belief-practices list. Multi-agent structure. Training, evaluation and release.

## Project memory and agent memory (D-056)

Both use the same record store, index and retrieval. They differ only in rules.

| | Project memory | Agent memory |
|---|---|---|
| Holds | Goals, decisions, progress, tasks, technical details | Past actions, results, errors, lessons |
| Scope | One namespace per project | One namespace per agent, separate from the user's personal memory |
| Update | A decision is replaced only by a later decision that points to it; history kept. Progress and tasks update in place with history. | Append-only log of actions and results. Lessons are created from repeated outcomes and link back to them. |
| Priority | Decisions and goals first, then open tasks, then recent progress | Errors and their fixes first, then lessons that raised outcome value, then routine actions |
| Forgetting | Decisions and goals never fade. Finished tasks fade fast. Technical details fade only when superseded. | Routine actions fade quickly. Lessons fade by outcome value (outcome learning). Errors fade only after the fix is confirmed. |
| Learning | None beyond updates | Uses outcome learning (MVP-4): values per context |
| Safety | May contain private data; follows the restricted flag | Must not store the user's private details beyond what a lesson needs |

Open questions: how a project memory is shared between projects; whether agent lessons can be promoted to the user's personal memory (default: no, only with the user's confirmation).

## Gates (must be done before the condition, not optional)

- Encryption at rest for memory files: before any person other than Shashi has data in the system (D-058).

## Missing or unfinished work (running list)

- Search quality on real memories is untested (see MVP-2 review).
- Normalize stage not built.
- Pipeline A- and B-items still open (see PROJECT_STATE.md).
- 02 roadmap and 07 checklist are stale (this file replaces them for tracking until they are updated).
- No packaging, config or logging conventions defined yet. Decide in MVP-1.
- Commercial concerns not yet designed: multi-user hosting, encryption at rest, per-user export and delete tooling, cost tracking, terms for stored data. Each is listed here so it is designed in a named MVP instead of forgotten. Proposed: encryption and export/delete tooling in MVP-1, hosting and cost tracking after MVP-5.
