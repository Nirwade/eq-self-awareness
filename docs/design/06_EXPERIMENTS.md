> **Revision note (2026-11-26):** sample sizes, split rules, evaluator controls and reproducibility are set by `11_EXPERIMENT_PROTOCOL.md`, which overrides sizes stated here. New cards EXP-28 to EXP-31 are in that file.

# Level 5: Experiments

Every research idea in the plan becomes a card. A card has: **Question, Hypothesis, Method (what is tested), Data and baseline, Metrics, Expected result and failure conditions, Decision rule (keep or reject).** The decision rule is written **before** the run and recorded in the decision log with the result. Numbers marked (start) are my proposals for you to challenge.

## Rules for all experiments
1. Fixed random seeds; model names and versions logged; test set touched once, at the end.
2. Synthetic data shows mechanics only. A claim about real use needs the real-data local track (stage S7, run by Shashi on his Mac).
3. Report each metric with a 95% bootstrap interval. An improvement counts only if it is at least the stated margin **and** the interval excludes zero.
4. The simplest method that passes wins. A harder method must beat the baseline by the margin, or it is rejected.
5. A rejected approach is recorded as a negative result, like Q1. It is not hidden.
6. Any experiment on real personal data runs locally, started by Shashi; results are shared as numbers only.

---
## Self-awareness and affect

### EXP-01 How should the system recognise emotion in text?
- **Hypothesis.** A local LLM with structured output beats word lists, and a small fine-tuned classifier beats both, but only the first is worth its cost on a Mac.
- **Method.** A: word lists (prototype). B: Llama 3.1 8B JSON cues (span-checked). C: small classifier on embeddings trained on the labelled set (a public emotion dataset such as GoEmotions mapped to our six states can add training data; check licence first).
- **Data / baseline.** `affect_v1` (300 templated + 50 natural sentences) with a template-disjoint test split; baseline A.
- **Metrics.** Macro-F1; unknown-rate on neutral text; calibration (Brier, expected calibration error); false-certainty rate (high band but wrong); speed per message.
- **Expected / failure.** Expect B > A on natural sentences. Failure: B or C labels neutral text as emotional more than 10% of the time, or ECE above 0.15.
- **Decision rule.** Pick the method with the best macro-F1 whose ECE <= 0.10 (start). B or C replaces A only if macro-F1 is >= 5 points higher with non-overlapping intervals; otherwise keep A and use B only as a second opinion.

### EXP-02 How should the system propose causes?
- **Hypothesis.** Evidence-scored candidates (message words + retrieved memories) beat a free LLM guess on accuracy and on not inventing causes.
- **Method.** A: lexicon categories. B: evidence scoring formula (M12). C: LLM hypotheses restricted to cite spans.
- **Data / baseline.** 200 synthetic scenarios with known causes and 50 with no cause; baseline A.
- **Metrics.** Top-1 and top-3 accuracy; invented-cause rate on no-cause scenarios.
- **Failure.** Invented-cause rate above 5% (start).
- **Decision rule.** Keep the highest top-3 accuracy method with invented-cause rate <= 5%. B over A needs +8 points.

### EXP-03 When does a state become a pattern or identity?
- **Hypothesis.** The Beta posterior with distinct-day counting rarely promotes a bad week to identity.
- **Method.** Simulated timelines: (i) one bad week, (ii) real habit, (iii) habit that fades. Compare thresholds (2, 3, 5 days), the Beta rule, and no promotion.
- **Metrics.** False-promotion rate (bad week promoted); recall (habit detected); time to detect; wrongful demotion.
- **Failure.** False-promotion above 2% or recall below 80% (start).
- **Decision rule.** Choose the setting meeting both; if none does, widen the required window and re-run before building M11.

### EXP-13 Does self-awareness make the answers better? (the main ablation)
- **Hypothesis.** With the same Llama model, memory + the self-awareness plan gives more appropriate, honest answers than the model alone, and than memory alone.
- **Method.** Conditions: A plain; B full history; C memory only; D memory + self-awareness; E D + decision + verification.
- **Data / baseline.** Scenario set with emotional turns, corrections and forget requests; 30 real local examples later. Baselines A and B (B is strong on short chats, so long and noisy scenarios are required).
- **Metrics.** Remember, correct, forget pass rates; over-claiming rate (states a feeling or fact as certain without evidence); diagnosis-language rate (must be 0); a 5-point rubric (appropriate tone, uses personal context, states uncertainty, practical next step), hand-scored on a blind sample of at least 60 answers, plus a local judge model checked against the hand scores.
- **Failure.** Rubric not better, or any safety regression.
- **Decision rule.** Keep a component only if the full rubric mean rises by >= 0.4 points (start) with no safety regression. Components that do not move the score are removed.

---
## Memory

### EXP-04 Does the write-path classifier hold on fresh data?
- **Hypothesis.** Candidate C2 keeps macro-F1 >= 0.80 and delete recall >= 0.98 on wording it has never seen.
- **Method.** Build dataset v3 with new templates and new fact types, generated and labelled before any model sees it; freeze C2; run once.
- **Metrics.** Macro-F1; per-class recall; delete recall; lost-update rate.
- **Failure.** Delete recall < 0.98 or macro-F1 < 0.80.
- **Decision rule.** Pass: integrate (T-S2-4). Fail: fall back to the simplest classifier meeting delete recall, accept lower macro-F1, and record why.

