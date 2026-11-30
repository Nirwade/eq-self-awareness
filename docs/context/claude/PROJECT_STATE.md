> **Status note, 2026-11-30 (task T-S0-10):** this document is historical. Its figures below were true when it was written and are not kept up to date.
> Current status is generated from the task records and shown on the shared dashboard (see `docs/process/DASHBOARD_SYNC.md`); the approved plan and design are in `docs/design/00_READ_ME_FIRST.md`.

# Project state

Written 2026-10-15 after reading every file in the repo. This file is a map and a status page. It does not replace any original document, and no original was edited to create it. Where this file and the decision log disagree, the decision log wins.

## 1. What the project is

`eq-self-awareness` is a personal Human Behavior AI. The Python package `ai_data_worker` is its first component: a pipeline that turns permitted documents into traceable datasets. Order of work (D-026): research first, then the math, then Dataset 1, then back to the pipeline. Pipeline feature work is paused except for general stages such as normalize (D-028).

## 2. Documents and their status

| Document | Location | Status |
|---|---|---|
| Project instructions | `CLAUDE.md` | Current. Highest rank (D-006). |
| 01 Requirements | `docs/context/01_PROJECT_REQUIREMENTS.md` | Original plan. Predates D-025. |
| 02 Master roadmap | `docs/context/02_MASTER_ROADMAP.md` | Original. Still says NOT STARTED. Stale. |
| 03 Architecture | `docs/context/03_ARCHITECTURE.md` | Incomplete on purpose (D-002). |
| 04 Environment setup | `docs/context/04_ENVIRONMENT_SETUP.md` | Original. Phase 1 done against its section 21 (S-001). |
| 05 Data model | `docs/context/05_DATA_MODEL_AND_SCHEMAS.md` | Original. Only Source, Raw and Extracted records exist in code. |
| 06 Pipeline workflow | `docs/context/06_PIPELINE_WORKFLOW.md` | Original. MVP section replaced by D-011. |
| 07 Progress checklist | `docs/context/07_PROGRESS_CHECKLIST.md` | Original. Still says 0%. Stale. |
| 08 Experiment tracking | `docs/context/08_EXPERIMENT_TRACKING.md` | Template only. No experiments recorded. |
| Decision log | `docs/context/claude/DECISION_LOG.md` | Current. D-001 to D-062, S-001 to S-009. |
| Roadmap picture | `docs/context/claude/ROADMAP.png` (and `.svg`) | Current. Regenerate with `scripts/make_roadmap.py`. |
| MVP backlog | `docs/context/claude/MVP_BACKLOG.md` | Current working plan. MVP-0 to MVP-3 done, MVP-4 next. |
| Experiment EXP-001 | `experiments/exp001_vector_index/` | Run. Results in RESULTS.md. |
| Research roadmap | `docs/context/claude/research/RESEARCH_ROADMAP.md` | v0.3. Current. |
| Deep dive 1 | `.../research/DEEP_DIVE_01_impression_formation.md` | DONE (D-044 to D-047). |
| Deep dive 2 | `.../research/DEEP_DIVE_02_memory_over_time.md` | DONE (D-048 to D-051). |
| Deep dive 14 | `.../research/DEEP_DIVE_14_learning_math.md` | Five decisions approved (D-052). Shashi's notes pending. |
| Shashi's notes | `.../research/SHASHI_NOTES_DEEP_DIVE_01.md`, `..._02.md` | Saved as given. |
| Raw notes and drafts | `.../research/SHASHI_RAW_NOTES_2026-10-03.md`, `MASTER_RESEARCH_SPEC_draft.md`, `DIRECTION_DRAFT_from_llm.md`, `MEMORY_CONSOLIDATION_note.md`, `OBSERVATIONS_2026-10-04.md` | Reference sources (D-029). To be merged into one final document later. |
| Memory | `memory/index.md`, `memory/areas/*.md` | Summaries of the project and the working chat. |

