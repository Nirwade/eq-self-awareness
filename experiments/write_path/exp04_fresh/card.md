# X-04 / EXP-04: does the write-path classifier hold on fresh data?

Written before dataset v3 was generated or any model saw it (2026-12-23). Do not edit after the run.

## Candidate (frozen)
C2 as measured on v2.1: delete if B4 (full-embedding logistic) says delete, else B4 + reranker/NLI signals.
Trained on v2.1 train only, seed 0, no tuning. Weights saved in `c2_model.npz`; its hash is in `frozen.json`.

## Data (dataset v3)
New fact types and new wordings; none of the v2.1 types or message templates is reused. Test set only.
At least 500 items, at least 150 delete items, at least 40 templates. Labels follow D-068, D-069 and D-071.
`generate_v3.py` writes it; hashes are recorded in `frozen.json` before the run.

## Decision rule (fixed now)
Pass only if BOTH point estimates hold: macro-F1 >= 0.80 and delete recall >= 0.98.
(Both must pass, so no multiple-comparison correction is applied.)
- Pass: C2 goes into the write path (T-S2-06).
- Fail: use the simplest classifier meeting delete recall >= 0.98, in the order B4 then B4 + signals then C2;
  accept its lower macro-F1 and record why. If none meets it, no classifier is integrated on its own:
  deletes need another safeguard, decided with Shashi.

## Also reported (exploratory, never decides)
Per-class recall; delete precision; false-delete rate (non-delete messages called delete, because a wrong
delete loses memory); lost-update rate (true updates called delete or none); results per message group and
per fact type; B4 and B4 + signals; 95% intervals from a bootstrap over templates (2,000 resamples, seed 0).

## Run rule
One run. `run.py` refuses to run if `result-v3.json` exists. A leakage check (v3 messages against v2.1
train messages, cosine above 0.95) runs inside it and is reported; items are not edited or removed.

## Known limits
Synthetic English; the dataset author (the assistant) had seen v2.1 and C2's error list; perfect retrieval
of the related memory is assumed; items from one template are not independent.