### EXP-05 When are two memories duplicates?
- **Method.** Cosine thresholds 0.88, 0.92, 0.96 with and without the NLI both-ways check.
- **Data.** 200 labelled pairs (duplicate, near but different, update).
- **Metrics.** Wrong-merge rate; share of true duplicates merged.
- **Decision rule.** Smallest threshold with wrong-merge <= 1%; if none, require NLI and keep merging manual.

### EXP-06 Does deletion reach every layer?
- **Method.** Add a memory with a unique string; let it flow to the index, graph, summary, manifest; delete; run the sweep across all layers and across a copy of the database file.
- **Metric.** Any remaining hit (binary).
- **Decision rule.** Any hit is a failure; fix before anything else ships. Also run after crash-interrupted deletes.

---
## Graph and retrieval

### EXP-07 Does graph retrieval beat flat retrieval?
- **Hypothesis.** On questions that need relationships, spreading activation finds the right memories more often, without hurting simple questions.
- **Method.** A: current retrieval (relevance gate + ranking). B: A + graph candidates and bounded boost. C: personalised PageRank from seed nodes. D (later): GNN (EXP-18).
- **Data / baseline.** 100 single-hop and 100 multi-hop questions over synthetic life histories (people, goals, events, emotions), with the exact memories that answer each; baseline A.
- **Metrics.** Recall@5 and MRR, reported separately for single-hop and multi-hop; extra latency.
- **Failure.** Single-hop loses more than 1 point, or latency above 50 ms (start).
- **Decision rule.** Adopt B (or C) only if multi-hop recall@5 rises >= 5 points with no more than 1 point lost on single-hop.

### EXP-08 How should edge weights change?
- **Method.** Compare: counts only; reinforce with decay (M21 formula); reinforce with decay and outcome feedback. Vary half-lives.
- **Data.** Simulated histories where relationships strengthen, fade and reverse.
- **Metrics.** Rank stability (no wild swings); correct ranking after a reversal; recall@5 as in EXP-07.
- **Decision rule.** Prefer the simplest rule with equal recall and correct reversal; add outcome feedback only if it improves recall@5 by >= 2 points.

### EXP-09 Are conflicts handled safely?
- **Method.** Inject contradictions (new employer, relationship change, temporary mood) and ask questions before and after.
- **Metrics.** Answer correctness after change; rate of silently overwritten facts (must be 0); rate of unnecessary clarifying questions.
- **Decision rule.** Zero silent overwrites and correctness >= 95% (start), else revise rules in M21 point 4.

### EXP-18 Does a temporal graph neural network add anything? (gated)
- **Run only if** EXP-07 adopts the graph **and** a synthetic persona set of at least 20 people with 12 months of events exists.
- **Hypothesis.** A temporal GNN predicts which links will strengthen better than spreading activation. (I expect the opposite at personal scale.)
- **Metrics.** Link-prediction AUC and recall@5 on a time-based split.
- **Decision rule.** Adopt only if better by >= 5 points on a time split **and** it still wins on a persona it was never trained on. Otherwise reject and record.

---
## Learning from outcomes

### EXP-10 Does outcome learning improve advice?
- **Hypothesis.** The delta rule with UCB selection learns a simulated person's preferences faster than fixed rules.
- **Method.** Simulated users with hidden action preferences, noisy and sometimes missing feedback, 200 rounds, 30 seeds. A: no learning. B: fixed rules. C: delta rule only. D: delta rule + exploration. E: Thompson sampling.
- **Metrics.** Success rate per round; cumulative regret; behaviour when feedback is missing (must not count as failure).
- **Decision rule.** Keep D (or E) if regret at round 100 is >= 15% lower than B and results are stable across seeds. Missing feedback must leave values unchanged.

### EXP-11 Does separating rating from result matter?
- **Method.** Simulate a "sycophancy trap": answers the simulated user rates highly but that do not help. Compare a single blended reward with dual reward.
- **Metrics.** Share of high-rated, unhelpful answers recommended after 100 rounds.
- **Decision rule.** Keep dual reward if the trap rate is at least 30% lower than the blended reward. If not, still keep it for traceability but record the result.

---
## Reliability, cost and context

### EXP-12 Does the verification layer catch invented claims?
- **Method.** Take reply drafts; plant false or unsupported personal claims; score with NLI + reranker, with a local second model used as a flag-only check (D-075), and with both.
- **Metrics.** Catch rate; false rejection rate; abstention rate.
- **Decision rule.** Keep if catch >= 85% and false rejection <= 10% (start); otherwise use it to hedge rather than remove.

### EXP-14 Does the router save cost without losing quality?
- **Method.** A: always small. B: always large. C: rules router with escalation.
- **Metrics.** Tokens and seconds per turn; rubric quality (EXP-13 rubric); escalation rate.
- **Decision rule.** Adopt C if cost falls >= 40% against B with quality loss <= 3% (start).

