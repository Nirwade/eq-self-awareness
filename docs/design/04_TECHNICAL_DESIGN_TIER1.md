# Level 3b: Technical design, Tier 1 modules (needed for the paper and demo)

Each card: **Plain words / Why / Inside / Technology and alternatives / Talks to / Verify.** Numbers marked (start) are starting values the experiments tune. Experiment ids point to file 06.

---
## M01 Core (signals, bus, clock, uncertainty)
**Plain words.** The shared vocabulary that lets separate modules fit together without knowing about each other.
**Why.** Without it every module invents its own data shape and each connection is custom work.
**Inside.**
1. `Signal(kind, payload, source, strength 0..1, polarity -1/0/+1, timestamp)`: the smallest unit. Strength is confidence, importance or activation. Polarity says supports / opposes.
2. `Link(src, dst, weight -1..1)`: positive attracts (supports), negative repels (conflicts).
3. `Module`: declares which signal kinds it accepts and returns new signals from `handle`.
4. `Bus`: delivers a signal to every accepting module, queues their outputs, stops chains longer than a hop limit (loop guard).
5. `Clock`: one injectable time source so expiry and "separate days" are testable.
6. `Distribution`: turns evidence scores into probabilities, always keeping an "unknown" share that shrinks as evidence grows: `P(s) = score_s / (sum scores + U)`, `U = 1` (start).
7. `band_for(p)`: unknown / low (<0.4) / medium (<0.65) / high.
**Technology.** Plain Python dataclasses, a synchronous in-process bus. *Alternatives:* asyncio queues, Redis, Kafka, actor frameworks (Ray). Rejected for now: one user, one machine, and we need deterministic tests. Revisit only if M26 runs several threads in parallel (async at that point).
**Talks to.** Everything in the product plane.
**Verify.** Unit tests (prototype has them): bad values rejected, order of delivery, loop blocked, unknown share shrinks with evidence.

---
## M02 Safety gate
**Plain words.** A checker on both doors: what comes in, what goes out.
**Why.** Emotional topics carry real risk. Safety cannot depend on the language model behaving.
**Inside.**
1. *Input check:* match crisis patterns (self-harm, suicide, abuse, violence) from a human-reviewed list. Severity levels: none, concern, urgent.
2. *Optional second opinion:* a local model may **propose** a severity and can raise it; it never lowers it alone. Lowering happens only on the person's own clear answer, one step at a time (D-086).
3. *Output check:* block or rewrite diagnoses ("you have depression"), medication advice, certainty about inner states, leaks of restricted memories.
4. *Actions:* `allow`, `allow + notice` (points to human help), `rewrite`, `block with a fixed message`.
5. Urgent input skips normal generation: a fixed, reviewed message is returned and the event is logged (no content stored beyond the flag). Resource entries in that message come from the crisis resource service (file 13).
**Technology.** Rules and word lists first. *Alternatives:* LLM-only judge (not guaranteed, varies run to run); hosted moderation APIs (send personal text out, breaks the local-only rule); fine-tuned classifier (needs labelled crisis data, which is sensitive; later).
**Talks to.** Interface in, M26, output path. Wording is approved by a human before release.
**Verify.** EXP-24 (red-team list): zero missed crisis phrases on the list; false-alarm rate under 5% (start).

---
## M03 Consent and permissions
**Plain words.** A ledger of what the person allowed, which they can take back.
**Why.** Storing, training and connecting to apps are different permissions; none should be assumed.
**Inside.** `check(ns, scope, action) -> allowed | needs_confirm | denied`. Default is **deny**. Scopes: `store_memory`, `use_in_training`, `connect:<app>`, `desktop_control`. Grants can expire or be revoked; revocation applies to the very next call. Every check is logged.
**Technology.** SQLite table (file 03 section 3.6) and a pure function. *Alternatives:* policy engines (OPA, Casbin): more power than needed.
**Verify.** Tests: default deny; revoke takes effect immediately; no code path adds to the training manifest without consent.

