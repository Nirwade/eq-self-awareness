# Project audit and migration plan (2026-11-25)

Read-only audit. No existing file was changed. Sources: git history (24 commits, 2026-09-26 to 2026-11-04), working tree, docs, decision log (D-001 to D-072), experiment outputs, and a fresh test run (284 passed, ruff clean). `data/private/` was not opened (the project's own deny rule blocks it, correctly).

## 1. How the project started and what happened, in order

1. **Sep 26** – Started as "Personal AI Data Worker": ingest, extract (TXT, PDF), content-hashed originals, append-only registries.
2. **Oct 4–15** – Pivot. Pipeline paused (D-026/D-028). Research deep dives (impression formation, memory over time, learning math), decisions D-025 to D-062, memory store (MVP-1), vector retrieval (MVP-2), ranking (MVP-3).
3. **Oct 23** – Discovery finished; requirements summary, project plan (Scrum), "working agreement v2". Local Llama client, evaluation harness, privacy guard.
4. **Oct 25–30** – Scenario generator, scripted-memory baseline, chat UI, memory lifecycle (schema v3), quantum workstream started.
5. **Nov 1–4** – Labelled action dataset (add/update/delete/none), baselines B1–B5, quantum circuit experiment (negative result).
6. **Nov 4–6 (uncommitted)** – Dataset v2.1, signal features (reranker, NLI), hybrid classifiers, slot extraction, write-path evaluation.

Why: the pipeline was never the goal. The goal is a layer on top of a local Llama that remembers, corrects, forgets and gives personal advice, proven by an ablation (same model with and without the layer).

## 2. Audit

**Completed and verified**
- Ingest/extract pipeline (35 tests). Frozen on purpose.
- Memory store: versions, evidence links, audit, deletion that removes text (verified on raw files), lifecycle (past/present/future, expiry, idempotency).
- Retrieval and ranking (exact search default, TurboVec behind an interface).
- Local Llama client (refuses non-local hosts, fixed seed), evaluation harness, scenario generator, privacy guard with a git test.
- Baselines: plain Llama 0/27, full history 17/27, perfect scripted memory 27/27 (8B model).
- Quantum Q0 and Q1: done, Q1 recorded as a negative result against a pre-set criterion.
- 284 tests pass.

**In progress (partial)**
- Write path (turn a message into add/update/delete/none). Best candidate C2: macro-F1 0.864 on synthetic test data, delete recall 1.00. Not integrated (gate D-072). C2 was chosen after seeing test scores, so it needs fresh data.
- Slot/entity extraction, quantum Q1b/Q1c scoring: running or unscored.
- 11 modified and ~14 untracked paths, uncommitted since Nov 4.

**Pending (not started)**
- Read path into the prompt with evidence and stated uncertainty; conversational correct/forget end to end.
- Outcome learning, emotional understanding, self-monitoring (M5).
- Real-data local evaluation (M4), related-work and baseline choice (M3), demo, paper skeleton.
- Normalize, PII, dedup, quality, review, versioning stages of the old pipeline.
- Crisis handling (required before any public release).

**Issues and technical debt**
- **`CLAUDE.md` is deleted in the working tree** (575 lines). It is the highest-ranking document (D-006). An identical copy sits in `CLAUDE_DATA_PIPELINE_OLD.md` and in git HEAD, so nothing is lost, but it should be restored or deliberately replaced.
- Schedule slipped: M2 (Nov 6) and M3 (Nov 13) are not met; demo window opened Nov 23.
- Stale docs: `02_MASTER_ROADMAP` and `07_PROGRESS_CHECKLIST` still say 0%; `PROJECT_STATE` is from Oct 15 (says 126 tests, now 284); `DASHBOARD` is from Oct 23.
- Paper claim and metrics (D6) still open; Shashi's tasks S1-6/S1-7 shown as not started.
- Synthetic-only results; templated wording makes scores optimistic.
- Package is still named `ai-data-worker` while holding five other packages.
- No CI, no `.github`, no lint/test automation outside the laptop. `data/models` holds large model files (ignored by git).
- Mentor-mode memory note is superseded by working agreement v2.

**Missing requirements**
Paper claim and metrics; baseline from literature; real-data approval rules; crisis handling; belief-practices include/exclude list; forgetting for anything trained into weights.

## 3. Reuse map

| Keep as is | Wrap, don't rewrite | Does not exist yet |
|---|---|---|
| `eq_memory`, `eq_layer/llm.py`, `eq_eval`, privacy guard, tests, decision log, experiment folders | Docs (dashboard, plan, state) become the *source* for a machine-readable task file | Orchestrator, agents, task manager, verification gate, approval manager, evidence store linked to tasks, CI, release/rollback |

> **Status note:** Sections 1–3 are the audit and are final. Sections 4–6 below were drafted against an early, unconfirmed version of the proposed architecture. They are **preliminary only** and will be redone once Shashi shares the redefined project plan. `CLAUDE.md` was restored from Git on 2026-11-25 (issue closed).

## 4. Preliminary gap analysis (superseded when the redefined plan arrives)

| Proposed part | Today | Gap |
|---|---|---|
| Project brief / blueprint YAML | Prose docs (requirements summary, plan) | Convert to `project.yaml`, requirements, task graph, completion criteria |
| Shared project state | Markdown dashboard edited by hand | No task states, no dependencies, no `attempts`, no evidence links |
| Evidence store | Experiment JSON/JSONL, `RESULTS.md`, git | Good raw material; not linked to tasks or acceptance criteria |
| Verification gate | Tests, pre-set criteria (Q1), selection rules (D-072) | Strong habit, but manual; no "completed requires evidence" rule enforced |
| Approval manager | Decision log, D-072 gate, deny rule | Informal; needs approval-required flag per task |
| Orchestrator and role agents | None (one assistant, one human) | Whole layer |
| CI/CD | None | CI is easy and valuable; CD is mostly not needed (research, local-only). Replace with "release = tagged, tested experiment snapshot" |
| Recovery / resume | Git, append-only logs | Needs a "last verified checkpoint" |

Important caveat: this project is a research project, not a web product. Several proposed stages (UX/UI, production deploy, monitoring) do not apply; the blueprint should mark them "not applicable" instead of inventing work.

## 5. Recommended order (continuing from today, nothing rebuilt)

1. **Stabilise (this week).** Decide on `CLAUDE.md`; commit the uncommitted Nov 4–6 work in logical commits; update the three stale docs. Evidence: clean `git status`, tests green.
2. **Blueprint from the existing plan.** Write `project.yaml`, requirements, milestone list and a task graph from `PROJECT_PLAN.md`, `REQUIREMENTS_SUMMARY.md` and the decision log. Mark finished work `completed` with links to its test or result file; mark M2 write path `awaiting_verification`.
3. **Task state and evidence (smallest runtime).** One `tasks.jsonl` (append-only, same style as `sources.jsonl`), a small task manager that enforces dependencies and "no completion without evidence", and a CLI. Reuses existing patterns.
4. **CI.** Run ruff and pytest on every change (GitHub Actions or a local pre-commit hook). Add the secrets/private-path check that already exists as a test.
5. **Verification gate and approval manager.** Wrap existing checks (tests, pre-set criteria, D-072-style gates) as automatic gates; add `approval_required` and a human-approval record.
6. **Finish the product work through the new loop.** Confirm C2 on fresh data, integrate the write path, build the read path, correct/forget end to end, real-data local run, then outcome learning, baseline, demo, paper.
7. **Agents last.** Add specialist agents (spec, test, review, docs) only after steps 3–5 are solid, so agents work from the shared state instead of passing text.

## 6. Questions for Shashi
1. Restore `CLAUDE.md`, or replace it with the new project instructions?
2. Is the goal the research paper first (as in the plan), with the execution system supporting it, or the execution system as a product in its own right?
3. Should the old milestone dates be reset, given the slip?
