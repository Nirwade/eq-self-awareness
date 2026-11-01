# Project plan, draft 1 (Scrum, iterative)

Date: 2026-10-23. Owner: technical lead (Claude). Client and decision maker: Shashi. Baseline requirements: `docs/context/discovery/REQUIREMENTS_SUMMARY.md` (draft 3). Dates are targets assuming Shashi gives 2 to 3 hours a day and the lead works in parallel; the estimates are untested and will be corrected after sprint 1.

## 1. Goal and rules

Prove, with measured results, that the same Llama model performs better with the EQ layer than without it. Order: build, then test. Real personal data never leaves the Mac, including from the lead. Free tools only. The paper has priority; the demo starts about 2026-11-23.

## 2. Milestones

| ID | Target | Milestone | Done when |
|---|---|---|---|
| M0 | done | Foundation: ingest, extract, memory store, retrieval, ranking | 126 tests pass (committed after approval) |
| M1 | 2026-10-30 | Local baseline and test harness | Llama alone (condition A) runs scenarios through a local harness and writes a results table; privacy guard in place |
| M2 | 2026-11-06 | EQ layer v0 (condition C) | Remember, correct, forget work end to end through Llama with evidence and stated uncertainty; tests pass |
| M3 | 2026-11-13 | Evaluation v1 on synthetic data | A against C scored on four behaviours with agreed metrics; related work reviewed and one baseline picked |
| M4 | 2026-11-20 | Real-data evaluation, local only | 20 to 30 approved real examples run on the Mac; results table; failures analysed |
| M5 | 2026-11-27 | Outcome learning, emotional understanding, self-monitoring | Each feature added and ablated separately |
| M6 | from 2026-11-23 | Demo and paper skeleton | Demo script, limitations list, paper outline with real numbers |
| T1 | after M4, optional | Local adapter experiment (condition B) | Only if M3 and M4 show the layer alone is not enough |
| E-L | proposed 2026-11-06 | Memory lifecycle: `start_time`, past/present/future, expiry filter, idempotency phase 1, delete reason list | Invariants I1 to I8 tests pass (`MEMORY_LIFECYCLE_INVARIANTS.md`) |
| Q0 | proposed 2026-11-06 | Quantum environment and fundamentals (parallel track) | Bell-state, gradient and reproducibility checks pass |
| Q1 | proposed 2026-11-27 | Quantum memory-action classifier vs classical baselines | Result recorded against the pre-set criterion, positive or negative |
| Q2, Q3 | after Q1 | Quantum similarity scoring; relationship modelling | Same rule |

## 3. Epics

E1 local model and harness; E2 EQ layer (memory, evidence, uncertainty); E3 evaluation (scenarios, metrics, judging); E4 real-data local track; E5 outcome learning and emotion; E6 related work and baselines; E7 demo and paper; E8 privacy and safety; E9 optional training.

## 4. Workstreams (all labelled)

| Workstream | Owner | Content |
|---|---|---|
| Client requirements and decisions | Shashi | Decisions listed in the dashboard; approvals |
| Engineer tasks | Shashi | Learning tasks he owns and does himself, reviewed by the lead |
| Technical lead | Claude | Code, experiments, analysis, maintenance, reviews |
| Overall status | Claude | `DASHBOARD.md` |

## 5. Sprint 1 (2026-10-24 to 2026-10-30): "Llama alone runs on a local harness"

Goal: condition A runs end to end on synthetic scenarios and produces a results table; privacy guard and a candid assessment of existing work are done.

