> **Superseded** by `05_IMPLEMENTATION_TASKS_v2.md`. Kept for history.

# Level 4: Implementation tasks

Every task: **ID, what, files, exact logic, evidence (how we know it is done), depends on, size** (hours; estimates for one focused person, untested). A task is **done only when its evidence exists** (test output, metric file, review note). Experiments are in file 06 and are tasks too (prefix X).

Rules for every task: write the failing test first; no personal data in tests; one commit per task; update the decision log if a design number changes; no change to existing tested behaviour without a test that shows why.

## Prototype already in the repo (from before this pack)
| Item | Status | Proposed handling |
|---|---|---|
| `src/eq_core/` (signal, link, bus, uncertainty, conflict), `tests/test_eq_core.py` | uncommitted, 8 tests pass | **Keep**, review in T-S1-1, then extend |
| `src/eq_self/` (five steps with word lists, pipeline), `tests/test_self_awareness.py` | uncommitted, 19 tests pass | **Keep as v1 baseline** for EXP-01 and EXP-13; replace internals stage by stage |
| `pyproject.toml` package list | modified | keep |

---
## S0 Govern and stabilise
| ID | What | Files | Exact logic | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S0-1 | Commit loose work in logical commits | git | Group: write-path experiments, quantum scripts, docs, prototype packages, design pack. No data files from the private folder. | `git status` clean; tests green | none | 1 |
| T-S0-2 | Refresh stale docs | `07_PROGRESS_CHECKLIST`, `02_MASTER_ROADMAP`, `PROJECT_STATE`, `DASHBOARD` | Replace stale numbers with current ones, link to this pack | Diff reviewed by Shashi | T-S0-1 | 2 |
| T-S0-3 | Blueprint files | `project/*.yaml` | Generate from files 01, 02, 05: requirements R-xxx, modules M-xx, tasks T-xx, completion criteria | Schema validation passes | design approved | 4 |
| T-S0-4 | Task manager | `project_runtime/task_manager/` | Read `tasks.jsonl`; states and transitions from file 03 3.9; rule: `completed` needs non-empty evidence and a check per acceptance criterion; `ready` computed from dependencies; attempts counter; escalate at 3. CLI: `eq-tasks list/next/start/submit/approve`. | Tests: illegal transitions raise; no completion without evidence; dependency order | T-S0-3 | 6 |
| T-S0-5 | Load existing work as completed tasks | `project/tasks.jsonl` | One task per MVP and sprint item, with links to existing test files and result files as evidence | Task board shows M0, E-L, Q0, Q1 completed with evidence | T-S0-4 | 3 |
| T-S0-6 | CI | `.github/workflows/ci.yml` or a pre-commit hook | ruff, pytest, test that no tracked file lies under the private folder, `project/` schema validation | CI run green | T-S0-3 | 2 |

## S1 Core and safety
| ID | What | Files | Exact logic | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S1-1 | Review and harden `eq_core` | `src/eq_core/` | Add `Clock` (injectable); `Distribution.from_scores` validation; document hop limit; decide `Signal.payload` immutability | Review notes; tests extended | T-S0-5 | 3 |
| T-S1-2 | Message dataclasses | `src/eq_core/messages.py` | All messages in file 02 table 2.3 with validation and `evidence`, `confidence` fields | Tests: invalid messages rejected | T-S1-1 | 4 |
| T-S1-3 | Memory adapter | `src/eq_core/adapters.py` | `MemoryWrite` to `MemoryService.add/update/delete`, `RetrievalResult` from `search`; round trip | Round-trip tests against a temporary store | T-S1-2 | 4 |
| T-S1-4 | Safety gate v0 | `src/eq_safety/` | Rule files (`crisis.yaml`, `forbidden_output.yaml`) reviewed by a human; `check_input`, `check_output` returning `SafetyVerdict`; fixed urgent message | Tests: every listed phrase flagged; removal of a rule makes a test fail | T-S1-2, **human approval of wording** | 6 |
| T-S1-5 | Consent v0 | `src/eq_consent/` | Tables 3.6; `check()`; default deny; revoke | Tests per M03 verify list | T-S1-2 | 4 |
| X-04 | EXP-04 write-path confirmation (runs alongside) | `experiments/write_path/` | See file 06 | Result file + decision | T-S0-1 | 6 |

## S2 Memory complete
| ID | What | Files | Exact logic | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S2-1 | Migration framework and new tables | `src/eq_memory/migrations/` | Numbered SQL migrations v4 onward; tables 3.1 to 3.4, 3.7; idempotent; schema_version in `meta` | Upgrade test from v3 database; downgrade not supported (documented) | T-S1-3 | 5 |
| T-S2-2 | Turn log | `src/eq_memory/turns.py` | Store each turn with `day` from the clock; evidence ids point here | Tests incl. deletion of turn text | T-S2-1 | 3 |
| T-S2-3 | Expiry at read time | `retrieval.py` | Filter out memories whose window has ended at query time, even if cleanup has not run | Test that fails if the filter is removed | T-S2-1 | 2 |
| T-S2-4 | Write path integration | `src/eq_memory/write.py` | Pipeline of M08 steps 1 to 5; classifier loaded from a versioned file; idempotency key | Integration test on scenario set; EXP-04 result referenced | X-04 passed | 8 |
| T-S2-5 | Person model v1 | `src/eq_person/` | Claims, Beta update, distinct-day counting, promotion and demotion rules, user confirmation gate; clock injected | Tests: same-day repeats count once; stable needs confirmation; history kept | T-S2-1 | 8 |
| T-S2-6 | Consolidation | `src/eq_memory/consolidate.py` | M09 steps 1 to 6 | Tests + X-05 | T-S2-4 | 8 |
| T-S2-7 | Deletion registry and sweep | `src/eq_memory/delete.py` | Layer registry, ordered pass, fingerprint sweep | X-06 passes | T-S2-1 | 6 |
| T-S2-8 | Training manifest table (empty) | `src/eq_train/manifest.py` | Table only; test that nothing inserts rows with `eligible = 1` without consent | Test | T-S1-5 | 2 |