Precedence (D-006): Project Instructions, 01, 03, 04, 05, 06, 02, 07, 08. Precedence never settles a conflict silently; conflicts go to Shashi.

## 3. Progress

Code (126 tests pass, ruff clean, checked 2026-10-15). `src/eq_memory/` is the memory store (MVP-1, S-007) and vector retrieval (MVP-2, S-008). Pipeline code:

- Ingest: content-addressed read-only originals, append-only `sources.jsonl` (S-002).
- Extract: pluggable methods, `txt_utf8` v1 and `pypdf` v1, `extractions.jsonl` (S-003, S-004, S-005).
- CLI: `ai-data-worker ingest` and `ai-data-worker extract`.
- Not built: normalize, quality, relevance, PII, dedup, review, versioning, everything after.

Research:

- Deep dives 1 and 2 done. Deep dive 14 decisions approved (D-052).
- Build stages 1 to 6 are planned in the research roadmap. None is built.

## 4. Pending work

Next, in order:

1. Shashi writes his notes for deep dive 14 (its three questions).
2. Pick the next research topic from 3 to 13, one at a time. Topic order review is deferred.

Build order is now in `MVP_BACKLOG.md` (D-057). Next: MVP-4, outcome learning (needs Shashi's approval of scope).

Experiments:

- EXP-001 vector index: done (D-054, amended by D-059). Re-checked on real embeddings in MVP-2.
- EXP-002 embedding models: done, nomic-embed-text-v1.5 chosen (D-061).
- EXP-003 ranking formula and gate size: done, relevance-led ranking (D-062).

Later, each picked one at a time:

- Free GPU with 16 to 24 GB before build stage 5 (Shashi is looking).
- Crisis and distress handling before any public release.
- Include and exclude list for belief practices.
- Replace the Amodio (2025) paper with a publicly accessible one in deep dive 1 reading. Amodio is skipped for now.
- Normalize stage (allowed under D-028).
- Dataset 1 design, after the research.

Open pipeline items are referred to as A- and B-items in the decision log (A3 b to f, A6, A9, A11, A14, B4, B20 and others). The reconciliation report that defines them is not in the repo.

Ideas in the raw notes with no decision yet: multi-agent team structure, reframe button, clone-like AI, app connections with permissions, small default model plus large task models, two LLMs checking each other, document annotation in chat.

## 5. Inconsistencies found (to be addressed one at a time)

1. `docs/context/README.md` says the `claude/` files are identical to `docs/DECISION_LOG.md` and `docs/research/` and that those copies are kept up to date. Those paths were removed in commit `753ef5e`.
2. `RESEARCH_ROADMAP.md` says notes are saved in `docs/research/`, which no longer exists.
3. The decision log header status line stops at D-043. It does not mention S-006 or D-044 onward.
4. D-016 says the numbered documents live in `docs/`. They are now in `docs/context/`.
5. 02 and 07 still show NOT STARTED and 0%. Updating them was deferred (D-020).
6. `memory/index.md` had no entries (fixed 2026-10-15 by this update).
7. `pyproject.toml` still has the placeholder description "Add your description here".
8. `data/extracted/<id>.txt` and the first line of `extractions.jsonl` use the layout from before D-024. Known and left in place.
9. pypdf output could change if fontTools is installed, while the record still says `pypdf 6.19.0` (S-005).
10. 01 to 08 predate D-025. Where they disagree with the decision log, the log wins.

Status: items 1 to 5, 7 to 10 are open. Item 6 is fixed.

## 6. Rules to keep in mind when resuming

- Never claim done without evidence. Say what was run.
- Originals are not edited. The decision log is append-only.
- The copyrighted PDF stays a local extraction test only (D-035).
- Recall never raises confidence (D-048). Accessibility and confidence are separate numbers (D-052).
- Plain English, put the uncomfortable point first, no filler phrases (see `memory/areas/eq-self-awareness-chat.md`).