| ID | Task | Owner | Priority | Estimate | Depends on | Acceptance criteria | Definition of done |
|---|---|---|---|---|---|---|---|
| S1-1 | Review and commit pending work (MVP-3, discovery, inbox, plan) | Lead | P1 | 0.5 h | Shashi approves | Tree clean; no personal data in any commit | Commits exist; tests pass |
| S1-2 | Candid assessment of existing code: keep, fix, replace | Lead | P1 | 2 h | none | One page per module with evidence from tests and benchmarks | Written and shared |
| S1-3 | Local Llama client (Ollama, fixed seed and temperature, call log) | Lead | P1 | 3 h | none | Unit test with a fake server; one real call logged with model, settings and time | Tests pass; usage documented |
| S1-4 | Scenario format and harness skeleton (runs conditions A, B, C; scoring interface) | Lead | P1 | 5 h | S1-3 | Three sample scenarios run for condition A; results table written to a file | Tests pass; README section |
| S1-5 | Privacy guard: `data/private/` folder; test that nothing under it is ever tracked by git; deny rule for the assistant (needs Shashi's approval) | Lead | P1 | 1.5 h | Shashi approves the rule | Test fails if a private path enters the index | Test in the suite |
| S1-6 | Write 10 "remember" scenarios (synthetic): turns, question, expected answer, with paraphrases and distractors | Shashi | P1 | 3 to 4 h | S1-4 format | Validates against the scenario format; lead review notes | Merged |
| S1-7 | Draft metrics for remember, correct, forget, advice, in one page with a reason for each | Shashi | P1 | 2 h | none | Each metric states what is counted and how it is scored | Discussed with the lead; decision recorded |

Likely blockers: Llama quality on multi-turn recall; scoring by a local judge is weaker than a person. Mitigation: use exact-match checks where possible, and score a sample by hand.

Decisions needed from Shashi this sprint: see `DASHBOARD.md`, section 1.

## 6. Risks

| ID | Risk | Effect | Response |
|---|---|---|---|
| R1 | 20 to 30 real examples give noisy results | Weak claim | Report confidence ranges; add synthetic volume; be explicit about size |
| R2 | A local judge model is weaker than a cloud model | Unreliable scoring | Prefer exact checks; hand-score a sample; report judge agreement |
| R3 | 2 to 3 hours a day is not enough for every epic | Late demo | Paper-first scope; drop M5 features before M3 or M4 |
| R4 | 8B Llama is weak at advice quality | Small effects | Keep the 3B model for fast tests only; pick tasks the layer can truly influence |
| R5 | Private data reaches a cloud provider through the assistant | Breaks the privacy rule | Real data only in `data/private/`, denied to the assistant; real runs are scripts Shashi starts |
| R7 | Two parallel tracks share 2 to 3 hours a day | Both slower; paper dates slip | Shared datasets; paper track wins conflicts; Q2 to Q3 and M5 move first |
| R6 | Idea register (22 items) pulls scope | Nothing finished | Parked ideas stay parked until after M4 |

## 7. Changes log

| Date | Change | Why | Effect |
|---|---|---|---|
| 2026-10-30 | Parallel EQ and quantum workstreams added; lifecycle milestone E-L added; `start_time`, idempotency (phased) and delete reason list decided (D-063 to D-066) | Shashi's decisions after the lifecycle audit; quantum experiments requested in parallel, judged by our own measurements | Detail in `QUANTUM_WORKSTREAM.md`; M2 to M4 dates proposed to move about a week (M2 11-13, M3 11-20, M4 11-27), pending approval |
| 2026-11-01 | Labelled action dataset v1 built (1,373 synthetic examples, split by wording template, 13 tests); labelling policy proposed as D-068 | First shared piece for the write path and for quantum Q1 | Q1 baselines B1 to B5 can start once the policy is confirmed |
| 2026-10-30 | E-L lifecycle work built and tested (schema v3: `start_time`, time states, expiry filter, idempotency, fixed delete reasons, index crash recovery); Q0 environment and fundamentals checks pass | Decisions D-063 to D-065 and the audit in `MEMORY_LIFECYCLE_INVARIANTS.md`; two crash tests found a real index bug, now fixed | 250 tests pass; E-L open items: choices to confirm in the invariants doc; Q0 open: Shashi's learning tasks and a second clean rerun |
| 2026-10-25 | Test generator, scripted-memory condition and logic tests built at Shashi's request | The four capabilities needed a ground-truth evaluator, and the store logic needed inspection apart from the model | Scenario format v2 (events and probes); Ollama context set to 8192; M2 now has a clear target: replace the scripted writer with a real write path and compare |
| 2026-10-23 | Sprint 1 day 1: lead tasks S1-1 to S1-5 done; harness shows forget tests need a control and full history is a strong baseline | Evidence in `ASSESSMENT.md` | Scenario design requirements added to S1-6 and S1-7; M3 depends on harder scenarios |
| 2026-10-23 | Working agreement v2 replaces mentor mode; plan written | Shashi asked for parallel execution and ownership | MVP-4 onward folded into M2 to M5; order proposal in the intake report stays withdrawn |