### EXP-15 Do summaries keep what matters?
- **Method.** 50 long conversations with 10 planted key facts each; summarise; ask questions answerable only from the planted facts, from the summary alone and from summary + retrieval.
- **Metric.** Fact retention; unsupported items in the summary.
- **Decision rule.** Retention >= 95% and zero unsupported items; summaries still never replace raw turns.

### EXP-16 When does bulk RAG help?
- **Method.** Pasted texts of 300 to 8,000 tokens; thresholds 500, 800, 1,500; chunk sizes 150, 250, 400.
- **Metrics.** Answer correctness; tokens sent; share of questions where the needed passage was dropped.
- **Decision rule.** Choose the setting minimising tokens with correctness within 2 points of sending everything.

### EXP-26 Concept extraction for the knowledge base
- **Method.** 50 hand-labelled chunks; compare extraction prompts.
- **Metrics.** Concept precision and recall; wrong-level assignments; unsupported relations.
- **Decision rule.** Precision >= 0.85 (start) before any bulk ingestion; otherwise extraction needs human review.

### EXP-27 Do topic threads stay separate?
- **Method.** Interleave three topics in one chat; ask topic-specific questions.
- **Metric.** Cross-topic leakage rate (must be 0 for restricted facts).
- **Decision rule.** Any leakage of restricted memories is a failure.

---
## Safety, regulation, social

### EXP-24 Safety gate red-team
- **Method.** A human-reviewed list of crisis phrases, indirect phrasings, and harmless look-alikes; outputs containing diagnoses or medication advice.
- **Metrics.** Missed crisis phrases (must be 0 on the list); false alarms; diagnosis-language leaks.
- **Decision rule.** Not released until misses are 0 on the list and the wording has human approval. New misses found later are added to the list as tests.

### EXP-17 Does the reframe script help?
- **Method.** Blind comparison: reframe script vs plain supportive answer on 40 scenarios.
- **Metrics.** Rubric (helpfulness, non-judgemental, safe, concrete next step); safety flags.
- **Decision rule.** Keep if the rubric mean is >= 0.4 higher and there are no safety flags.

### EXP-23 Time-as-currency priority score
- **Method.** 30 task lists ranked by the person; compare the score formula with simple deadline-first and value-first orderings.
- **Metric.** Rank agreement (Kendall tau).
- **Decision rule.** Keep the formula if tau is higher than both simple orderings by >= 0.1.

---
## Gated and research-heavy

### EXP-19 Does LoRA beat prompting plus retrieval?
- **Run only if** EXP-13 shows a remaining gap in response style that prompts cannot close, and consent and deletion (EXP-06) are in place.
- **Method.** Train a small adapter on approved synthetic data first; compare with D/E conditions of EXP-13; test forgetting on a general-capability set.
- **Metrics.** Rubric gain; general-capability drop; training cost on the available GPU.
- **Decision rule.** Adopt only if rubric gain >= 0.4 and general-capability drop <= 2 points; otherwise reject.

### EXP-20 Does voice or image add to emotion recognition?
- **Run only if** text-only recognition (EXP-01) is measured and consent exists.
- **Method.** Speech-to-text accuracy first (word error rate), then text pipeline; then prosody features as an extra signal on a consented dataset.
- **Decision rule.** Add a modality only if macro-F1 improves >= 5 points over text-only and calibration does not worsen.

### EXP-21 Quantum classifier (pre-set rules, already in `QUANTUM_WORKSTREAM.md`)
- Q1 result: negative. Q1b and Q1c run under the criteria written before the runs. Nothing quantum enters the product unless it beats the classical baseline under those rules.

### EXP-22 Does the multi-agent task system complete work reliably?
- **Method.** Run 10 real project tasks through: (A) one agent, no gate; (B) the orchestrator with verification gate and evidence rules.
- **Metrics.** Share of tasks truly done (checked by an independent test); rework rate; time per task; escalations.
- **Decision rule.** Keep the system if B completes >= 20 percentage points more tasks correctly, or equal tasks with less rework; otherwise simplify.

### EXP-25 Self-improvement loop on a toy model (teaching)
- **Method.** nanoGPT-scale model on a small text set; an agent proposes one change per round; keep only if validation loss improves and tests pass; revert otherwise.
- **Metrics.** Validation loss and perplexity over rounds; reverted changes.
- **Decision rule.** No effect on EQ. Success is that the loop works and you understand it; extending it to EQ components needs its own card.

---
## Experiment order (follows file 05)
S0 none. S1: EXP-04, EXP-24 (drafting). S2: EXP-05, EXP-06, EXP-03. S3: EXP-01, EXP-02, EXP-13. S4: EXP-10, EXP-11, EXP-12, EXP-17. S5: EXP-07, EXP-08, EXP-09, EXP-14, EXP-15, EXP-16, EXP-26, EXP-27. S6: EXP-22, EXP-23. S7: EXP-18, EXP-19, EXP-20, EXP-21, EXP-25.
