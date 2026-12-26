# EXP-05 decision

From `result-v1.json`, by the rule in `PLAN.md`:

1. If memories are ever merged automatically, the setting is cosine >= 0.96 with NLI entailment >= 0.7 in both
   directions. Not 0.92, the starting value in file 09, section 10.
2. It catches about one true duplicate in ten, so it is **safe but not very useful**.
3. Nothing is merged today. Whether to build automatic merging at all is Shashi's decision, to be taken before
   T-S2-08. The alternative is to suggest likely duplicates (NLI check) and let the person confirm.
4. Cosine alone is not enough: at 0.88 and 0.92 it merged different facts and changed facts.
