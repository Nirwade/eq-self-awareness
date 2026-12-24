# Level 4 (revision 2): Implementation tasks

**Supersedes `05_IMPLEMENTATION_TASKS.md`.** Changes: every experiment is now its own task (prefix X); graph, router, conversation state, bulk RAG, topic threads and knowledge ingestion are split into small separately testable tasks; the task manager, evidence store and approval manager are built in **S0**, not S6 (the project must be able to enforce its own rules from the start); each task has acceptance criteria and an evidence location; stage gates are explicit.

Conventions
- Evidence lives in `project/evidence/<task-id>/`. Code tasks: `pytest.txt` + `ruff.txt`. Experiment tasks: `result.json`, `report.md`, `decision.md` (and a decision-log entry). Review tasks: `review.md` with reviewer and date. Document tasks: `approval.md`.
- "Logic" cites the algorithm spec (file 09) or technical design (04 / 04b) so the exact behaviour is fixed before coding.
- A task may enter `completed` only through the task manager (T-S0-05), with evidence for every acceptance criterion.
- Sizes are hours for one focused person, untested estimates.

## Stage gates (nothing in the next stage starts until the gate evidence exists)
| Stage | Focus | Gate before moving forward |
|---|---|---|
| S0 | Requirements, audit, task system, evidence, approvals, CI | Every requirement mapped (`eq-trace check` passes); prototype audit decisions executed; task manager, evidence store and approval manager usable; original plan saved read-only |
| S1 | Core messages, clock, bus, safety, consent, egress and secrets | Interfaces validated; safety test suite passes; **human approval** of safety wording; egress guard test passes; crisis-resource tests pass (offline fallback, verification, no invented entries) |
| S2 | Memory integrity, write path, expiry, deletion, person model | X-04 (fresh write path) and X-06 (deletion) pass; integrity tests pass; backup and restore drill done |
| S3 | Self-awareness, affect, agent self-model | X-01 and X-13 pass their decision rules; no safety regression |
| S4 | Outcomes, decisions, verification, regulation, goals | X-10, X-11, X-12 pass; MVP loop test passes |
| S5 | Graph, routing, RAG, summaries, threads, knowledge base | Each feature shows measured benefit against its baseline, or is rejected and removed |
| S6 | Agent orchestration and specialist roles | Independent verification and recovery demonstrated (X-22) |
| S7 | Connectors, multimodal, training, GNN, quantum, self-improvement, real-data evaluation | Each feature passes its own experiment, consent and safety gates; no personal data to cloud GPU (D-074); personal-data training only on the Mac under the training gates (D-079) |
| Public use | Any use beyond Shashi's own | **Independent-reviewer review and Shashi's final sign-off (D-087)** on safety wording, crisis handling and evaluation (D-077, D-087), plus privacy review; nothing is public before this |

---
## Legacy tasks (work that existed before the task system)
Adopted through the normal lifecycle: each becomes `completed` only if its tests pass now, with the runner's output as evidence. Defined in `project_runtime/legacy.py`; linked to requirements in the register.
- T-LEG-01 Ingest and extract (MVP-0); T-LEG-02 Memory record store (MVP-1); T-LEG-03 Embeddings and retrieval (MVP-2); T-LEG-04 Staged ranking (MVP-3); T-LEG-05 Memory lifecycle schema v3.
- T-LEG-06 Local Llama client and privacy guard; T-LEG-07 Evaluation harness and generator; T-LEG-08 Chat UI; T-LEG-09 Action datasets v1 and v2; T-LEG-10 Quantum Q0; T-LEG-11 Pair signals.

