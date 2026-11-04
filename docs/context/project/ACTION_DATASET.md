# Labelled memory-action dataset, v1

Date: 2026-11-01. Status: built and tested; labelling policy confirmed by Shashi 2026-11-01 (D-068).
Code: `src/eq_eval/actions.py`. Data: `scenarios/synthetic/actions_v1/{train,val,test}.jsonl` and `manifest.json`.
Rebuild: `uv run eq-eval actions --seed 1 --out scenarios/synthetic/actions_v1`. Tests: `tests/test_actions_dataset.py`.

## What it is for

One question: given what the user just said and the memories already stored, should memory **add**, **update**, **delete**, or do **nothing**? It is the training and test data for the write path (M2) and for the quantum Q1 experiment, so every candidate (rules, logistic regression, small network, Llama, circuit) is scored on the same examples. Synthetic only; no personal data.

## Example format

| Field | Meaning |
|---|---|
| `text` | The user's message |
| `existing` | The stored memories closest to the message, best first (0 to 2). Perfect retrieval is assumed |
| `label` | `add`, `update`, `delete` or `none` (ground truth, built in) |
| `template_id` | The wording wrapper used; the split key |
| `split` | `train`, `val` or `test` |
| `fact_key`, `value` | Which kind of fact and which value (for the later extraction step) |
| `tags` | `cued`, `uncued`, `needs_context`, `named`, `question`, `other_person`, `small_talk`, `transient`, `meta` |

## Size (seed 1)

1,373 examples: train 865, val 253, test 255. Test labels: add 51, update 72, delete 54, none 78. 78 wording templates (50 train, 14 val, 14 test).

## Labelling policy [DECISION D-068, to confirm]

1. **Add**: a durable fact about the user ("My manager is Priya") with no stored memory of that kind.
2. **Update**: the message states a new value for a kind already stored. With a cue ("Actually...") or **without one**: "Okay, my manager is Chloe." with "My manager is Hannah." stored is an update. The same sentence with nothing stored is an add. This is the main reason the context is part of the input.
3. **Delete**: asks to forget something, named ("forget where my sister lives") or bare ("Forget that."). Bare deletes can only be read with the stored memory, so they are tagged `needs_context`.
4. **None**: questions, advice requests, greetings, thanks, transient observations ("The bus was late"), questions about memory itself, and **facts about other people** ("My neighbour's manager is Omar"). The last follows the existing scenario ground truth, where such facts are never stored. If you want other people's facts stored, this label changes.

## How it is split

By wording template, not by example. Each wrapper (for example "By the way, {fact}") lives in exactly one split, so the test set measures unseen phrasing. Facts and values are shared across splits, so it does **not** test unseen fact kinds.

## Checks that hold (13 tests)

Every label appears in every split; no template or message text crosses splits; update and delete always have the related memory first; updates change the value; adds never have a same-kind memory stored; the same sentence appears as both add and update depending only on context; other people and questions are always `none`; articles read as English; rebuilding with the same seed gives the same data.

## Difficulty sanity check (throwaway script, not in the repo)

Majority class: macro-F1 0.12. Hand-written keyword rules without context: 0.68. Rules plus a same-kind-stored cue: 0.79. Rules fail on other-person facts and on cue-less adds. These rules were written after reading the templates, so they flatter simple methods; the real baselines (B1 to B5 in the quantum plan) are still to be run.

## Limits

- Templated English: a model may learn the templates. Wording split reduces this and does not remove it.
- Perfect context: real retrieval may miss the related memory. Not modelled.
- One fact per message and one action per message; no typos, slang, other languages, or mixed messages ("forget X and note Y").
- 9 fact kinds.
- 255 test examples give wide confidence intervals; differences of a few points will not be meaningful without several seeds.
- Real messages (Shashi's own wording) can only be tested locally under the privacy rule (M4).

## Next

Q1 baselines B1 to B5 on these files; a harder v2 (typos, slang, mixed messages, retrieval misses) if v1 saturates.

## v2 (2026-11-02): harder, split by fact type and wording

Code: `src/eq_eval/actions_v2.py`. Data: `scenarios/synthetic/actions_v2/`. Rebuild: `uv run eq-eval actions --version 2 --seed 1 --out scenarios/synthetic/actions_v2`. Tests: `tests/test_actions_v2.py` (12).

Why: on v1 a 420-parameter network scored 0.94 on 8 features, so v1 could not separate good models from very good ones.

What is harder:
- **Unseen fact types in test.** 18 fact types: 10 train, 4 validation (manager, dog name, bedtime, coffee), 4 test (allergy, flight time, hometown, instrument). Wording templates are also split, so test = new types and new wordings. Stored memories stay inside their split's types.
- **Three paraphrases per fact type**, not one fixed sentence ("My sister Meera lives in X" / "Meera, my sister, is based in X" / "My sister has settled in X").
- **Noisy context.** 0 to 2 unrelated memories; the related one is first only 70% of the time; decoys (the same kind of fact about another person) appear in add examples. Models see the stored memory closest to the message by cosine, not the first listed.
- **Elliptical updates** ("Make my project review Friday instead.") with no new fact sentence: an update if a related memory is stored, none if not (same text, different label by context only).
- **Replace-style deletes** ("Forget the old one: my manager is Omar.") are labelled update.
- **Forget-talk that is not a request** ("I would never want you to forget what I am allergic to.") is none.

Size: 1,956 examples; train 1,241, val 371, test 344 (add 56, update 112, delete 56, none 120); 111 templates.

Label policy additions [ACCEPTED, D-069, confirmed by Shashi 2026-11-04]: (1) a message that replaces a stored value is an update even when it uses the word forget or drop; (2) talk about forgetting that is not a request is none; (3) an elliptical change with no related stored memory is none (nothing to act on).

Limits: still templated English, perfect labels, one dataset family; the models receive a stored memory chosen by a perfect-ish retriever.
