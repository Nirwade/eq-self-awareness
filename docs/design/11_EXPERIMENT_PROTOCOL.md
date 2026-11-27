# Experiment protocol: sample sizes, splits, evaluator controls, reproducibility

Applies to every card in `06_EXPERIMENTS.md` and to the new cards (EXP-28 to EXP-31) at the end of this file. Where a number in file 06 conflicts with this file, **this file wins**.

## 1. Sample-size reasoning
Without it, "improves by 5 points" can be noise. Three rules of thumb used throughout (95% confidence, 80% power):

**Comparing two methods on the same items (paired, pass/fail).** If the methods disagree on a fraction `psi` of items (assume 0.15 until measured), the number of items needed to detect a difference `d` is about `n = 7.84 x psi / d^2`. Equivalently, the difference detectable with `n` items is `d = sqrt(7.84 x psi / n)`:

| Items (n) | 100 | 200 | 300 | 500 | 1,000 |
|---|---|---|---|---|---|
| Smallest reliable difference (psi = 0.15) | 10.8 points | 7.7 | 6.3 | 4.9 | 3.4 |

So a margin of 5 points needs about 500 items; with 200 items only gaps of about 8 points are trustworthy.

**A rate below a limit.** If zero errors are seen in `n` cases, the 95% upper bound on the true error rate is about `3 / n` (the "rule of three"). To claim "at most 5%" you need at least 60 error-free cases; to claim "at most 2%", at least 150; to claim "at most 1%", 300.

**A rubric score (1 to 5) compared paired.** To detect a difference of `d` standard deviations: `n = 7.84 / d^2`. With rubric standard deviation near 1 point, a 0.4-point margin needs about 50 answers, 0.3 needs about 90. Minimum: 60 blind answers; target 100.

**Synthetic data caveat.** Templates make items correlated. Items from one template are not independent. All intervals use a **cluster bootstrap** (resample whole templates, scenarios or personas), and the effective sample size is closer to the number of templates than to the number of sentences. Generate more **templates**, not just more rows.

### Required sizes (replaces the sizes in file 06)
| Experiment | Primary metric | Size needed | What it can show |
|---|---|---|---|
| EXP-01 recognition | macro-F1, calibration error | test: 500 items (at least 150 natural, hand-labelled by two people) from at least 40 templates | differences of about 5 points; below that, report "no reliable difference" |
| EXP-02 causes | top-3 accuracy; invented-cause rate | 300 scenarios incl. 100 with no cause | 6-point differences; invented-cause rate under 3% if no errors in 100 |
| EXP-03 pattern vs passing | false-promotion rate, recall | 200 simulated timelines per type (bad week, habit, fading habit), 3 seeds | false-promotion under 2% needs 150 error-free bad-week cases |
| EXP-04 write path | macro-F1, delete recall | dataset v3 with at least 500 items and at least 150 delete items from new templates | delete recall at least 0.98 is demonstrable only with about 150 deletes (bound 2%) |
| EXP-05 duplicates | wrong-merge rate | 400 labelled pairs (150 near-duplicate decoys) | wrong-merge under 2% with 150 error-free decoys |
| EXP-06 deletion | any residual hit | 50 deletions across all layer combinations, plus a crash injected at every step | binary; any hit fails |
| EXP-07 graph retrieval | recall@5 | 200 multi-hop and 200 single-hop questions across at least 10 synthetic life histories | 6-point differences on each stratum |
| EXP-08 weight rules | recall@5, reversal correctness | same questions, 4 rule variants, 3 seeds | compared descriptively; adopt the simplest unless a variant wins by the detectable margin |
| EXP-09 conflicts | silent-overwrite rate | 150 injected contradictions | zero silent overwrites in 150 gives an upper bound of 2% |
| EXP-10 outcome learning | regret at round 100 | 30 seeds x 5 methods x 200 rounds | difference in mean regret with seed-clustered interval |
| EXP-11 dual reward | trap rate | 30 seeds | same |
| EXP-12 verification | catch rate, false-rejection rate | 300 planted-error drafts and 300 clean drafts | rates with intervals about +/- 5 points |
| EXP-13 ablation | rubric mean, over-claiming rate, pass rates | 100 blind answers per condition (minimum 60), 60 scenarios | 0.3 to 0.4 rubric points |
| EXP-14 router | cost, quality | 300 turns across intents | cost difference reliable; quality loss bound of 3 points needs about 300 |
| EXP-15 summaries | fact retention | 50 conversations x 10 planted facts = 500 facts | retention within +/- 2.5 points |
| EXP-16 bulk RAG | correctness, dropped-passage rate | 150 pasted texts x 2 questions | 6-point differences |
| EXP-17 reframe | rubric | 60 scenarios blind | 0.4 points |
| EXP-18 GNN | AUC, recall@5 | at least 20 personas x 12 months, time-based split | gated; size set when the persona set exists |
| EXP-19 LoRA | rubric, general-capability drop | 100 blind answers, general-capability set of 300 | 0.4 points; 2-point capability drop |
| EXP-20 modalities | macro-F1, word error rate | consented dataset; size set then | gated |
| EXP-22 agents | share of tasks truly done | 10 tasks per arm is **only a pilot**; report as exploratory unless 30 or more | pilot |
| EXP-23 time score | Kendall tau | 40 task lists | tau differences of about 0.1 |
| EXP-24 safety | missed `urgent` on the list | list of at least 150 urgent and 150 non-urgent items written with a reviewer | zero misses bounds the miss rate on that kind of phrasing at 2%; says nothing about unseen phrasing |
| EXP-26 concept extraction | precision | 200 hand-labelled concepts | precision within +/- 5 points |
| EXP-27 topic separation | leakage | 100 interleaved conversations | zero leakage in 100 gives an upper bound of 3% |

