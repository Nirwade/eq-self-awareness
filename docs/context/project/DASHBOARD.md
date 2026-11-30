> **Status note, 2026-11-30 (task T-S0-10):** this document is historical. Its figures below were true when it was written and are not kept up to date.
> Current status is generated from the task records and shown on the shared dashboard (see `docs/process/DASHBOARD_SYNC.md`); the approved plan and design are in `docs/design/00_READ_ME_FIRST.md`.

# Dashboard

Updated 2026-10-23 (end of day 1 of sprint 1) by the technical lead.

## 1. Client requirements and decisions (Shashi)

| ID | Decision or approval needed | My recommendation | Status |
|---|---|---|---|
| D1 | Commit pending work | Yes | DONE 2026-10-23 (two commits) |
| D2 | Deny rule so the assistant cannot read `data/private/` | Yes | DONE: `.claude/settings.json`; a listing of the folder was refused by the rule |
| D3 | Baseline model Llama 3.1 8B, Llama 3.2 3B for quick runs | Yes | DONE |
| D4 | Cloud training only for datasets approved in writing | Yes | DONE (default: none) |
| D5 | No fine-tuning until M3 and M4 results | Yes | DONE |
| D6 | The paper's claim in one sentence, and the metrics | Shashi drafts, the lead challenges | OPEN (task S1-7) |
| D7 | Commit the sprint-1 code, tests, scenarios and results (no personal data in them) | Yes | OPEN |

## 2. Engineer tasks (Shashi)

| ID | Task | Status | Note from the lead |
|---|---|---|---|
| S1-6 | 10 synthetic "remember" scenarios in `scenarios/synthetic/` using the format in `samples.json`; check with `uv run eq-eval validate scenarios/synthetic` | NOT STARTED | Make them hard enough that full history alone would not solve them: many facts, distractors, a long gap, a changed fact. See the assessment, finding 2. |
| S1-7 | One-page metrics draft for remember, correct, forget, advice | NOT STARTED | For forget, include the control question before the forget request (finding 1). |

## 3. Technical lead tasks (Claude)

| ID | Task | Status |
|---|---|---|
| S1-1 | Commit pending work | DONE |
| S1-2 | Assessment of existing code | DONE: `ASSESSMENT.md` |
| S1-3 | Local Llama client | DONE: `eq_layer/llm.py`, refuses non-local hosts, fixed seed; 6 tests including a real call |
| S1-4 | Scenario format and harness | DONE: `eq-eval validate` and `eq-eval run`; conditions plain and full_history run; layer is a stub until M2 |
| S1-5 | Privacy guard | DONE: deny rule active, 4 guard tests, `data/private/` created (owner-only) |

## 4. Overall status

| Milestone | Target | Status |
|---|---|---|
| M0 Foundation | done | DONE and committed (126 tests at the time) |
| M1 Local baseline and harness | 2026-10-30 | LEAD TASKS DONE; waiting for Shashi's S1-6 and S1-7 and decision D6 |
| M2 EQ layer v0 | 2026-11-06 | NOT STARTED |
| M3 Evaluation v1, baseline chosen | 2026-11-13 | NOT STARTED |
| M4 Real-data local evaluation | 2026-11-20 | NOT STARTED |
| M5 Outcome learning, emotion, self-monitoring | 2026-11-27 | NOT STARTED |
| M6 Demo and paper skeleton | from 2026-11-23 | NOT STARTED |

Environment checked 2026-10-23: Apple M5, 16 GB RAM, 229 GB free; Ollama 0.24.0 with llama3.1:8b, llama3.2:3b, llama3.2:latest, mistral and nomic-embed-text; Llama 3.1 8B answers locally at about 24 tokens a second.

Tests: 178 pass. 2026-10-25: generator, scripted-memory condition and logic tests added (`TEST_DESIGN.md`); 3 generated scenarios, Llama 3.1 8B: alone 0 of 27, full history 17 of 27, scripted memory (perfect writer) 27 of 27. The EQ layer's own write path is still to be built (M2). First harness run on 3 sample scenarios (Llama 3.2 3B): Llama alone 1 of 3, Llama with full history 3 of 3. Results: `experiments/runs/2026-10-23_samples_*_3b/`.