---
## M06, M07 Memory store, retrieval and ranking (built)
No design change. Reused as is: relevance gate of 100, ranking = relevance x (0.7 + 0.3 x boost), boost from importance and ACT-R accessibility (D-062); expiry, `start_time`, idempotency, audit. Additions are only new tables (file 03) and one new retrieval option, `as_of` (a time filter for "what did we discuss yesterday"), from the backlog.

---
## M08 Write path
**Plain words.** Decides what to remember from each message: add, update, delete, or nothing.
**Why.** "Remember, correct, forget" is the paper's core claim, and it depends entirely on this step being right.
**Inside.**
1. *Candidates:* the local model extracts facts as JSON `{subject: user|other, slot, value, durable: true|false, time}`; every value must appear in the message text (substring check) or the candidate is dropped.
2. *Neighbours:* ask M07 for the closest stored memories to each candidate.
3. *Classify* add / update / delete / none with the best measured combination (WRITE_PATH_EVAL, candidate C2): a logistic classifier on embeddings plus pair signals (cosine, reranker, NLI); a delete is chosen if the base classifier says delete.
4. *Safeguards:* facts about other people are not stored as the user's; passing remarks (`durable=false`) become `none` or short-lived; a delete needs explicit wording or a confirmation; an update keeps the old version.
5. *Write* through `MemoryService` with an idempotency key (message id + slot), so a retry never double-writes.
**Technology.** Logistic regression in numpy on nomic embeddings (already built, B4). *Alternatives measured:* Llama 3.1 8B zero-shot macro-F1 0.675; 12-shot 0.711; B4 0.834; B4 + signals 0.846; C2 0.864 (synthetic test, 344 examples). A quantum circuit scored worse than classical baselines (Q1, negative). C2's selection was made after seeing test scores, so it is a candidate, not a result.
**Talks to.** M07 (neighbours), M06 (writes), M21 (graph updates), M10 (deletes).
**Verify.** EXP-04 (fresh data, hard rules for keep or reject).

---
## M09 Consolidation and forgetting
**Plain words.** Housekeeping: merge repeats, let unimportant things fade, expire temporary things.
**Why.** Without it memory grows noisy and retrieval gets worse.
**Inside.**
1. *Expire:* memories past `expires_at` become archived (or deleted per lifetime rule). Retrieval re-checks expiry at read time, not only at cleanup.
2. *Find near-duplicates:* same kind, cosine >= 0.92 (start), and NLI entailment in both directions.
3. *Merge:* keep the oldest id, add a version, add support counts, link all evidence.
4. *Compress:* old episodic memories may be summarised into one semantic memory **only** with source links; originals are archived, not erased.
5. *Fade:* accessibility below the cleanup threshold lists the memory for the user; nothing is deleted automatically.
6. Protected memories (identity, goal) are never merged away or faded below their floor.
**Technology.** Cosine plus NLI (the xsmall DeBERTa NLI model is already in `data/models`). *Alternatives:* MinHash (misses paraphrase), LLM judge (slow, costs tokens), HDBSCAN clustering (more machinery than needed at personal scale).
**Verify.** EXP-05: wrong-merge rate at most 1%.

---
## M10 Deletion propagation
**Plain words.** When something is deleted, it is gone everywhere, and we can prove it.
**Why.** A deletion that only reaches one table breaks the privacy promise.
**Inside.**
1. A **registry** of layers, each with `delete(memory_id) -> report`: records and version text, embeddings and index, graph evidence, summaries (marked stale then regenerated), turn text (if requested), training manifest (flag, and mark retraining needed if used), caches.
2. Run all layers in one ordered pass; record each report in the audit (fixed reason only).
3. **Sweep:** search every layer for a fingerprint of the deleted text (hashed n-grams) and fail loudly if any hit remains.
**Technology.** Registry plus sweep. *Alternative:* broadcast an event and trust listeners: a missed listener means silent leakage, so rejected.
**Verify.** EXP-06: binary pass or fail.

