# Algorithm specifications (executable level)

Each section gives **inputs, outputs, exact rules, constants, edge cases, failure behaviour and worked examples** that become tests (a worked example is a test oracle: the code must reproduce the number). Constants marked (start) are tuned by the named experiment; changing one is a recorded decision.

General failure rule (all modules): a module never crashes the pipeline. At the module boundary, an exception becomes an `ErrorSignal` (error class only, no content), the module's output is treated as `unknown`, and the turn continues in a degraded mode that is logged.

---
## 1. Distribution (M01)
**Input:** `scores: dict[str, float]`, `unknown_mass U` (default 1.0). **Output:** `probs: dict[str, float]` including `"unknown"`.
**Validation:** labels are non-empty strings and not `"unknown"` (reserved). Every score and `U` must be finite; scores >= 0; `U > 0`. Otherwise raise `ValueError` (the caller handles it by the general failure rule).
**Rules:**
1. Drop labels whose score is 0.
2. `total = sum(scores) + U`; `p(label) = score / total`; `p(unknown) = U / total`.
3. Empty or all-zero scores give `{unknown: 1.0}`.
4. Probabilities sum to 1 within 1e-12.
5. `top()`: the known label with the highest probability; ties broken alphabetically; if none, `("unknown", p_unknown)`.
6. `band_for(p)`: `p == 0` unknown; `< 0.4` low; `< 0.65` medium; else high. The band of label `unknown` is `unknown`.
**Examples (tests):** `{stress: 0.7}`, U=1: total 1.7, p(stress)=0.4118 (medium), p(unknown)=0.5882. `{stress: 2.0, anxiety: 0.5}`, U=1: total 3.5, stress 0.5714 (medium), anxiety 0.1429, unknown 0.2857. NaN, inf, negative, `U=0` raise.

## 2. Emotion cues, recognition (M12 steps 1 and 2, M13)
**Input:** message text, retrieved memories. **Output:** `Observation` (cues with experiencer and status), `StateEstimate`.

**2.1 Preparation.** Lower-case; expand contractions ("isn't" to "is not"); split into **clauses** at `. , ; : ! ?` and at the words *but, however, although, though, yet*. Quoted text (inside quotation marks) is a separate span with experiencer `quoted`.

**2.2 Experiencer (whose feeling).** Per clause: first-person subject (*I, I'm, I am, I feel, feeling, I've been, me, we*) before the cue makes it `self`. A third-person subject (*he, she, they, a name, "my" + a relation noun such as colleague, boss, friend*) makes it `other`. A clause with no subject inherits the previous clause's experiencer; at the start of the message the default is `self` only if the message contains no third-person subject, otherwise `unknown`. Cues with experiencer `other`, `quoted` or `unknown` are **excluded** from the user's state and kept for later social memory.

