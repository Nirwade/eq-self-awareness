# Dashboard

Updated 2026-10-23 by the technical lead.

## 1. Client requirements and decisions (Shashi)

| ID | Decision or approval needed | Needed by | My recommendation | Status |
|---|---|---|---|---|
| D1 | Approve committing the pending work (no personal data in it) | 2026-10-24 | Yes | OPEN |
| D2 | Approve a deny rule so the assistant cannot read `data/private/` | 2026-10-24 | Yes: it enforces the privacy rule instead of relying on promises | OPEN |
| D3 | Baseline model for tests: Llama 3.1 8B (installed, about 24 tokens a second) with Llama 3.2 3B for quick runs | 2026-10-24 | Yes | OPEN |
| D4 | What "approved personal data" means for any cloud training | before any cloud step | Per dataset, approved in writing by Shashi; default none | OPEN |
| D5 | No fine-tuning until M3 and M4 results are in | 2026-10-30 | Yes (matches Shashi's own recommendation) | OPEN |
| D6 | The paper's claim in one sentence, and the metrics | 2026-10-30 | Shashi drafts, the lead challenges | OPEN (task S1-7) |

## 2. Engineer tasks (Shashi)

| ID | Task | Status |
|---|---|---|
| S1-6 | 10 synthetic "remember" scenarios | NOT STARTED |
| S1-7 | Metrics draft | NOT STARTED |

## 3. Technical lead tasks (Claude)

| ID | Task | Status |
|---|---|---|
| S1-1 | Commit pending work | WAITING FOR D1 |
| S1-2 | Assessment of existing code | NOT STARTED |
| S1-3 | Local Llama client | NOT STARTED |
| S1-4 | Scenario format and harness | NOT STARTED |
| S1-5 | Privacy guard | WAITING FOR D2 |

## 4. Overall status

| Milestone | Target | Status |
|---|---|---|
| M0 Foundation | done | DONE, uncommitted MVP-3 (126 tests pass) |
| M1 Local baseline and harness | 2026-10-30 | NOT STARTED |
| M2 EQ layer v0 | 2026-11-06 | NOT STARTED |
| M3 Evaluation v1, baseline chosen | 2026-11-13 | NOT STARTED |
| M4 Real-data local evaluation | 2026-11-20 | NOT STARTED |
| M5 Outcome learning, emotion, self-monitoring | 2026-11-27 | NOT STARTED |
| M6 Demo and paper skeleton | from 2026-11-23 | NOT STARTED |

Environment checked 2026-10-23: Apple M5, 16 GB RAM, 229 GB free; Ollama 0.24.0 with llama3.1:8b, llama3.2:3b, llama3.2:latest, mistral and nomic-embed-text; Llama 3.1 8B answers locally at about 24 tokens a second.
