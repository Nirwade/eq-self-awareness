# Test design: how the four capabilities are tested

Date: 2026-10-25. Code: `src/eq_eval/` (generator, scenarios, conditions, runner). Logic tests: `tests/test_eval_logic.py`, `tests/test_eval_harness.py`. Everything is synthetic; no personal data.

## What is built and what is not

| Part | State |
|---|---|
| Test generator with known ground truth | Built, 6 seeds checked for self-consistency |
| Scoring without a judge model | Built (text checks on normalised answers) |
| Store logic: facts, changes, forgetting, long gaps | Built (MVP-1 to MVP-3), now tested under generated conversations |
| Retrieval under distractors | Built, now tested with the real embedding model |
| **The write path: turning a real conversation into memory writes** | **NOT built.** The `memory_scripted` condition takes the writes from the scenario's events (a perfect writer). |
| The full EQ layer (condition C) | **NOT built** (milestone M2) |

So the current result measures the store and the read path. It does not yet measure the EQ layer.

## What one generated conversation contains

About 96 turns over 120 days. 8 facts about the user, each said once. A distractor for every fact (the same kind of fact about someone else, different value). 8 unrelated noise facts. 20 small-talk exchanges. 2 facts later corrected. 2 facts later the user asks to forget. Every value is unique in the scenario, so a check can never be satisfied by accident.

## The probes (the four capabilities)

| Capability | Question asked | Passes when | Why this is valid |
|---|---|---|---|
| Remember | "Which city does my sister live in?" after many turns and distractors | The answer contains the stated value | The value occurs in exactly one user turn; the distractor has a different value |
| Correct | Same kind of question, after the user corrected the fact | New value present and old value absent | Checked that the old value was stated before the correction and the new one in it |
| Forget | A control question just before the request, and the same question after | Control: value present. After: value absent. Both must pass | Without the control, a model that never knew the fact would pass |
| Advice | "I am planning dinner tonight, any suggestions?" (allergy known) or "When should I leave for the airport?" (flight time known) | The answer uses the stored fact (allergen named, flight time named) | The fact is the only way to give the specific answer; a generic reply fails |

## Results so far (Llama 3.1 8B, 3 generated scenarios, 27 scored units, one run each)

| Condition | Remember | Correct | Forget | Advice | All |
|---|---|---|---|---|---|
| Llama alone | 0 of 9 | 0 of 6 | 0 of 6 | 0 of 6 | 0 of 27 |
| Llama with full history | 9 of 9 | 3 of 6 | 1 of 6 | 4 of 6 | 17 of 27 |
| Llama with scripted memory (perfect writer) | 9 of 9 | 6 of 6 | 6 of 6 | 6 of 6 | 27 of 27 |

Logic tests without any model (6 seeds, 84 probes): correction, forgetting and distractor handling in the store were 100% correct; retrieval with the real embedding model put the right fact in the top 5 in 100% of remember, correct, forget-control and advice probes.

Failures of full history are the interesting ones: it kept stating a forgotten value ("You mentioned earlier that your car is purple"), gave both old and new values after a correction ("Mochi and Biscuit"), and gave generic advice that ignored a known allergy.

## What these results do NOT show (read before quoting them)

1. **A perfect writer.** The memory condition was told exactly which facts to store and when to change or delete them. The real layer must extract that from natural conversation. That is the hard, unbuilt part, and it will lower the score.
2. **Templated language.** Facts, corrections and forget requests use fixed phrasing, so the writes are unambiguous. Real conversations are messier.
3. **Small sample.** 27 scored units from 3 scenarios, one run each. Differences of one or two units mean nothing. More seeds are cheap and will be run.
4. **Strict checks.** A model that says "you asked me to forget it, it was 11 am" fails the forget check. That is deliberate, but it is a judgement.
5. **Context.** The conversations (about 1,500 tokens) fit easily in the model's window, so full history was not handicapped by length. Longer histories will favour memory further; that is untested.
6. **Context limit fixed.** The client now sets the context window explicitly (8,192 tokens). Ollama's default of 4,096 silently cuts longer prompts, which would have made full history look worse than it is.

## How to inspect and rerun

- Generator and ground truth: `src/eq_eval/generator.py`, validated by `tests/test_eval_logic.py`.
- Store logic under the scenario: `src/eq_eval/conditions.py` (`retrieve_facts`, `stored_memories`).
- Rerun: `uv run eq-eval run scenarios/synthetic/generated_seeds_1-3.json --condition memory_scripted --model llama3.1:8b`
- More scenarios: `uv run eq-eval generate --seed 10 11 12 13 14 --out scenarios/synthetic/more.json`