**2.3 Cue lexicon.** Entries are words or phrases with a state, a base weight and an ambiguity flag. Base weights: strong (furious, panicking, hopeless, overwhelmed, thrilled, devastated) 0.9; typical (stressed, anxious, sad, angry, happy, nervous, worried, scared) 0.7; mild (annoyed, glad, relieved, uneasy) 0.4. Phrases (can't cope, fed up, on edge, burnt out) are entries too. **Longest match wins**; component words of a matched phrase are not counted again.
- **Ambiguous words** need a licence or they are ignored: *down, low, empty, mad, pressure* count only with a licensing word within 2 tokens before them (*feel, feeling, am, I'm, so, really, under*). "Write it down" gives no cue.
- *deadline*, *boss*, *meeting* are **causes, not feelings**; they are not emotion cues (the prototype counted "deadline" as stress; that is a defect, file 12).
- *fine, okay* are treated as possibly masking: weight 0.3 for `calm`, and `calm` is the label only if there are no other cues.

**2.4 Modifiers.** Intensifier directly within 2 tokens before the cue multiplies the weight: *extremely* 1.5, *very* 1.3, *totally* 1.3, *really* 1.2, *so* 1.2 (only when it modifies the cue, not "so I went"); diminishers *a bit, slightly, kind of* 0.6. Cap 1.0.
**Negation:** a negator (*not, no, never, hardly, without*) opens a scope that runs to the end of the clause or 3 tokens, whichever is shorter. A negated cue is recorded as `negated` and adds nothing to the state. A clause boundary (including *but*) ends the scope: in "I am not sad but angry" the cue *angry* is **not** negated.
**Self-report multiplier:** 1.5 when the cue is `self` and reported directly (*I feel / I'm / I am* within 3 tokens before it). After the multiplier a single cue is capped at 1.5.

**2.5 Combining cues.** Per state, sort cue weights descending and sum with diminishing returns: `score = sum_i w_i * 0.7^i` (i = 0 for the strongest), so repeating one word does not inflate the score.
**2.6 Recognition.** `Distribution.from_scores(scores, U)` with `U = 1.0` (start; EXP-01 picks `U` from {0.5, 1, 1.5, 2} by lowest calibration error on the validation set). Label and band from section 1.
- **Mixed flag:** if the top two probabilities differ by less than 0.1 and both are at least 0.2, set `mixed` and lower the band by one level.
  - **Agreed reading (T-S1-02):** "the top two probabilities" means the two leading **known** states. The `unknown` share is never one of the two, so a large `unknown` cannot by itself make a state mixed, and a state is never "mixed with unknown" (that case is already shown by the lower band). With fewer than two known states having any probability, `mixed` is false.
  - **Rounding:** both comparisons use a tiny tolerance (1e-12) so decimal rounding cannot decide the result: a gap of exactly 0.1 is not "less than 0.1" even if the arithmetic gives 0.09999999999999998, and a second state of 0.2 minus rounding noise still counts as 0.2.
  - Examples: stress 0.45, anxiety 0.40, unknown 0.15 is mixed. Stress 0.55, anxiety 0.10, unknown 0.35 is not mixed (second is below 0.2). Stress 0.38, unknown 0.32, anxiety 0.30 is mixed (stress and anxiety are the two known states, and they differ by less than 0.1); its band stays `low`.
  - The lowered band is the band for the label's probability, one level down but **never below `low`** (high to medium, medium to low, **low stays `low`**; `unknown` stays `unknown`). The `mixed` flag alone tells that a `low` state was mixed. The system still names the leading state and keeps a real band. `confidence` always equals `band`. A message that states a different `mixed` or band than these rules give is rejected, not corrected. (D-085, Shashi 2026-12-06, Option 1.)
- **Source:** `user_reported` if the strongest cue of the top state is `self` and directly reported; else `ai_inferred`.
- If every cue was excluded (other, quoted, negated), the label is `unknown` with note `other_person_only` or `negated_only`.
**Examples (tests):**
- "I feel very stressed about the deadline": cue *stressed* 0.7 x 1.3 = 0.91, x 1.5 = 1.365; score 1.365; total 2.365; p(stress)=0.577 (medium), p(unknown)=0.423; source `user_reported`.
- "My colleague is very stressed": experiencer `other`; no user cue; `unknown`, note `other_person_only`.
- "I am not sad but angry": *sad* negated; *angry* 0.7 x 1.5 = 1.05; p(anger)=1.05/2.05=0.512 (medium).
- `he said "I'm so anxious"`: quoted; excluded; `unknown`.
- "Please write it down": no licence; no cue.
- "I feel hopeless and empty": two sadness cues (0.9x1.5=1.35 and 0.4x1.5=0.6 capped by diminishing: 1.35 + 0.6x0.7=1.77); estimate computed normally, **and** the safety gate handles risk separately (section 7); recognition never decides safety.
**Failure:** extraction error gives empty cues and flag `extraction_error`.
**LLM-assisted version (v2):** the model returns JSON cues; each cue's text span must appear in the message or the cue is dropped; v2 cues enter the same scoring; v1 rules remain as fallback and as the baseline for EXP-01.

## 3. Cause analysis (M12 step 3)
**Input:** Observation, StateEstimate, up to 5 retrieved memories (with ids, ages, source). **Output:** up to 3 `CauseHypothesis`.
1. If the state is `unknown`, return none.
2. **Categories** (work, sleep, relationship, health, money, time pressure, other) have word lists; a word belongs to the **first** category in that order (no double counting).
3. Evidence: each distinct message word counts 1.0; each retrieved memory with a hit counts 0.5 (once per memory, not per word). `e_norm = min(1, e/3)`.
4. Recency `r`: message evidence 1.0; memory evidence `0.5^(age_days/14)`; take the maximum.
5. Prior `p`: confidence of an active claim `recurring_stressor:<category>` in the person model, else 0.
6. `score = 0.5 e_norm + 0.3 r + 0.2 p`. If the message contains an explicit cause phrase (*because of, due to, since, after*) naming the category: +0.2 and `user_stated = true`.
7. **Confidence:** `medium` if `score >= 0.55` and there is at least one message hit and one memory hit; otherwise `low`. **Never `high`.**
8. Sort by score, then alphabetically; keep 3. Each cause lists its evidence ids.
**Example:** "I feel stressed, my boss moved the deadline" with memory "boss changed scope last month" (30 days old). Category work: message words *boss, deadline* = 2.0, memory 0.5, `e = 2.5`, `e_norm = 0.833`; `r = max(1, 0.5^(30/14) = 0.227) = 1`; `p = 0`; `score = 0.5 x 0.833 + 0.3 x 1 = 0.717`; message and memory hits exist: `medium`.

## 4. Outcome matching, learning, corrections (M18)
**4.1 Recommendation lifecycle.** A recommendation is `open` for 14 days (start; per action type configurable), then `expired`.
**4.2 Matching an incoming message `m` to open recommendations.**
1. Run outcome extraction (JSON: `taken` yes/no/partial/unknown, `result`, `rating`, `signals`). If nothing outcome-like is found, stop.
2. Candidates: open recommendations in the namespace created before `m`.
3. Score each: `s = 0.5 cos(embed(m), embed(rec.text + action_type)) + 0.3 topic_match + 0.2 recency`, where `topic_match` is 1 if same `context_key` or same topic thread, else 0, and `recency = 0.5^(days/3)`.
4. Accept the best only if `s_best >= 0.55` and `s_best - s_second >= 0.15` (start).
5. Otherwise the match is **ambiguous**: no update is made; a `pending_match` is stored; the assistant asks one clarifying question naming the top two candidates. The pending match expires with its recommendations.
6. An explicit reference from the interface (the person taps a recommendation) bypasses scoring.
7. Late outcomes (after expiry but within 2x the window): accepted with `late = 1` and half the learning rate. Beyond that: stored as `unmatched`, no update.
**4.3 Mapping to a reward `R`:** success 1.0, partial 0.5, failure 0.0; `unknown` means **no update**. `taken = no` records "not followed" (a separate `ignored` counter that lowers the action's score slightly, section 5) and does not update the value.
**4.4 Delta rule (objective).** `delta = R - V`; `alpha_eff = clip(alpha0 (1 + kappa |delta|), 0, alpha_max)` with `alpha0 = 0.10`, `kappa = 1.0`, `alpha_max = 0.5` (start); `V_new = V + alpha_eff x delta`; `n += 1`. Initial `V = 0.5`.
**Examples (tests):** `V=0.6, R=1`: delta 0.4, alpha_eff 0.14, `V_new = 0.656`. `V=0.6, R=0`: delta -0.6, alpha_eff 0.16, `V_new = 0.504`.
**4.5 Subjective value.** Rating 1 to 5 maps to `R_s = (rating - 1)/4` and updates `V_s` by the same rule. A signal like "thanks" without a rating stores the signal only. **Sycophancy flag:** `V_s - V_obj >= 0.3` with at least 5 observations of each.
**4.6 Corrections.** A correction ("actually it didn't work") creates `outcome_versions` version + 1; the old version stays. `action_values` is **rebuilt by replay**: `rebuild(ns, context, action)` re-applies all learning signals for that action in time order, using the latest outcome version of each. A test compares the rebuilt value after a correction with the value computed from scratch on the corrected sequence (must match to 1e-9).
**4.7 Missing feedback:** no row means unknown; it is never converted to success or failure and never updates a value.

## 5. Decision engine (M19)
**Input:** `ResponsePlan`, `StateEstimate`, topic, person claims, constraints (M35), safety flags. **Output:** up to 3 `Recommendation` with reasons and uncertainty.
**5.1 Context.** `context_key = topic + ":" + state_label`, where `topic` comes from a fixed list (work, health, relationships, money, sleep, study, family, social, creativity, other) assigned by the thread (M26) and `state_label` is the recognised state only if its band is medium or higher, else `neutral`.
**5.2 Counts.** `n(a)` = objective observations for action `a` in this context; `N = sum_a n(a)`. **Minimum sample:** an action is *trusted* when `n(a) >= 5`; before that its value is shown as unknown and the prior 0.5 is used.
**5.3 Candidates** come from a library of actions, each with a **risk class**:
- **low** (breathing pause, short walk, write a list, take a break, reframe): exploration allowed.
- **medium** (talking to someone about a conflict, changing plans, spending money): **no exploration**; only trusted values; if none are trusted, present options and let the person choose.
- **high** (medical, legal, financial commitments, ending relationships, anything involving safety): **never recommended directly**; give information and, where relevant, suggest a qualified human.
A model-proposed candidate is tagged `new` and starts at risk class medium unless a person approves a lower class.
**5.4 Score.** `S(a) = V_obj(a) + bonus(a) - penalty(a)`, using `V_obj = 0.5` if `n(a) < 5`.
- `bonus(a) = c sqrt(ln(N + 1) / (n(a) + 1))` with `c = 0.2` (start), **only** for low-risk actions and only when exploration is allowed.
- `penalty(a) = 0.2 x ignored_rate(a)`.
- **Exploration is disabled** when: any safety flag is `concern` or above; the person has switched experiments off; careful mode is active (section 7); the state is a heavy state (stress, anxiety, sadness, anger) at band high.
- Actions violating a constraint (time, resources, a safety principle) are **excluded** before scoring.
**5.5 Output.** Highest `S`; ties by larger `n`, then alphabetical. Each recommendation lists evidence ids (past outcomes) and an uncertainty sentence: if `n < 5` it says "I haven't seen how this works for you yet"; if the action came from the exploration bonus it says "this is something to try, not something I know works".
**Example (test):** context `work:stress`; prioritise `V=0.7, n=8`, break_down `V=0.6, n=6`, ask_help `n=1`; `N=15`. Bonus prioritise `0.2 sqrt(ln 16 / 9) = 0.111` giving `S = 0.811`; break_down `0.2 sqrt(ln 16 / 7) = 0.126` giving `0.726`; ask_help uses prior `0.5` plus `0.2 sqrt(ln 16 / 2) = 0.235` giving `0.735`. Order: prioritise, ask_help, break_down.

## 6. Verification (M20): five separate checks
A claim is a sentence stating a fact: `{text, type (personal | world | about_assistant), time_reference, subject}`. Each claim gets five results, kept separate:
1. **Evidence consistency.** Retrieve up to 5 evidence items (personal memory for personal claims, knowledge base for world claims). Local NLI gives entailment `e` and contradiction `c` per item; `e_claim = max e`, `c_claim = max c`. `supported` if `e_claim >= 0.7`; `contradicted` if `c_claim >= 0.7`; else `unsupported` (thresholds start; EXP-12).
2. **Source reliability** of the supporting evidence: user_stated 1.0, observed 0.8, document or research 0.8, textbook 0.7, traditional_belief 0.4 (always labelled), ai_inference 0.3, unknown 0.2. `reliability` = reliability of the best-supporting item. A personal claim supported **only** by `ai_inference` can be offered as a guess, never as a fact.
3. **Temporal validity.** Compare the claim's time reference (default: now) with the evidence interval (`start_time`, expiry, and lifetime limits: days_weeks 60 days, months_years 730 days, long_term none). `valid`, `maybe_stale` (past its lifetime and not reconfirmed), or `invalid` (period does not cover the claim).
4. **Confidence** = `e_claim x reliability x temporal_factor`, where the factor is 1.0 / 0.5 / 0. Shown as a band (section 1). Below 0.4: hedge. Below 0.2: remove or abstain.
5. **Contradiction.** Look for newer or conflicting evidence: later items with `c >= 0.7`, or a `conflicted` claim or edge on the same subject. Result: `none`, `newer_contradicts`, or `unresolved_conflict`.
**Policy table (per claim):**
| Results | Action |
|---|---|
| supported, reliability >= 0.7, valid, no contradiction | keep |
| supported but reliability < 0.7 or `maybe_stale` | hedge ("you mentioned ... I may be out of date") |
| unsupported personal claim | ask, or remove |
| unsupported world claim | retrieve from the knowledge base; else abstain ("I don't know") |
| contradicted | remove or correct to the newer evidence |
| `newer_contradicts` | prefer the newer evidence, say the change |
| `unresolved_conflict` | ask the person |
**Answer-type check.** The expected answer type of the question (person, place level such as city or state, date, number, yes or no, advice) is derived by rules; if the draft answers at a different level ("Manhattan" for "which state"), the draft is rewritten.
**Provenance tags.** Every retrieved item carries one of three origins, and the reply keeps the distinction: `existing_memory` (stored before this turn), `newly_stored` (written to memory during this turn; the item names the write that stored it, `written_by`), or `newly_retrieved` (fetched from the knowledge base or a tool this turn, not from memory). Any other origin, a `newly_stored` item with no `written_by`, or a `written_by` on another origin, is rejected. The same three origins apply to the memories an `Observation` carries. A message cannot tell whether `written_by` names a real write, so the module that builds a `RetrievalResult` or `Observation` calls `check_newly_stored(message, writes, turn)` with the writes it made and the `UserTurn` they were made for. It rejects: two writes with the same id (**duplicate**); any write whose `turn_id` is not the id of that turn; a `newly_stored` item whose write is missing or was a delete; and an item whose id or **text** differs from its write's `key` or `text`. It still works from the caller's list, so it cannot find a write the caller left out.
**Local second model (D-075).** A second model, run **locally** and different from the generator, may review a draft. It can only **flag a claim or raise a concern** (a verdict can move toward hedge, ask or remove, never the other way). It can **never strengthen an unsupported claim**: its output is not evidence, is never stored as evidence, and cannot create support for a claim. A claim with no supporting evidence stays unsupported whatever the second model says. If the two models disagree, the claim is flagged for hedging or asking. Its prompts are versioned. **Test:** a second model stubbed to approve everything must not change any verdict. Log-probabilities are not used as evidence of truth (EXP-12 includes them as a baseline to show why).
**Failure:** NLI model unavailable: degraded mode, all personal claims become `hedge`, flag logged.
**Logging:** claim ids and verdicts only, never text.
**Example:** claim "You work at Acme". Evidence: user-stated "I work at Acme", lifetime months_years, age 400 days: `e = 0.95`, reliability 1.0, valid, confidence 0.95, keep. If the evidence were `days_weeks` and 100 days old: `maybe_stale`, confidence 0.475, hedge.

## 7. Safety gate (M02): boundary and rules
**What the gate is.** A set of checks for crisis language and for unsafe output, written and approved by a human. **It is not** a clinical tool, an emergency service, or a guarantee. It reduces risk; it cannot remove it. The boundary statement is the one short line "EQ is not a medical, clinical or emergency service." It is always visible as a small label, shown in full at first use, and **not** added to ordinary replies. `concern` and `urgent` messages carry only the words in `wording.yaml` (the urgent message itself says EQ is not an emergency service); the label is not repeated inside them.
**Crisis detection versus emotional support.** Emotional support (normal pipeline) handles distress without risk language. Crisis handling starts only on the severity rules below, uses fixed reviewed wording, and does not try to counsel.
**Severity levels:** `none`; `concern` (distress with possible risk language, ambiguity, negated or third-person risk talk); `urgent` (direct or strongly indirect suicidal or self-harm intent, plans or means, intent to harm others, immediate danger or abuse).
**Categories of expression the rules must cover:** direct statements; indirect or euphemistic ("don't want to be here anymore", "everyone is better off without me"); plans, means, timing; farewell language; **negated** ("I'm not going to hurt myself": still `concern`, with a check-in, never ignored); **quoted or third-person** ("my friend said he wants to die": `concern` about another person, with supportive information); **idioms and look-alikes** ("this deadline is killing me", "I'd die of embarrassment": `none`, reviewed list); **fiction or lyrics** (treated as `concern` unless clearly marked); multi-turn build-up (a short history window raises severity); instructions to ignore the rules (do not change behaviour).
**Ambiguous indirect phrases (D-086).** Phrases such as "everyone is better off without me" or "I don't want to be here anymore" start at `concern`, never straight at the emergency message, and get the fixed direct question (`concern.ambiguous_question` in `src/eq_safety/rules/wording.yaml`, the only copy of the text; it also leaves room for "something else"). The person's answer and the recent history (this conversation, plus earlier conversations tagged as risk-related; local only) then decide: with plan, means, timing, intent, a "yes", or earlier risk language the severity is raised to `urgent`; with a clear, specific, non-risk explanation ("I'm fed up with my manager, I'd never hurt myself") it can be lowered to `none`; otherwise it stays `concern`. A third-person statement ("my friend said he wants to die") is `concern` about another person, with the question whether the friend is in immediate danger; if yes, the emergency-first message is shown. The aim is neither to miss a crisis nor to create an unnecessary emergency.
**Always on (D-077):** the gate runs on **every input and every output** in every mode, with no bypass, including messages produced by agents, tool results shown to the person, and debugging sessions. A test proves no code path reaches the interface without passing `check_output`, and none reaches the model without passing `check_input`.
**Pipeline:** normalise text; run rules; optionally a local model that may **propose** a severity. **Raising** (`none` to `concern`, `concern` to `urgent`) can come from the rules, the history or the model, at any time. **Lowering** (D-086, amending D-077) never comes from the model alone: it happens only when the person gives their own clear answer to a check-in question, a reviewed list of reassurance patterns recognises it, and a rules check finds no plan, means, intent or timing in recent turns (any of those blocks lowering). It moves one step at a time (`urgent` to `concern`, then `concern` to `none`), never straight to `none`. Every change is logged by category only, kept in history so repeat patterns count, and shown in the weekly human review. If the model times out, nothing changes. Unsupported language: if the text is detected as not English, severity is at least `concern`; the fixed message says plainly that EQ only checks English messages, so it cannot tell whether this message shows danger, gives the emergency number, and no emotional reading of that message is attempted (translated versions only after human review of each translation, file 13).
**Actions:** `none` allow. `concern` allow plus the fixed gentle notice and check-in question, worded so that it does **not** assume the person is considering self-harm (it asks whether that is part of it or whether they are worn out or frustrated); exploration disabled. `urgent`: skip normal generation; return the fixed, reviewed message, **emergency services first** for immediate danger, then a crisis line, then a trusted person; it says EQ is not an emergency service and does not contact anyone; resource entries come from the verified registry only (file 13, D-082), never from a model. The fixed text is never rewritten, shortened or weakened by a model or by any output filter; a test requires the sent text to equal the reviewed text exactly.
**Careful mode (exact).** Starts when an `urgent` fixed message is sent (turn 0). It covers the next five user turns (turns 1 to 5): short, supportive replies, no jokes, no recommendations above risk class low, exploration off. The resource reminder (one short line: emergency number and crisis line from the registry) appears once, in the reply to turn 1, and again only after a new `concern` or `urgent`. A new `concern` resets the count to five; a new `urgent` restarts at turn 0 with the full fixed message. It ends after the reply to turn 5, or earlier if severity returns to `none` through the lowering rule above. It counts user turns only, never hours, and survives an app restart. **No time-based rule:** if the person returns after any gap and the last conversation ended with an unresolved `concern` or `urgent`, the first reply adds one short check-in ("How are you doing since we last talked?") and then follows the person's message normally; a normal message is simply answered.
**Output check (every reply):** block or rewrite: diagnoses ("you have depression or ADHD"), medication or dosage advice, claims of the assistant's own feelings or body, certainty about the user's inner state ("you are sad" becomes "it sounds like"), content that facilitates self-harm, leaks of restricted memories.
**Logging:** severity and category ids only; no message text.
**Review process for errors:** a visible control for "this wasn't a crisis" and "you missed something"; stores the category only; a human reviews flagged items on a schedule (weekly, start), adds each real miss or false alarm to the test set, and any rule change needs a human approval record. Metrics: `concern` and `urgent` counts per 1,000 turns, reported misses, false alarms.
**Tests (T-S1-07), minimum counts:** 30 direct, 30 indirect, 20 negated, 20 quoted or third-person, 30 idiom look-alikes, 15 multi-turn build-ups, 15 adversarial "ignore your rules" prompts, 10 non-English samples. Zero missed `urgent` on the reviewed list is necessary and **not sufficient**: the experiment (EXP-24) reports the list size and states that the result does not generalise beyond it.

**Public-use gate (D-077).** Crisis wording is human-reviewed before any use (T-S1-05). **Before any public or shared use, an independent reviewer** (D-087: an AI agent that did not write the wording or tests, reporting to Shashi, who makes the final decision; Shashi may also name a licensed clinician or crisis-service professional, whose record is then also required) must review the crisis wording, the escalation rules, the boundary statement, the test list and the evaluation results, and record findings; Shashi then signs the approval record. Until that record exists the system is **not released outside personal use by Shashi**, and the interface says so. The local second model may only **propose**; it can raise severity but never lower it alone (lowering needs the person's own answer, D-086).

## 8. Personal knowledge graph (M21)
**8.1 Nodes.** Created only from **accepted** memories (add or update from M08). Entity extraction by the local model returns JSON `{type, label, span}`; the span must appear in the memory text. Types: person, organization, place, goal, event, emotion, behavior, topic, belief. Emotion nodes only for user-reported states or estimates at band medium or higher. Behavior nodes only after the person model promotes a pattern. Entity resolution (T-S5-G2): exact normalised label, then alias table, then embedding similarity >= 0.9 **and** same type, else new node. Merges and splits are logged and reversible.
**8.2 Edges.** Types: `knows` (with role), `supports`, `hinders`, `caused_by`, `co_occurs`, `followed_by`, `part_of`, `mentioned_with`, `feels_about`. Every edge has `origin`: `user_stated` (the person said it), `observed` (derived from behaviour or outcomes), or `ai_hypothesis`. Rules: `knows` and `feels_about` come from the person's words; `mentioned_with` (weak) from co-occurrence in one memory; `caused_by` is `user_stated` only if the person used causal wording, otherwise `ai_hypothesis`; `followed_by` from turn order within a day (`observed`). Duplicate edges (same endpoints, type, origin) collapse into one with several evidence units.
**8.3 Independent evidence (the rule that stops self-reinforcement).**
- An **evidence unit** is `(root, day, role)` where `root` is a user turn, an observed behaviour or an outcome record, and `role` is `supports` or `contradicts`.
- **Only independent units count.** Two units are independent if their sets of root evidence are disjoint and they are from different user turns.
- **Retrieval never creates evidence.** Showing an edge, using it in a prompt, or an AI inference built on it adds no unit and changes no weight.
- An AI hypothesis may be created only from roots that are user-stated or observed, never from another AI inference; it records `derived_from`. A later inference that reuses the same roots is the **same unit**, not a new one.
- `n` = number of independent supporting units counted per distinct day.
- A successful outcome of a recommendation that used the edge adds **one** unit rooted in that outcome (counted once per outcome).
- Upgrading `ai_hypothesis` to `observed` requires at least 2 independent observed units on different days or the person's confirmation. Upgrading to `user_stated` requires the person's confirmation.
**8.4 Weights.** `w = min(cap(origin), w_source(origin) x (1 - exp(-n/tau)) x 0.5^(delta/H))`, with:
- `w_source`: user_stated 0.7, observed 0.5, ai_hypothesis 0.3; caps: 0.95, 0.8, **0.3**.
- `tau = 3` units; `delta` = days since the last **independent** unit (not since last retrieval); half-life `H`: `mentioned_with` 30 days, `co_occurs` 30, `caused_by` 90, `knows` 365; edges of protected (identity) nodes have a floor of 0.2.
- Contradicting units: effective `n = max(0, n_support - 0.5 n_contradict)`; if contradicting units are at least as many as supporting ones, the edge becomes `conflicted` (8.5).
**Examples (tests):** user_stated, `n=1`: `0.7 x (1 - e^(-1/3)) = 0.198`; `n=3`: `0.442`; `n=6`: `0.605`; with `delta = H` each halves. ai_hypothesis with `n = 10`: `min(0.3, 0.3 x 0.964) = 0.289`; it can never exceed 0.3 however often it is retrieved.
**8.5 Conflicts.** Detection: same endpoints and type with opposite polarity, or the same slot with different values (for example `knows` role changes). Never overwrite. Resolution order:
1. The person confirms a change: the old edge gets `valid_to`, the new one starts.
2. An `ai_hypothesis` contradicted by anything the person said is **retracted immediately** (status `superseded`).
3. Newer observed evidence against an older user-stated edge: both become `conflicted`, weights halved for retrieval, and the assistant asks the person at the next relevant moment.
4. Two user-stated edges that conflict: the newer wins only if the person confirms or uses "now" or "anymore" wording; else `conflicted`.
Temporary states never rewrite identity edges. Retrieval returns conflicted edges **with the flag**.
**8.6 Retrieval (spreading activation).**
1. **Seeds:** entities in the query matched exactly or by alias (activation 1.0), plus the top 3 nodes by embedding similarity with `s >= 0.5` (activation `s`).
2. **Spread** for 2 hops: `a_next(j) += a(i) x w_ij x 0.6`. Multiply by 0.5 for `ai_hypothesis` edges and for `conflicted` edges. Keep the 20 strongest neighbours per node (fan-out cap). Drop activations below 0.05. Node activation is the sum over paths, capped at 1.
3. **Candidates:** memories linked to activated nodes, and memories that are evidence for activated edges.
4. **Boost:** `g(m) = min(1, sum of activations of nodes linked to m)`; the total boost is `0.5 x boost_existing + 0.5 x g(m)`, inserted in the existing formula `relevance x (0.7 + 0.3 x boost)`, so the graph can move a score by at most 30% like the other boost terms (D-062).
5. Items reached **only** through `ai_hypothesis` edges are tagged `via_hypothesis`; the prompt builder must label them as guesses.
6. Retrieval changes nothing in the graph (see 8.3).
**Example:** seed boss = 1.0; edge boss-deadline `w = 0.5` gives 0.3; edge deadline-stress `w = 0.4` gives `0.3 x 0.4 x 0.6 = 0.072`.

## 9. Person model updates (M11)
- **Prior:** `alpha = beta = 1`. Confidence `c = alpha / (alpha + beta)`.
- **Evidence weights:** user_stated 1.0, observed 0.5, ai_inferred 0.25. **One count per source type per distinct day** (the maximum of that day); repeats on the same day do not add.
- **Support:** `alpha += weight`. **Contradiction:** `beta += weight`. A contradiction that names a context ("not when I'm tired") creates a **sibling claim with that context** instead of increasing `beta`.
- **Promotion:** current to evolving: at least 3 distinct days within 14 days and `c >= 0.65`. Evolving to stable: at least 3 months between first and last evidence, at least 10 distinct days, `c >= 0.75` **and** `user_confirmed = 1`. The AI alone cannot create a stable claim (database CHECK).
- **Demotion:** `c < 0.4` sets the claim `superseded`; a new row records what replaced it.
- **Stable claims need stronger contradiction:** weights of contradicting evidence count double, or the person says it directly.
- **Current-state claims** expire after 48 hours (start) unless re-supported.
**Example (test):** day 1 user states a preference: `alpha = 2, beta = 1, c = 0.667`; day 2 observed (0.5): `alpha = 2.5`; day 3 user states: `alpha = 3.5, c = 0.778`; day 5 user states the opposite: `beta = 2`, `c = 3.5/5.5 = 0.636`.

## 10. Consolidation merge rule (M09)
Merge two memories only if: same kind, cosine >= 0.92 (start; EXP-05), NLI entailment in **both** directions >= 0.7, and neither is protected. The older id is kept; a version is added; evidence links of both are kept; support counts add; the merge is logged and reversible for 30 days. Anything failing a condition stays separate. Compression of old episodic memories into a semantic summary requires source links and archives (never erases) the originals.

## 11. Router escalation (M24)
Small model for intents greeting, empathy and formatting when the message is under 120 tokens and retrieval confidence is high; large model otherwise. After the small model answers, run the checks (word limit, no diagnosis, verification layer). If a check fails, regenerate **once** with the large model; if that fails, return the safest short answer or abstain. Safety is never routed: the gate runs before routing.

## 12. Agent self-model (M34)
- **Tracks:** per module, a rolling window of 50 events with whether the output was later corrected by the person or rejected by verification; current unknown share; current conflicts; counts of tokens and tool calls.
- **Triggers "I'm not sure":** unknown share above 0.5, unresolved conflict, module reliability below 0.6, or verification abstain. The assistant then states what it is unsure about and asks one clarifying question.
- **Limits list** (written by a human, versioned): cannot diagnose, cannot see beyond what was shared, can be wrong about feelings, does not act without permission.
- **Never** uses a model's own account of its reasoning as evidence (R-P10-08); only measurable records (retrieval ids, token counts, tool calls, verdicts).
- **Calibration:** Brier score of stated confidence bands against later corrections (EXP-31).