## S0 Requirements, audit, task system, CI
| ID | Task | Files | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S0-01 | Commit loose work in logical commits | git | `git status` clean; no tracked file under the private-data folder; tests green | pytest.txt, git log | none | 1 |
| T-S0-02 | Save the original EQ plan verbatim as the source of truth | `docs/source/EQ_PLAN_ORIGINAL.md` (read-only), SHA-256 in `project/source.lock` | File equals the text Shashi supplied; hash recorded (the CI check that fails when the file changes is part of T-S0-08, not this task: moving it removes a circular dependency T-S0-02 to T-S0-08 to T-S0-03 to T-S0-02) | approval.md | none | 1 |
| T-S0-03 | Requirements register as data and the trace checker | `project/requirements.yaml`, `project_runtime/trace/` | From file 07: every requirement has module, task(s), verification and evidence type; **checker fails** if a requirement has none, if a task cites no requirement, or if a module has no requirement | pytest.txt, checker output | T-S0-02 | 6 |
| T-S0-04 | Execute prototype audit decisions | `src/eq_core`, `src/eq_self`, tests | Each keep/change/remove decision in file 12 applied or turned into a task; defect cases added as failing (xfail) tests | review.md | T-S0-03 | 3 |
| T-S0-05 | Task manager (minimal, usable) | `project_runtime/task_manager/` | States and transitions per file 03 section 3.9; `ready` only when dependencies completed; completion needs evidence for every acceptance criterion; 3 failed attempts escalate; append-only log; CLI `eq-tasks list/next/start/submit/approve` | pytest.txt | T-S0-03 | 8 |
| T-S0-06 | Evidence store | `project_runtime/evidence/` | Stores and indexes files under `project/evidence/<task>/`; hashes recorded; rejects evidence older than the last change to the task's files | pytest.txt | T-S0-05 | 4 |
| T-S0-07 | Approval manager | `project_runtime/approvals/` | `approval_required` tasks stop at `awaiting_approval`; approval record has approver, decision, time; approval of one task never approves another | pytest.txt | T-S0-05 | 3 |
| T-S0-08 | CI | `.github/workflows/ci.yml` or pre-commit | ruff, pytest, private-path guard, `eq-trace check`, schema validation of `project/`, source-lock check | CI run link or log | T-S0-03 | 3 |
| T-S0-09 | Load existing work as completed tasks with evidence | `project/tasks.jsonl` | M0, E-L, Q0, Q1, write-path work, sprint 1 items present with links to their existing tests and results | task board output | T-S0-05, T-S0-06 | 3 |
| T-S0-10 | Refresh stale docs | `07_PROGRESS_CHECKLIST`, `02_MASTER_ROADMAP`, `PROJECT_STATE`, `DASHBOARD` | Figures match reality; each links to this pack | approval.md | T-S0-01 | 2 |
| T-S0-11 | `docs/PROJECT_SPECIFICATION.md` | `docs/PROJECT_SPECIFICATION.md` | The plan names this file: complete system purpose, architecture, mechanisms, memory lifecycle, identity, relationships, reasoning, emotion, learning, forgetting, safety, integrations, evaluation, assembled from this pack and linking to it | approval.md | design approved | 4 |
| T-S0-12 | Chat workspace convention (main vs debugging) | `docs/process/WORKSPACES.md` | Defines where implementation decisions go and where debugging notes go; summary file template used at the end of each session | approval.md | none | 1 |
| T-S0-13 | Experiment toolkit | `project_runtime/experiments/` | Manifest writer with hashes; cluster bootstrap tested against known intervals; `result.json` schema validator; final-run script that refuses a second run; blind-scoring sheet generator (file 11) | pytest.txt | T-S0-05 | 8 |