## S3 Self-awareness
| ID | What | Files | Exact logic | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S3-1 | Labelled emotion set | `scenarios/synthetic/affect_v1/` | 300 sentences, six states plus neutral, templates split like the action dataset; plus 50 hand-written natural ones; labels carry `user_reported` or `inferred` | Validation script; manifest | none | 8 |
| X-01 | EXP-01 recognition methods | `experiments/self/` | See file 06 | Result + decision | T-S3-1 | 8 |
| T-S3-2 | Observe v2 | `src/eq_self/observe.py` | Add JSON cue extraction with span check; keep v1 as fallback | Tests incl. hallucinated span rejected | X-01 | 5 |
| T-S3-3 | Recognize with calibration | `recognize.py`, `eq_affect/` | Fit `U` and weights on validation set; store estimates (table 3.2); per-day summary | Calibration report | X-01 | 6 |
| T-S3-4 | Analyze v2 | `analyze.py` | Scoring formula in M12; memory and (later) graph evidence | X-02 | T-S2-4 | 6 |
| T-S3-5 | Evaluate with person model | `evaluate.py` | Replace the day-count stand-in with `eq_person`; impact table | Test: pattern only after promotion rule | T-S2-5 | 4 |
| T-S3-6 | Adjust and prompt fragment | `adjust.py` | Rule table to `ResponsePlan`; plan to prompt text; post-check (word limit, no diagnosis) | Tests | T-S1-4 | 4 |
| T-S3-7 | Pipeline into the harness | `eq_eval/conditions.py` | New condition `eq_self`; scenarios with emotional turns | X-13 result | T-S3-2..6 | 6 |

## S4 Outcomes and decisions
| ID | What | Files | Exact logic | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S4-1 | Recommendation and outcome tables and service | `src/eq_outcome/` | 3.4 tables; open, match, close; unknown handling | Tests: missing feedback never counts | T-S2-1 | 6 |
| T-S4-2 | Outcome extraction | `eq_outcome/extract.py` | JSON extraction with `unknown` fallback; matching by similarity and window | Tests; labelled set of 60 messages | T-S4-1 | 5 |
| T-S4-3 | Dual reward and delta rule | `eq_outcome/learn.py` | Formulas in M18 | Hand-computed examples to 1e-9; sycophancy flag test | T-S4-1 | 4 |
| T-S4-4 | User simulator | `experiments/sim/` | Simulated person with hidden preferences and noisy feedback, seeds fixed | Used by X-10, X-11 | none | 6 |
| X-10, X-11 | Outcome learning experiments | file 06 | | Results + decision | T-S4-3, T-S4-4 | 8 |
| T-S4-5 | Decision engine v1 | `src/eq_decide/` | Candidate library, UCB score, constraints, reasons | Tests; X-13 | X-10 | 8 |
| T-S4-6 | Verification layer | `src/eq_verify/` | M20 steps; planted-error test set | X-12 | T-S2-4 | 10 |
| T-S4-7 | End-to-end MVP loop | `eq_orch/loop.py` | recommend, record action, capture outcome, evaluate, update; first MVP of the plan | Scenario test over simulated days | T-S4-3..5 | 8 |
| T-S4-8 | Reframe v1 | `src/eq_regulate/` | Four-step script | X-17 | T-S3-6 | 4 |

## S5 Context and cost
| ID | What | Exact logic (see file 04b) | Evidence | h |
|---|---|---|---|---|
| T-S5-1 | Graph tables and node/edge creation | M21 points 1 to 3 | Tests on hand-made memories | 10 |
| T-S5-2 | Weights and conflicts | M21 points 4 and 5 | Hand-computed weights; conflict test cases | 6 |
| T-S5-3 | Graph retrieval and deletion | M21 points 6 and 8 | X-07, X-08, X-09; deletion sweep includes graph | 10 |
| T-S5-4 | Router | M24 | X-14 | 6 |
| T-S5-5 | Summaries, checkpoints, resume | M25 | X-15; kill-and-resume test | 8 |
| T-S5-6 | Bulk RAG | M23 | X-16 | 6 |
| T-S5-7 | Topic threads | M26 | X-27 | 6 |
| T-S5-8 | Knowledge base ingest | M22 | X-26 | 10 |

## S6 Agents (control plane and product)
| ID | What | Evidence | h |
|---|---|---|---|
| T-S6-1 | Verification gate, evidence store, approval manager | Tests; a task passes through all states | 10 |
| T-S6-2 | Recovery from last checkpoint | Kill mid-run test | 6 |
| T-S6-3 | Orchestrator and first two agents (developer, tester) | X-22: one real task finished with evidence | 12 |
| T-S6-4 | Remaining roles | One task per role | 12 |

## S7 Gated later (each needs its experiment, consent and deletion first)
Real-data local evaluation (Shashi runs it; nothing leaves the Mac); connectors read-only then suggest then execute (M28); speech-to-text then images (X-20); LoRA experiment (X-19); temporal GNN (X-18); self-improvement loop on a toy model (X-25); belief-practice knowledge with labels; quantum Q1b and Q1c scoring (X-21).

## Dependency summary
S0 gates everything. S1 gates S2 to S4. S2 (person model, write path) gates S3 and S4. X-01 gates S3 code choices; X-10 gates the decision engine. S5 needs S2 and S4. S6 needs S0 plus the verification pieces. S7 needs consent, deletion (X-06) and the experiments named.
