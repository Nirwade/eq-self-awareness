# X-05 / EXP-05: when are two memories duplicates?

Written before any model saw the pairs. Do not edit after the run.

## Data
`generate.py` writes `pairs.jsonl`: synthetic first-person memory pairs, labelled by construction.
- `duplicate` (kind `same`): the same fact in different words. The only label that may be merged.
- `near`: looks alike but must not be merged. Kinds: `value` (another day, place, name), `meaning` (another
  person, a negation), `general` (the fact without its detail, so only one sentence implies the other).
- `update` (kind `changed`): the fact has changed since. Must not be merged.
Validation: 13 fact families, 247 pairs. Test: 25 other families, 475 pairs (150 duplicate, 225 near, 100 update).
No family is in both splits. Labels are checked by someone who did not write them, then the manifest is frozen.

## Methods
Cosine between the two stored-memory embeddings (the product's model) at 0.88, 0.92 and 0.96, alone and with
NLI entailment >= 0.7 in both directions (file 09, section 10; `data/models/nli-deberta-v3-xsmall`).

## Primary metric
Wrong-merge rate: merged pairs that are not `duplicate`, over all non-duplicate pairs.

## Decision rule (fixed now)
A setting is acceptable on a split only if it merges **none** of the `near` decoys, at most 1% of the
`update` pairs (a merged update loses the change) and at most 1% of all non-duplicates.
1. On validation, take the smallest of the three thresholds, with the NLI check, that is acceptable.
2. Confirm on test once: the same setting must be acceptable there.
3. Pass: that setting may be used for automatic merging (T-S2-08). The claim is "wrong merges under 2% on
   these synthetic pairs" (no error in 225 decoys), not under 1% and not on real memories.
4. No acceptable threshold on validation, or test fails: no automatic merging; the person confirms every
   merge, and only pairs passing the NLI check are suggested.

A pass means **safe, not necessarily useful**: the share of true duplicates merged is reported and never
decides, and if it is small that is said plainly and Shashi decides whether merging is worth building.
Cosine without NLI is reported only: file 09, section 10 already requires the NLI check.

Which documents say what: card EXP-05 (file 06) says 200 pairs and wrong-merge <= 1%; file 11 takes priority
on sizes: 400 pairs, 150 decoys, wrong-merge under 2% with error-free decoys. This plan exceeds file 11
(475 test pairs, 225 decoys; zero errors there bounds the rate at about 1.3% if pairs were independent).

## Not covered by this experiment
The other merge conditions (same kind, neither protected) are code rules, tested with T-S2-08. The pairs are
single-author templated English, grouped by family: errors come in family-sized blocks, the 150 duplicates are
about 75 distinct sentence pairs seen in both orders, and many updates carry words like "no longer".

## Also reported (never decides)
Every threshold with and without NLI; share of true duplicates merged; wrong merges per label and per kind;
the rule-of-three upper bound where there are no errors; 95% intervals from a bootstrap over families
(2,000 resamples, seed 0); test sentences above 0.95 cosine to any validation sentence (leakage check).