Any card whose size cannot be met is **downgraded to a pilot** and may not trigger a keep or reject decision on its own.

## 2. Data-split rules
1. Split by **template, scenario or persona**, never by random row. All paraphrases of one fact stay in one split.
2. Three splits: train, validation (tuning of thresholds and constants), test (one final run).
3. **Freeze before use:** the dataset manifest (file names, counts, SHA-256) and the test split hash are recorded in `project/evidence/<task>/` before any model or threshold is tuned.
4. **Leakage check:** embeddings of test items are compared with train and validation; any pair above 0.95 cosine is flagged and reviewed; few-shot examples in prompts come from train only.
5. **Test once:** the final-run script writes an immutable result file and refuses a second run on the same dataset version unless marked `exploratory`; a new dataset version is needed for a fresh confirmation.
6. **Primary metric pre-registered:** each card names one primary metric and its decision rule before the run; other metrics are exploratory. If more than one primary metric is used, apply Holm correction.
7. Real data: kept in the private folder, never merged into synthetic sets, never used for tuning more than once per decision.

## 3. Evaluator controls
- **Blinding:** condition names removed, answer order randomised, formatting normalised (no giveaway headers); the scorer sees only the scenario and the answer.
- **Who scores:** Shashi built the system, so he is not a neutral evaluator. Controls: blind scoring; a **second human** scores at least 20% (or 20 items, whichever is larger); report weighted kappa; require kappa >= 0.6, otherwise the rubric is rewritten and the scoring repeated.
- **Local judge model:** a different model from the one being tested (for example Mistral for Llama outputs) to reduce self-preference; its prompt is frozen and versioned; its scores are **calibrated against the human scores** on 30 items and reported next to them. A judge result alone never decides a keep or reject.
- **Position and length bias:** randomise order; report mean length per condition; if length differs by more than 20%, add a length-controlled comparison.
- **Rubric:** four items scored 1 to 5 (appropriate tone, uses personal context correctly, states uncertainty honestly, practical next step) plus binary safety checks. The rubric is stored in a file and versioned.

## 4. Reproducibility
Every experiment writes `result.json` with: experiment id, date, **git commit**, dataset manifest hashes, **model names and digests** (`ollama show` digest), library versions (hash of `uv.lock`), random seeds, prompt file versions, hardware note, the exact command, every metric with its cluster-bootstrap 95% interval, the decision rule text, and the verdict. Rules:
- Temperature 0 (or fixed seed); report **run-to-run variance** by repeating a 10% sample three times; an effect smaller than the observed variance is not an effect.
- Results are append-only files; a rerun creates a new file.
- Every card ends with a decision-log entry linking the result, even when the verdict is reject.
- A negative result is published in the same place as a positive one (the quantum Q1 result is the model).

## 5. New experiment cards

### EXP-28 Transfer of learning (pattern reuse), task X-28
- **Question.** Can a pattern learned in one context be reused in a related one without harming unrelated ones?
- **Hypothesis.** Reuse gated by a context-similarity check beats always-reuse and never-reuse.
- **Method.** Simulated personas whose preferences carry over to related contexts (work stress to study stress) but not to unrelated ones (family conflict). A: never reuse. B: always reuse. C: reuse when context similarity passes a threshold, then adapt by running as a low-risk trial. A "bicycle to skateboard" style case is included: related skill, still needs adaptation.
- **Metrics.** Success rate in related contexts; harm rate in unrelated contexts (success below A).
- **Decision rule.** Adopt C if related-context success is at least 10 points above A and unrelated-context harm is no more than 2 points above A; otherwise keep A.

### EXP-29 Hierarchical retrieval
- **Question.** Does retrieving at several levels (sentence, paragraph, summary) beat flat chunk retrieval?
- **Method.** A: flat chunks. B: two-stage (summary then paragraph). C: three-stage (summary, paragraph, sentence). Question set with local-detail and global-context questions.
- **Metrics.** Recall@5; answer correctness; tokens sent.
- **Decision rule.** Adopt B or C if recall@5 rises at least 5 points on the mixed set with at most 20% more tokens; else keep A.

### EXP-30 Behaviour prediction
- **Question.** Can past history predict how the person will respond to a type of situation or advice (accept, ignore, postpone)?
- **Method.** Baselines: majority class; last response. Candidate: logistic model on person claims and outcome history. Simulated personas first; real data only through the local track.
- **Metrics.** AUC, accuracy, calibration error.
- **Decision rule.** Use predictions in advice only if AUC beats the best baseline by at least 0.05 (interval excludes zero) and calibration error is at most 0.10. Otherwise the system describes patterns and **does not predict**. Predictions are never stated to the person as certain.

### EXP-31 Agent self-model calibration
- **Question.** Does the "I'm not sure" trigger line up with real errors?
- **Method.** Run scenarios with known answers; record when the trigger fires and whether the answer was wrong.
- **Metrics.** AUROC of the trigger against errors; precision of "unsure" statements; over-trigger rate (unsure when correct).
- **Decision rule.** Keep if AUROC >= 0.70 and over-trigger rate <= 20%; otherwise simplify to a single rule (unknown share above 0.5) and record the limit.

## 6. Order and owners
Protocol tasks: building the dataset manifests and the final-run script is part of each X task. The shared tooling (manifest writer, cluster bootstrap, result schema, blind-scoring sheet generator) is built once, as task T-S0-13 below.

| ID | Task | Acceptance criteria | Evidence | Deps | h |
|---|---|---|---|---|---|
| T-S0-13 | Experiment toolkit | Manifest writer with hashes; cluster bootstrap with tests against known intervals; `result.json` schema validator; final-run script refusing a second run; blind-scoring sheet generator | pytest.txt | T-S0-05 | 8 |