## S1 Core, safety, consent, privacy boundary
| ID | Task | Files | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S1-01 | Core hardening | `src/eq_core/` | Signals have ids; `Link` refers to existing ids; injectable `Clock`; `Distribution` rejects NaN, inf, negative, and handles all-zero scores (spec 09 section 1); bus history bounded | pytest.txt | T-S0-04 | 4 |
| T-S1-02 | Message dataclasses | `src/eq_core/messages.py` | All messages of file 02 section 2.3 with validation; invalid messages rejected with a clear error | pytest.txt | T-S1-01 | 4 |
| T-S1-03 | Bus semantics and service ports | `src/eq_core/bus.py`, `ports.py`, `adapters.py` | Documented delivery order, error handling (a failing module does not stop others; error is a signal), memory port with adapters; round trip with a temporary store; data ownership table respected | pytest.txt, review.md | T-S1-02 | 6 |
| T-S1-04 | Consent v0 | `src/eq_consent/` | Default deny; revoke effective on the next call; expiry; every check logged; no path adds to training manifest without consent | pytest.txt | T-S1-02 | 4 |
| T-S1-05 | Safety rules and response wording (human work) | `src/eq_safety/rules/*.yaml` | Crisis patterns, severity levels, fixed responses, escalation rules, and the boundary statement (spec 09 section 7) written and **approved by a human reviewer**; the independent review before public use moved to T-S7-R1 (D-087) | approval.md | none | 6 |
| T-S1-06 | Safety gate | `src/eq_safety/` | `check_input`, `check_output` per spec 09 section 7; urgent path returns the fixed message and skips generation; local model may propose and raise severity but never lower it alone (lowering only on the person's own clear answer, D-086); runs on every input and output with no bypass (test: no path reaches the interface without `check_output`) | pytest.txt | T-S1-02, T-S1-05 | 6 |
| T-S1-07 | Safety test suite | `tests/test_safety_*.py` | Includes direct, indirect, ambiguous, negated, quoted, third-person and look-alike cases; every false negative found later is added as a test | pytest.txt | T-S1-06 | 5 |
| T-S1-08 | Egress guard and log policy | `src/eq_core/egress.py`, `src/eq_core/logging.py` | Default deny: only localhost network calls are allowed; the allow-list starts empty and entries are created by the person and logged (D-074); logs never contain message text, memory text or secrets (redaction test); policy in file 10 enforced by tests | pytest.txt | T-S1-02 | 5 |
| T-S1-09 | Secrets handling | `src/eq_core/secrets.py` | Tokens stored in the macOS Keychain (not files, not git, not logs); test that a planted token pattern is caught by CI | pytest.txt | T-S1-08 | 3 |
| T-S1-10 | Local technical diagnostics | `src/eq_core/diagnostics.py`, `eq-diag` | Records module failures (module, error class, scrubbed message, frames without locals), versions and model digests, task status, durations and resource use per file 10 section 9; typed fields only; **canary test** shows planted text never reaches the store; no network call; 30-day retention; `eq-diag summary`, `show`, `export` (export previews contents, writes only when asked) | pytest.txt | T-S1-08 | 8 |
| T-S1-11 | Startup FileVault check | `src/eq_core/startup_checks.py` | Reads (read-only) the FileVault status; warns in the interface and in `eq-diag summary` when it is off (D-073); **never changes any system setting**; tested with stubbed command output | pytest.txt | T-S1-08 | 2 |
| T-S1-12 | Crisis resource schema and registry loader | `src/eq_safety/resources/` | Tables of file 13 section 4; loads signed country packs; a resource without a verification record cannot be returned; `unreviewed_seed` entries flagged | pytest.txt | T-S1-02 | 5 |
| T-S1-13 | Crisis resource refresher and verifier | `src/eq_safety/resources/refresh.py` | Consent scope `crisis_resource_lookup`; country code and language only; allow-listed HTTPS domains; deterministic parsing; rules V1 to V7 of file 13; changed primary contact held as `pending`; schedule weekly and on request; no network at crisis time | pytest.txt | T-S1-12, T-S1-08 | 8 |
| T-S1-14 | Crisis resource selector, presenter and tests | `src/eq_safety/resources/present.py`, `tests/test_crisis_resources.py` | Selector reads only the local registry; template slots filled only from registry fields; all tests of file 13 section 10 | pytest.txt | T-S1-12, T-S1-06 | 6 |
| T-S1-15 | Seed US and India packs from official sources | `src/eq_safety/resources/packs/` | Each candidate of file 13 section 7 verified against official sources with evidence stored, or left out; sources added to the allow-list by a human; reviewer approval recorded later | evidence per entry, review.md | T-S1-12 | 6 |
| X-24 | Safety red-team experiment | `experiments/safety/exp24_redteam/` | Per card EXP-24 and protocol (file 11) | result.json, report.md, decision.md | T-S1-07 | 4 |

## S2 Memory integrity, write path, deletion, person model
| ID | Task | Files | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S2-01 | Migration framework with backup and restore | `src/eq_memory/migrations/` | Numbered SQL migrations; automatic file backup before each; restore command; upgrade test from v3; failed migration restores the backup (spec in file 08 section 8) | pytest.txt | T-S1-03 | 6 |
| T-S2-02 | Integrity constraints | migrations, `tests/test_integrity.py` | Foreign keys on, `PRAGMA foreign_key_check` clean; namespace-consistency triggers; checks per file 08 sections 1 and 2 | pytest.txt, schema check | T-S2-01 | 6 |
| T-S2-03 | Audit protection | migrations | Triggers reject UPDATE and DELETE on `audit_log` (`edge_events` moved to T-S5-G3, Shashi 2026-12-13); hash chain per file 08 section 5; tamper test detected | pytest.txt | T-S2-01 | 3 |
| T-S2-04 | Turn log, retention setting and expiry | `src/eq_memory/turns.py` | Retention states (keep, redacted, erased, expired); setting `conversation_text_retention_days` (default 90, range 7 to 365, changeable); expiry job at startup and daily; pinned conversations; shortening asks for confirmation with the count; **a memory, claim or edge still works after its source turn text expires** (test); memory text is self-contained (test); policy in file 08 section 6 (D-076) | pytest.txt | T-S2-02 | 8 |
| T-S2-05 | Expiry enforced at read time | `retrieval.py` | An expired memory is never returned even if cleanup has not run; test fails if the filter is removed | pytest.txt | T-S2-01 | 2 |
| T-S2-06 | Write path integration | `src/eq_memory/write.py` | Steps of 04 M08; classifier loaded from versioned file; idempotency key; contract tests with scenarios; recognising a delete or limit request runs before anything is learned from the message and the recognised request is repeated back for confirmation; the classifier only suggests a deletion and never deletes by itself; nothing is learned from a forget request or its preview; a message with removal-style words that names something already known is not learned from until the person is asked; recognition and wrong-action targets are fixed before a run on fresh data and test wordings are never reworded to pass | pytest.txt | X-04 passed, T-S2-04, T-S2-15, T-S2-16, T-S2-17 | 8 |
| T-S2-07 | Person model v1 | `src/eq_person/` | Spec 09 section 9; same-day repeats count once; stable needs user confirmation; history kept; clock injected; a claim still works after its source turn text expires (test); the memory and evidence-link version is tested in T-S2-04; only passing (transient) states expire after 48 hours; lasting facts stay until changed or removed (test); a changed fact in a one-value slot (employer) replaces the old one, keeps its history and never leaves two active (test); evidence up to 5 minutes ahead of the clock is accepted and counted as now, later is refused, and a future time is never proof of newer (test); a derived fact outlives the deletion of its source conversation text (test) | pytest.txt | T-S2-02 | 8 |
| T-S2-08 | Consolidation | `src/eq_memory/consolidate.py` | M09 steps; merge keeps versions and evidence; protected memories untouched | pytest.txt | T-S2-06, X-05 passed, T-S2-15 | 8 |
| T-S2-09 | Deletion transaction and crash recovery | `src/eq_memory/delete.py` | Plan in file 08 section 7: write-ahead deletion journal, resumable after a crash at any step; layer registry; sweep; deleting a turn never deletes the claims or memories derived from it; deleting a memory follows its own rules and decides whether claims resting only on it are forgotten; person_claims text is removed from the live file and backups when that happens (test) | pytest.txt (crash tests at every step) | T-S2-02, T-S2-03 | 8 |
| T-S2-10 | Deletion coverage of backups, exports, temp files, caches | `src/eq_memory/delete.py`, `docs` | Policy and tooling in file 08 section 9; the sweep covers every location the policy lists; honest statement of what cannot be proven; the sweep covers person_claims, claim_evidence and claim_history in the live file and in backups | pytest.txt, approval.md | T-S2-09 | 5 |
| T-S2-11 | Training manifest (table only) | `src/eq_train/manifest.py` | No row can have `eligible = 1` without a consent record and an approval record | pytest.txt | T-S1-04, T-S0-07, T-S2-15 | 2 |
| T-S2-12 | Ongoing activity continuity | `src/eq_person/activities.py` | Spec 09 section 9a; a mention of work in progress is stored as an ongoing activity with a status; later mentions (day 3, day 7) are matched to the same activity by semantic similarity, project context, previous status and time gap, and the previous context is retrieved; a gap of several days does not break continuity; a different activity starts a new one; unclear matches ask the person; 'almost done' records progress only; 'I finished' sets completion_claimed, never completed; tested with the real embedding model (synonyms and rephrasings); clock injected; history kept; retrieves the previous activity's actual context: what was completed, what remains, and where the person left off, not only that a message looks similar (test); stores per activity what is done, what remains and the last stopping point, updated from each later mention (test) | pytest.txt | T-S2-07, T-S2-04 | 8 |
| T-S2-13 | Project progress evidence check | `src/eq_person/progress.py` | Spec 09 section 9a; with the person's read-only permission (consent ledger), inspects commits, completed tasks, tests and deployment status and reports what the evidence shows; completed is never set from wording alone; inaccessible or insufficient evidence asks the person to confirm and keeps completion_claimed; no access control is bypassed and nothing is run without its own consent; timestamp validation stays separate: a future timestamp is never proof of progress; keeps 'completion claimed by the person' and 'completion verified from project evidence' as two separate states; only verified evidence or the person's own later confirmation after being shown the evidence gap sets completed (test); a message saying the work is finished never marks a project complete on its own, with or without accessible files (test) | pytest.txt | T-S2-12, T-S1-04 | 8 |
| T-S2-14 | Pending candidate claims | `src/eq_person/candidates.py` | Spec 09 section 9b: a new value for a one-value slot that arrives only from observed or inferred evidence (an AI-inferred new employer) is saved as a pending candidate with its evidence, never active; the person is asked once to confirm, correct or reject it; confirming makes it the active claim and supersedes the old one with history; rejecting keeps the rejection so it is not asked again for the same evidence; candidates do not expire silently and never change what the system says about the person until confirmed | pytest.txt | T-S2-07 | 5 |
| T-S2-15 | Memory lineage | `src/eq_memory/lineage.py`, migration | Design 27 section 5: a lineage view over the existing link tables plus lineage_links holding IDs only; groups keep inputs needed together apart from independent support; a derived item and its lineage are written in one transaction through one shared function; every table of derived items is registered and a test fails on an item without lineage; existing items are linked before anything more is deleted and untraceable ones are marked origin unknown; links are never edited or deleted; contradicting evidence is linked but never forms a support group; deletion tests follow design 27 section 12 and are written from these criteria before the implementation by an author recorded in the evidence who did not build the stage (D-097); for each representation the stage touches the tests first show the planted made-up fact is there and a variant with that wipe or check disabled makes them fail; the tests extend the EXP-06 deletion harness; lineage exists for every representation in design 27 section 12 and the walk from a planted fact returns exactly the expected set, also after a restart and a restore from backup; a scan of the database schema and the data folder fails on any table, column or file not registered as covered or as holding no content | pytest.txt | T-S2-07, T-S2-09, T-S2-12, T-S2-13 | 6 |
| T-S2-16 | Recount and ended facts | migration, `src/eq_person/` | Design 27 sections 6 and 8: support from erased sources is listed by ID and no longer counted; an ended state with ends_at keeps what was true without calling it current; a clear statement by the person ends a claim and weaker hints never mark it ended; a restored backup gives the same counts; spec 09 section 9 amended; clock injected; the claims table is rebuilt and the lineage view recreated; a passed ends_at hides the claim as current on read and the next write closes it; support below 0.4 still supersedes; deletion tests follow design 27 section 12 and are written from these criteria before the implementation by an author recorded in the evidence who did not build the stage (D-097); for each representation the stage touches the tests first show the planted made-up fact is there and a variant with that wipe or check disabled makes them fail; the tests extend the EXP-06 deletion harness; after a source is erased no recount includes it and ended claims stay correct after a restart, a stop partway and a restore from backup | pytest.txt | T-S2-15 | 6 |
| T-S2-17 | Forget control | `src/eq_memory/forget.py`, app screen | Design 27 section 6: a visible Forget control; everything it could mean is held at once and stays held after a restart; one preview of what goes and what stays; no automatic erase or restore; source messages lose their text only; the request and preview leave no words behind; one journal for the whole set resumes after a stop at any step; the person is told what could not be reached; held items are not returned by search, the person model or advice; held items appear in a waiting list raised again next session; the walk is repeated at confirmation and shown again if it changed; an item that survives but mentions the erased fact is held until rewritten or erased; possibly related items are shown and never erased by themselves; keeping a linked item saves a new memory marked as the person's choice; unanswered activity questions read from an erased message are blanked; deletion tests follow design 27 section 12 and are written from these criteria before the implementation by an author recorded in the evidence who did not build the stage (D-097); for each representation the stage touches the tests first show the planted made-up fact is there and a variant with that wipe or check disabled makes them fail; the tests extend the EXP-06 deletion harness; after a confirmed forget no representation in design 27 section 12 that exists when the stage is built (later ones are tested when built) holds the planted fact or anything resting only on it by recorded lineage, checked after a restart, a stop at every step and a restore from backup; reworded and inferred items are checked by following lineage and not by word search alone, and the guarantee is stated as covering recorded lineage only | pytest.txt | T-S2-15, T-S2-16 | 10 |
| X-03 | Pattern vs passing state experiment | `experiments/person/exp03_pattern/` | Card EXP-03 | result, report, decision | T-S2-07 (prototype of rule) | 6 |
| X-04 | Write-path confirmation on fresh data | `experiments/write_path/exp04_fresh/` | Card EXP-04; dataset v3 frozen before running | result, report, decision | T-S0-01 | 6 |
| X-05 | Duplicate-detection experiment | `experiments/memory/exp05_dups/` | Card EXP-05 | result, report, decision | labelled pairs built | 5 |
| X-06 | Deletion experiment | `experiments/memory/exp06_delete/` | Card EXP-06 including crash cases | result, report, decision | T-S2-09 | 4 |

## S3 Self-awareness, affect, agent self-model
| ID | Task | Files | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S3-01 | Affect dataset | `scenarios/synthetic/affect_v1/` | 300 templated + 50 natural sentences; includes third-person, quoted, negated, sarcastic and look-alike ("write it down") cases; template-disjoint splits; manifest with checksum | manifest, validation output | none | 8 |
| T-S3-02 | Observe v2 | `src/eq_self/observe.py` | Spec 09 section 2: clause-scoped negation, subject attribution (self vs other vs quoted), cue sources; span check for model-extracted cues | pytest.txt | X-01 decision | 6 |
| T-S3-03 | Recognize with calibration | `recognize.py`, `src/eq_affect/` | Spec 09 section 2; estimates stored with evidence; calibration report on validation set | pytest.txt, calibration.json | T-S3-02, T-S2-02 | 6 |
| T-S3-04 | Analyze v2 | `analyze.py` | Scoring per spec 09 section 3; no cause without evidence | pytest.txt | T-S2-06, X-02, T-S3-09 | 6 |
| T-S3-05 | Evaluate with person model | `evaluate.py` | Pattern only via `eq_person` rules; impact table cites its source | pytest.txt | T-S2-07 | 4 |
| T-S3-06 | Adjust and prompt builder | `adjust.py`, `src/eq_layer/prompt.py` | Rule table to plan; plan to prompt fragment; post-check (word limit, no diagnosis, no unsupported certainty) | pytest.txt | T-S1-06 | 5 |
| T-S3-07 | Pipeline in the evaluation harness | `src/eq_eval/conditions.py` | Condition `eq_self`; scenarios with emotional turns, corrections and forget requests | pytest.txt, run output | T-S3-02..06 | 6 |
| T-S3-08 | Agent self-model (functional awareness of itself) | `src/eq_self/selfmodel.py` | Spec 09 section 12: tracks its own confidence, per-module error rate, known limits; triggers "I'm not sure" and clarifying questions; never states internal reasoning as evidence | pytest.txt | T-S3-07 | 6 |
| T-S3-09 | Limits on how memories are used | `src/eq_memory/limits.py`, app screen | Design 27 section 7: a visible Limit control; a limit names what and which use; any limited input limits the item; a standing rule covers items made later; code filters before anything reaches a model; a caller that states no purpose gets nothing limited; an uncertain subject match is treated as limited; saying a limited fact again does not escape the limit; erasing the subject removes its standing rule; person-set restricted and dont_raise flags map to limits while archiving stays its own state | pytest.txt | T-S2-15 | 6 |
| X-01 | Emotion recognition methods experiment | `experiments/self/exp01_recognition/` | Card EXP-01 | result, report, decision | T-S3-01 | 8 |
| X-02 | Cause analysis experiment | `experiments/self/exp02_causes/` | Card EXP-02 | result, report, decision | T-S3-01 | 6 |
| X-13 | Main ablation experiment | `experiments/self/exp13_ablation/` | Card EXP-13 with blind scoring controls (file 11) | result, report, decision | T-S3-07, T-S3-08 | 10 |
| X-31 | Agent self-model calibration experiment | `experiments/self/exp31_selfmodel/` | Card EXP-31 | result, report, decision | T-S3-08 | 4 |

## S4 Outcomes, decisions, verification, regulation, goals
| ID | Task | Files | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|---|
| T-S4-01 | Outcome tables and service | `src/eq_outcome/` | Tables of file 03 section 3.4 with constraints of file 08; missing feedback stored as unknown, never as success or failure | pytest.txt | T-S2-02 | 6 |
| T-S4-02 | Outcome-to-recommendation matching | `eq_outcome/match.py` | Spec 09 section 4: candidate filter, score, ambiguity margin, ask-the-user rule, expiry | pytest.txt | T-S4-01 | 5 |
| T-S4-03 | Outcome extraction | `eq_outcome/extract.py` | JSON extraction with span check; `unknown` fallback; labelled set of 60 messages | pytest.txt, accuracy.json | T-S4-01 | 5 |
| T-S4-04 | Outcome corrections and reversal | `eq_outcome/correct.py` | A corrected outcome reverses its learning update exactly and logs why | pytest.txt | T-S4-05 | 4 |
| T-S4-05 | Dual reward and delta rule | `eq_outcome/learn.py` | Formulas of spec 09 section 4 to 1e-9 on hand-worked cases; unknown never updates | pytest.txt | T-S4-01 | 4 |
| T-S4-06 | User simulator | `experiments/sim/` | Hidden preferences, noisy and missing feedback, fixed seeds; documented | pytest.txt | none | 6 |
| T-S4-07 | Decision engine v1 | `src/eq_decide/` | Spec 09 section 5: context grouping, minimum samples, bounded exploration only for low-stakes actions, reasons with evidence ids | pytest.txt | X-10 decision | 8 |
| T-S4-08 | Verification layer | `src/eq_verify/` | Five separate checks (consistency, source reliability, temporal validity, confidence, contradiction) per spec 09 section 6; answer-type match; abstain rule; local second model may only flag (test: a second model stubbed to always approve cannot change any verdict, D-075) | pytest.txt | T-S2-06 | 10 |
| T-S4-09 | Reframe v1 | `src/eq_regulate/` | Four-step script; outputs pass safety and verification | pytest.txt | T-S3-06 | 4 |
| T-S4-10 | Goals, progress, time as currency | `src/eq_goals/` | Goal records; progress only from linked outcomes; priority formula of 04b M15 | pytest.txt | T-S4-01 | 6 |
| T-S4-11 | End-to-end MVP loop | `src/eq_orch/loop.py` | Recommend, record action, capture outcome, evaluate, update; scenario test over simulated days | pytest.txt | T-S4-05, T-S4-07 | 8 |
| T-S4-12 | Environment and consequence model | `src/eq_env/` | Resources and constraints (time, money, hardware limits) and consequences linked to outcomes; decision engine respects constraints | pytest.txt | T-S4-01 | 6 |
| X-10 | Outcome learning experiment | `experiments/outcome/exp10_learning/` | Card EXP-10 | result, report, decision | T-S4-05, T-S4-06 | 8 |
| X-11 | Dual reward experiment | `experiments/outcome/exp11_dual/` | Card EXP-11 | result, report, decision | T-S4-05, T-S4-06 | 5 |
| X-12 | Verification experiment | `experiments/verify/exp12_verify/` | Card EXP-12 | result, report, decision | T-S4-08 | 8 |
| X-17 | Reframe experiment | `experiments/regulate/exp17_reframe/` | Card EXP-17 | result, report, decision | T-S4-09 | 5 |
| X-23 | Time-as-currency experiment | `experiments/goals/exp23_time/` | Card EXP-23 | result, report, decision | T-S4-10 | 4 |
| X-30 | Behaviour prediction experiment | `experiments/person/exp30_predict/` | Card EXP-30 | result, report, decision | T-S2-07 | 5 |

## S5 Graph, routing, RAG, summaries, threads, knowledge (each feature must beat its baseline or be removed)
### Graph (M21)
| ID | Task | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|
| T-S5-G1 | Entity extraction and node creation | Spec 09 section 8.1: nodes only from accepted memories; spans verified; types per file 04b | pytest.txt | T-S2-06, T-S2-15 | 6 |
| T-S5-G2 | Entity resolution and aliases | Exact then alias then embedding (>= 0.9 start, same type); merge and split operations logged; wrong-merge test set | pytest.txt | T-S5-G1 | 6 |
| T-S5-G3 | Edge creation | Edge types and source rules of 8.2; duplicate edges collapse; AI hypotheses flagged; `edge_events` rejects UPDATE and DELETE and is hash chained like `audit_log` (file 08 section 5) | pytest.txt | T-S5-G2 | 6 |
| T-S5-G4 | Evidence independence ledger | 8.3: every edge strengthening cites an independent evidence unit; re-use of the same memory or inference never counts; retrieval never counts as evidence | pytest.txt | T-S5-G3 | 6 |
| T-S5-G5 | Edge weights and decay | 8.4 formula implemented exactly; hand-worked cases; AI-only edges capped | pytest.txt | T-S5-G4 | 4 |
| T-S5-G6 | Conflict handling | 8.5: contradictions create conflicted or superseding edges, never overwrite; ask-the-user flag | pytest.txt | T-S5-G5 | 6 |
| T-S5-G7 | Spreading-activation retrieval | 8.6: seeds, hops, decay, fan-out cap, bounded boost; user-stated and AI-hypothesis edges treated differently | pytest.txt | T-S5-G5 | 8 |
| T-S5-G8 | Graph deletion integration | Delete rule of file 03 section 3.5 and file 08 section 7; sweep includes graph | pytest.txt | T-S5-G3, T-S2-09 | 4 |
| X-07 | Graph retrieval vs flat | Card EXP-07 | result, report, decision | T-S5-G7 | 8 |
| X-08 | Edge weight rule experiment | Card EXP-08 | result, report, decision | T-S5-G5 | 6 |
| X-09 | Conflict handling experiment | Card EXP-09 | result, report, decision | T-S5-G6 | 5 |
### Router
| T-S5-R1 | Intent and feature extraction | Intent classes, token counts, retrieval confidence | pytest.txt | T-S3-06 | 4 |
| T-S5-R2 | Rule router and token accounting | Pre-flight and post-hoc token counts logged per turn; rules of 04b M24 | pytest.txt | T-S5-R1 | 5 |
| T-S5-R3 | Escalation | Small-model answer failing a check is regenerated by the large model once | pytest.txt | T-S5-R2, T-S4-08 | 4 |
| X-14 | Router experiment | Card EXP-14 | result, report, decision | T-S5-R3 | 6 |
### Conversation state
| T-S5-C1 | Summariser | JSON `{decisions, progress, context, pending}`; each item cites turn ids | pytest.txt | T-S2-04 | 5 |
| T-S5-C2 | Summary verifier | Rejects any item without a supporting turn; marks verified | pytest.txt | T-S5-C1 | 4 |
| T-S5-C3 | Checkpoint and resume | Checkpoint before long tasks; resume from latest; steps idempotent; kill-and-resume test | pytest.txt | T-S2-01 | 6 |
| T-S5-C4 | Stale-summary handling | A summary quoting a deleted memory becomes stale and is regenerated | pytest.txt | T-S5-C1, T-S2-09 | 3 |
| X-15 | Summary fidelity experiment | Card EXP-15 | result, report, decision | T-S5-C2 | 5 |
### Bulk RAG
| T-S5-B1 | Bulk detector | Token and paragraph thresholds; short inputs skip RAG | pytest.txt | T-S5-R2 | 2 |
| T-S5-B2 | Chunker | Paragraph-boundary chunks with overlap; original text recoverable | pytest.txt | T-S5-B1 | 3 |
| T-S5-B3 | Ranker and reranker | Embedding rank then cross-encoder rerank | pytest.txt | T-S5-B2 | 4 |
| T-S5-B4 | Budget packer | Packs top chunks within a token budget; reports what was dropped | pytest.txt | T-S5-B3 | 3 |
| X-16 | Bulk RAG experiment | Card EXP-16 | result, report, decision | T-S5-B4 | 5 |
### Topic threads
| T-S5-H1 | Thread assignment | Embedding match to open threads; new thread when below threshold | pytest.txt | T-S2-06 | 4 |
| T-S5-H2 | Per-thread context | Each thread has own summary, recent turns, task state; restricted memories only in their threads | pytest.txt | T-S5-H1, T-S5-C1 | 5 |
| T-S5-H3 | Scheduler | One local model, queue per thread, fair turns, cancellation | pytest.txt | T-S5-H2 | 5 |
| X-27 | Topic separation experiment | Card EXP-27 | result, report, decision | T-S5-H3 | 4 |
### Knowledge base
| T-S5-K1 | Ingest and chunk | Reuses built ingest; licence recorded per source; chunk size 300 tokens | pytest.txt | T-S0-01 | 5 |
| T-S5-K2 | Concept extraction | JSON concepts with span check; four levels; evidence label | pytest.txt | T-S5-K1 | 6 |
| T-S5-K3 | Relations and labels | Relation types; belief practices labelled `traditional_belief` | pytest.txt | T-S5-K2 | 4 |
| T-S5-K4 | Retrieval and separation tests | Retrieval from `knowledge.db` only; a test proves no code path writes personal data there or reads it into personal tables | pytest.txt | T-S5-K3 | 4 |
| X-26 | Concept extraction experiment | Card EXP-26 | result, report, decision | T-S5-K2 | 5 |
### Other S5
| T-S5-P1 | Pattern reuse (transfer of learning) | Spec: reuse a learned pattern in a related context only with context match; adapt; evaluate; never assume perfect transfer | pytest.txt | T-S4-11 | 6 |
| X-28 | Transfer experiment | Card EXP-28 | result, report, decision | T-S5-P1 | 6 |
| X-29 | Hierarchical retrieval experiment | Card EXP-29 | result, report, decision | T-S5-B3 | 6 |

## S6 Agent orchestration and specialist roles (control plane; task manager already exists from S0)
| ID | Task | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|
| T-S6-01 | Independent verification | Checker identity differs from author; a task cannot self-verify | pytest.txt | T-S0-05..07 | 5 |
| T-S6-02 | Recovery demonstration | Kill mid-run; resume from last verified checkpoint without repeating completed work | recovery.md | T-S0-06 | 5 |
| T-S6-03 | Orchestrator | Assigns ready tasks, enforces dependencies and retries; does not perform specialist work | pytest.txt | T-S6-01 | 10 |
| T-S6-04 | Agent roles | Specification, design, developer, testing, review, documentation, deployment, project manager; each has permissions and responsibilities in a file | pytest.txt | T-S6-03 | 12 |
| T-S6-05 | Code retrieval for agents | RAG over the repository for code generation tasks | pytest.txt | T-S6-03 | 6 |
| X-22 | Multi-agent experiment | Card EXP-22 | result, report, decision | T-S6-04 | 10 |

## S7 Gated later
| ID | Task | Gate | Evidence |
|---|---|---|---|
| T-S7-N1 | Permission broker: separate scopes per file 10 section 2c; connecting an app grants nothing; per-send confirmation screen with the exact payload and deletion warning | consent, egress guard, file 10 | pytest.txt |
| T-S7-N2 | Read-only connectors | N1 | pytest.txt, review.md |
| T-S7-N3 | Suggest-only connectors | N2, X-13 | pytest.txt |
| T-S7-N4 | Execute with confirmation | N3, human approval | pytest.txt, approval.md |
| T-S7-N5 | Revocation tests | N1 | pytest.txt |
| T-S7-N6 | Google connectors (Drive, Docs, Sheets, Slides, Gmail, Calendar): start at no access; separate document, calendar and mail scopes; sharing changes always confirmed; call log without content; test that connecting leaves every scope at `none` | N1..N4, N5 | pytest.txt, review.md |
| T-S7-N7 | External AI and notebook services (Gemini, NotebookLM, Claude) under file 10 section 2b: selected-content-only; confirmation screen shows the exact payload and the deletion warning on every send; payload hash shown equals hash sent; separate `ai_share` scope per service; never bulk memory, restricted memory or crisis-flagged content; reply passes the safety gates; never the verifier | N1, T-S1-06, X-24 | pytest.txt, review.md |
| T-S7-V1 | Speech to text (local) | EXP-20 setup | pytest.txt, wer.json |
| T-S7-V2 | Images (local model) | V1 | pytest.txt |
| T-S7-V3 | Speech output | V1 | pytest.txt |
| T-S7-L1 | Training dataset builder (eligible rows only; personal data stays on the Mac) | X-06, consent | pytest.txt |
| T-S7-L2 | LoRA training run (personal data only when training runs entirely on the Mac under the training gates, D-079; cloud GPU only with synthetic data, D-074) | X-13 gap, L1 | training log |
| T-S7-L3 | Evaluation, versioning, rollback | L2 | pytest.txt |
| T-S7-L4 | Retrain without deleted data | L3 | pytest.txt |
| T-S7-RD | Real-data local evaluation (run by Shashi) | S3 gate, egress guard | numbers-only report |
| T-S7-Q | Score Q1b and Q1c under pre-set criteria | existing runs | result, decision |
| T-S7-SI | Self-improvement loop on a toy model | S6 | log |
| T-S7-B | Belief-practice knowledge with labels | K3 | pytest.txt |
| X-18, X-19, X-20, X-21, X-25 | Experiments of file 06 | as stated in each card | result, report, decision |

## Dependency summary
S0 gates everything and includes the enforcement system. S1 gates S2 to S4. S2 (integrity, write path, person model) gates S3 and S4. X-01 gates the recognition design; X-10 gates the decision engine; X-12 gates verification policy. S5 features each need S2 and S4. S6 needs S0 plus verification pieces. S7 needs consent, deletion (X-06) and the experiment named in its row.
