# Write-path classifier evaluation (add / update / delete / none)

Status 2026-11-04: **evaluation in progress, not integrated** (gate D-072). Synthetic data only, dataset v2.1 test split (344 examples, unseen fact types and wordings). Scope: classifying one message given the closest stored memories. This is not an end-to-end memory test.

## Signals (reranker, NLI), `src/eq_eval/pair_signals.py`
Add versus update only, signals alone, test accuracy (majority class 0.571): cosine only 0.755, plus reranker 0.760, plus NLI 0.806, all 0.811. This is one decision, not the four-class score. Validation did not improve (0.685 to 0.676).

## Four-class comparison on the same 344 test examples (`experiments/write_path/hybrid_v1.py`)

| Candidate | Macro-F1 | Delete recall | Add recall | Update recall |
|---|---|---|---|---|
| B4 full-embedding logistic | 0.834 | 1.00 | 0.65 | 0.93 |
| B4 + signals (reranker, NLI) | 0.846 | 0.88 | 0.83 | 0.89 |
| Llama 3.1 8B zero-shot | 0.675 | 0.95 | 0.10 | 0.99 |
| Llama zero-shot + signals arbiter | 0.792 | 0.95 | 0.45 | 0.96 |
| Llama 12-shot | 0.711 | 1.00 | 0.37 | 0.76 |
| Llama 12-shot + signals arbiter | 0.685 | 1.00 | 0.30 | 0.75 |
| C2: delete if B4 says delete, else B4 + signals | 0.864 | 1.00 | 0.83 | 0.88 |
| C3: delete if B4 or Llama 12-shot says delete, else B4 + signals | 0.797 | 1.00 | 0.79 | 0.72 |

Selection rule fixed before the run: the combination with the best validation macro-F1. Validation scores: C1 (B4 + signals) 0.788, C2 0.787, C3 0.719. By that rule C1 is chosen, but it has delete recall 0.88 on test (0.89 on validation), which breaks the project's priority that a missed delete is the worst error. C2 is a validation tie that keeps delete recall at 1.00; picking C2 is a safety-based choice made after seeing its test score, so it is a candidate that must be confirmed on fresh data, not a validated result.

## Error inspection of C2 (48 errors in 344)
- add predicted update, 10: the user's own fact next to a stored decoy about another person ("I fly to Berlin at 11 am" versus "My colleague's flight to Madrid leaves at 7 pm").
- none predicted add, 11: another person's fact stored as the user's ("my colleague's flight to Madrid leaves at 3 pm"); some passing remarks ("My phone battery is getting old").
- none predicted update, 7 and none predicted delete, 3: other people's facts and chit-chat.
- update predicted delete, 7: replace-style updates read as deletes by the delete safeguard (a lost update).
- add predicted none, 4; update predicted add, 4; update predicted none, 2.
Pattern: most errors are about who the statement concerns and whether it is a lasting fact, not about model size. That is what entity and slot extraction (subject, slot, durable) targets; it is running.

## Still open before integration (D-072)
1. Entity and slot extraction results (running). 2. Quantum experiments Q1b-B, Q1b-C, Q1c scored. 3. Confirm the chosen candidate on fresh data (new dataset family or real data run locally by Shashi). 4. Decide on integration into `eq_memory`/the write path. 5. End-to-end EQ tests: store, retrieve, update, delete, long conversations.
Done: unit tests for `pair_signals.py` (8 tests).