---
## M11 Person model
**Plain words.** What we believe about the person, in three layers, each belief with its evidence.
**Why.** Without it a bad day becomes "you are an anxious person". The plan's rule: a temporary state is never identity.
**Inside.**
1. **Layers:** *stable* (values, long-term traits), *evolving* (goals, habits, interests), *current* (mood, workload, today's priorities).
2. **Claim:** `key, value, polarity, alpha, beta, first_seen, last_confirmed, distinct_days, context, source`.
3. **Update (Beta posterior):** supporting evidence on a **new day** adds weight to alpha (user stated 1.0, observed 0.5, AI inferred 0.25); contradicting evidence adds to beta. Repeats on the same day count once. Confidence = alpha / (alpha + beta).
4. **Promotion:** current to evolving after 3 distinct days within 14 days and confidence >= 0.65 (start). Evolving to stable only after at least 3 months, 10 distinct days, **and user confirmation**. The AI alone cannot make a stable claim.
5. **Demotion:** confidence below 0.4 makes the claim `superseded`; a new row records the change; history stays.
6. **Contexts:** a claim can narrow ("prefers calls, except when tired") instead of being replaced.
7. Current-state claims expire in days.
**Technology.** Beta-Bernoulli counting. *Alternatives:* Bayesian networks (need a hand-built structure), LLM-judged consistency (not reproducible), plain counters (no uncertainty). The prototype's day-count rule is the simplest case of this.
**Talks to.** M12 (pattern check), M18 (claims from outcomes), M19 (preferences), M21.
**Verify.** EXP-03 thresholds: false-promotion at most 2%, recall at least 80% (start).

---
## M12 Self-awareness (five steps, then one pipeline)
**Plain words.** Notice what is going on, work out the state, guess why, judge what it does to thinking, and adjust the reply.
**Why.** This is the behavioural objective for "self-awareness" and the first thing the paper must show works.
**Inside, step by step.**
1. **Observe.** Normalise the message. Find emotion cues with negation ("not stressed") and intensifiers ("very"). v1 uses word lists (prototype). v2 asks the local model for JSON cues; every cue's text span must exist in the message. Attach context (time, topic) and up to 5 retrieved memories.
2. **Recognize.** Score each state: sum of cue strength, x1.5 if the person said it about themselves ("I feel"). Convert with `Distribution` (unknown share included). Label = top state; band from its probability; source = `user_reported` or `ai_inferred`. No cues means `unknown`.
3. **Analyze.** Propose up to 3 causes from: topic words in the message, overlapping retrieved memories, graph links (later). Score = 0.5 x evidence count (normalised) + 0.3 x recency + 0.2 x prior from person claims. Confidence is at most `medium` from one message. No evidence means no cause.
4. **Evaluate.** Look up how this state tends to affect reasoning and behaviour (table first, psychology knowledge base later with evidence labels). Ask M11 whether it is a pattern (distinct days). Output `Impact`.
5. **Adjust.** A rule table maps (state, band, pattern, source) to a `ResponsePlan`: tone, max words (50 / 100 / 500), check-in first, hedge, ask-to-confirm, rules. The plan becomes a short prompt fragment and a post-check (word limit, no diagnosis).
6. **Pipeline.** The five modules are connected on the bus. A test shows the pipeline result equals calling the five by hand.
**Technology.** Python, local Llama 3.1 8B with JSON output for v2. *Alternatives:* one big "analyse the emotion" prompt (cannot test or improve steps separately); fine-tuned emotion classifier (needs labelled data; tested in EXP-01); hosted APIs (not local).
**Talks to.** M07, M11, M13, M19, M24, M02.
**Verify.** Unit tests per step; EXP-01 (recognition), EXP-02 (causes), EXP-13 (end-to-end).

---
## M13 Affect model
**Plain words.** A careful record of emotional estimates, never presented as fact.
**Why.** Plan rule: store evidence, source, timestamp and confidence; user-reported and AI-inferred are kept apart; the user can correct.
**Inside.** Each estimate is a row (file 03, 3.2). Bands only: low, medium, high, unknown. A user correction is stored beside the estimate, never over it. A per-day summary (most frequent state with its band) feeds M11. Estimates expire for use in advice after 48 hours (start) unless re-supported.
**Technology.** SQLite tables; calibration measured with Brier score and expected calibration error. *Alternative:* a numeric valence-arousal score: false precision, rejected.
**Verify.** EXP-01 includes calibration.

---
## M18 Outcome and dual reward
**Plain words.** After advice, find out what the person did and whether it worked, and learn from the gap between what we expected and what happened.
**Why.** A thank-you is not success. Missing feedback is not failure. Learning must use real results.
**Inside.**
1. Every recommendation opens a `recommendations` row (expected value from M19).
2. **Match** later messages to open recommendations (embedding similarity, time window, topic).
3. **Extract** outcome statements with the local model (JSON; fallback is `unknown`).
4. **Store two things separately:** subjective (rating or signals like "thanks") and objective (`task_completed`, `goal_progress`, `problem_recurred` with success / partial / failure / unknown).
5. **Learn (delta rule):** `delta = R - V`, `V <- V + alpha_eff x delta`, where `R` is 1 / 0.5 / 0 for success / partial / failure (unknown: no update), `alpha_eff = clip(alpha0 x (1 + k x |delta|), 0, 0.5)`, `alpha0 = 0.1`, `k = 1` (start). Surprises teach more, but bounded. The same is done for the subjective value with `R = (rating - 1) / 4`.
6. Flag **sycophancy risk** when the subjective value is high and the objective value is low.
**Technology.** Delta rule (Rescorla-Wagner style) on a small table. *Alternatives:* contextual bandits (LinUCB, Thompson sampling) once there are many contexts; deep RL (PPO): needs far more data than one person provides; LLM-scored outcomes: not reproducible.
**Verify.** EXP-10, EXP-11.

---
## M19 Decision engine
**Plain words.** Picks what to recommend and says how sure it is.
**Why.** Advice should reflect this person's history, not general advice.
**Inside.**
1. Candidate actions from a small library per context (prioritise, break down, pause, ask for help, postpone, reframe, ...); the model may add a candidate, which must be tagged as new.
2. Score each: `V_objective` + a small exploration bonus `c x sqrt(ln N / n)` (start `c = 0.2`), only for low-stakes actions.
3. Adjust for person claims (preferences), constraints (time, from M15) and safety filters.
4. Return the top action with reasons (evidence ids) and uncertainty. If `n` is small: say "I haven't seen what works for you yet".
**Technology.** UCB-style scoring over a table. *Alternatives:* free-form LLM advice (cannot learn from outcomes), full RL.
**Verify.** EXP-10, EXP-13.

---
## M20 Verification layer
**Plain words.** Before a reply goes out, check its claims against what we actually know, and say "I don't know" when we do not.
**Why.** Language models sound sure when they are guessing. Sounding convincing is not accuracy.
**Inside.**
1. Split the draft into claims (sentences that state a fact or something about the person).
2. For each, retrieve evidence from personal memory (M07) or the knowledge base (M22).
3. Score support with the local NLI model and the reranker (both already in `data/models`): `supported`, `unsupported`, `contradicted`.
4. Policy: contradicted means remove or fix; unsupported personal claim means hedge or ask; very low retrieval confidence means abstain with "I don't know".
5. Keep a log of every removed claim (for the experiment).
**Technology.** NLI plus reranker. *Alternatives:* LLM-as-judge (slow, tends to favour its own text; kept only as a secondary check), token log-probabilities (they measure token choice, not truth), citations only (does not check them).
**Verify.** EXP-12: catch at least 85% of planted false claims with at most 10% false rejections (start).
