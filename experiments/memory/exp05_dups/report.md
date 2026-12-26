# EXP-05 report: when are two memories duplicates?

Run once on 2026-12-26 on the frozen synthetic pairs (`manifest.json`), result in `result-v1.json`.
Plan and rule: `PLAN.md`, written and checked before any model saw the pairs.

## What decides
Smallest threshold, with the two-way NLI check, that merged no decoy on validation: **0.96** (0.88 and 0.92
each merged 1 decoy of 117). On test it merged no decoy (0 of 225) and no update (0 of 100). Verdict: **keep**.

## What it is worth
At 0.96 it merged **15 of 150 true duplicates (10%)**. It is safe on these pairs and catches very little.

## Test results (reported, not deciding)
| Setting | Decoys merged (of 225) | Updates merged (of 100) | True duplicates merged (of 150) |
|---|---|---|---|
| NLI, 0.88 | 1 | 0 | 113 (75%) |
| NLI, 0.92 | 0 | 0 | 73 (49%) |
| NLI, 0.96 | 0 | 0 | 15 (10%) |
| Cosine only, 0.88 | 22 | 12 | 128 (85%) |
| Cosine only, 0.92 | 7 | 1 | 79 (53%) |
| Cosine only, 0.96 | 0 | 0 | 18 (12%) |

- The NLI check does the work at 0.88 and 0.92. At 0.96 it adds nothing to safety.
- 0.92 with NLI looks much better on test, but it was not chosen: it merged a decoy on validation, and the
  threshold is not re-picked after seeing test.
- The decoy merged at 0.88 on test: "My weekend sport is badminton." with "I watch badminton at weekends."
- Intervals from the family bootstrap are in the result file. No test sentence was above 0.95 cosine to a
  validation sentence.

## Limits
Synthetic, single-author, templated English, grouped by family. This says nothing certain about real
memories. "No decoy merged in 225" supports at most "under 2%", and less if errors come family by family.
The other merge conditions (same kind, neither protected) were not tested here.
