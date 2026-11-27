# EQ design pack: read this first

Status: DRAFT for review, 2026-11-26. No code is written from this pack until Shashi approves it. (Two prototype packages, `eq_core` and `eq_self`, exist from before this pack; they are listed in file 05 as items to keep, rework or delete.)

## Why this pack exists
Earlier I gave a blueprint with seven layers. It did not show *how* the plan becomes code, *why* each technology was picked, or *how we would find out if an idea works*. This pack fixes that. The aim is not just to get EQ coded. It is that you can read each decision, understand it, and challenge it before any code exists.

## The five levels (one file each)

| Level | File | Answers |
|---|---|---|
| 1 Vision | `01_VISION.md` | What EQ should become, in plain words. Which part of your plan lands in which module. |
| 2 Architecture | `02_ARCHITECTURE.md` | Every module, who talks to whom, the exact messages, three end-to-end walkthroughs. |
| 3 Technical design | `03_DATA_AND_SCHEMAS.md`, `04_TECHNICAL_DESIGN_TIER1.md`, `04b_TECHNICAL_DESIGN_TIER2_3.md` | Data structures, database tables, algorithms, technology choices, alternatives rejected. Tier 1 modules in 04; graph, cost, agents, training and the control plane in 04b. |
| 4 Implementation | `05_IMPLEMENTATION_TASKS_v2.md` (replaces `05_IMPLEMENTATION_TASKS.md`) | Every stage cut into small tasks with files, exact logic, tests, size, dependencies. |
| 5 Experiments | `06_EXPERIMENTS.md` + `11_EXPERIMENT_PROTOCOL.md` | One card per research idea: question, hypothesis, baseline, data, metrics, failure and keep/reject rule. |

## The card every module follows (file 04)
1. **In plain words**: what it does, as if to a friend.
2. **Why it exists**: what breaks without it.
3. **Inside**: the steps it runs, in order.
4. **Technology and why**: the choice, and what else was considered.
5. **Talks to**: inputs and outputs, named messages from file 02.
6. **Verify**: the tests and the experiment (EXP-xx) that decides whether the approach stays.

## Rules used everywhere (so you can check any design against them)
- A claim about a person is a **hypothesis with evidence and a confidence band**, never a fact, never a diagnosis.
- **Unknown is a valid answer.** Missing feedback is unknown, not success or failure.
- A **temporary state never becomes identity** without sustained evidence.
- **Never overwrite**; keep versions. **Deletion reaches every layer.**
- **Simple method first, then a harder one only if an experiment shows it is better.** Each harder method has a baseline it must beat by a stated margin.
- Anything decided by measurement is recorded in the decision log with the result.

## Corrections to my earlier matrix (found while reading the code)
- `eq_memory` already defines all eight memory kinds in the plan (episodic, semantic, behavioral, goal, social, outcome, identity, temporal) plus `project` and `agent`. They exist as a field; what is missing is the logic that uses them (file 04, M11 and M12).
- Ranking is already implemented from the ACT-R formula, with a relevance gate (D-062). The design reuses it unchanged.
- Embedding model is fixed by EXP-002 (nomic-embed-text-v1.5). Not reopened here.


## Review additions (2026-11-26), written after Shashi's review of the first pack
| File | What it adds |
|---|---|
| `07_REQUIREMENTS_REGISTER.md` | Every requirement of the original plan (444 rows, sections P01 to P27) mapped to a requirement id, module, task, verification and evidence; plus 27 process requirements from the review (clearly separated); proposed changes listed, not applied |
| `08_DB_INTEGRITY_REVIEW.md` | Foreign keys, namespace isolation, audit protection, turn-text retention policy, deletion transaction and crash recovery, migrations with backup, deletion inventory, limits of the sweep |
| `09_ALGORITHM_SPECS.md` | Executable specifications with worked examples: distribution, emotion recognition, cause analysis, outcome matching and learning, decision engine, verification (five checks), safety gate boundary, graph (independent evidence), person model |
| `10_SECURITY_PRIVACY.md` | What may leave the Mac (default deny, no cloud processing of personal data), connector actions, threat model, credentials, logs, backups, training data, consent revocation, the decisions taken on 2026-11-26 (D-073 to D-083) and local technical diagnostics |
| `11_EXPERIMENT_PROTOCOL.md` | Sample-size reasoning, split rules, evaluator controls, reproducibility; new cards EXP-28 to EXP-31 |
| `12_PROTOTYPE_AUDIT.md` | Real defects found in `eq_core` and `eq_self`, with keep/change/remove decisions |
| `13_CRISIS_RESOURCE_SERVICE.md` | Crisis resources for the US and India first and other countries later: verified online sources, offline-at-crisis design, no invented entries |
| `05_IMPLEMENTATION_TASKS_v2.md` | Explicit tasks for every experiment and every sub-feature; task manager, evidence store and approvals moved into stage S0; stage gates |

The original plan remains the source of truth. This pack organises it; nothing in it replaces a requirement. Changes that need your approval are listed in the register under "Proposed changes". The decisions taken on 2026-11-26 are in the decision log (D-073 to D-083) and in file 10 section 8, which also lists what is still open: only the name of the qualified safety reviewer, deferred until before the formal safety review and public release.

## How to review
Read 01 and 02 first. Then read the module cards in 04 for the parts you care about most. For each card, ask: do I understand it, do I agree with the choice, does the experiment in 06 really decide it? Write comments in the file or tell me; I record accepted changes in the decision log.

## Honest limits of this pack
- Numbers such as thresholds, learning rates and decay half-lives are **starting values to be tuned by the experiments**, and are marked so.
- Statements about outside tools or datasets (licences, versions, hardware fit) are marked "verify" where I have not checked them in this repo; they are checked when the related task starts.
- The pack is large. Tier 1 modules (needed for the paper) are specified in full; later modules use the same card but are shorter and are gated by experiments.
