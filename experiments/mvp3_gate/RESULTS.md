# EXP-003: ranking formula and gate size (MVP-3)

Date: 2026-10-15. Scripts: `gate_check.py` (first test), `design_check.py` (formula comparison; `design_check.py gate` for gate size). Real-model embeddings of the 50-question test set, expanded with noise to 200, 2,000, 20,000 and 100,000 vectors. Importance, ages and use histories are random, so they carry no information about the right answer. That is the hardest case for adding them to ranking. Five random seeds.

## Finding 1: the equal-weight sum fails

The first design (D-052 starting values) added relevance, importance and accessibility with equal weights, ranking the top 100 by relevance.

| Corpus | Right answer in top 10, relevance only | Equal weights, gate 100 | Whole corpus, equal weights |
|---|---|---|---|
| 200 | 0.88 | 0.63 (default profile), 0.46 (goal), 0.42 (recent) | 0.24 |
| 20,000 | 0.88 | 0.64, 0.46, 0.42 | not run |

Importance and recency pushed the right answer out. The approved check (no more than 2 points worse than relevance alone) fails by 24 to 46 points. Giving relevance 60% weight (design B) still lost up to 20 points for the goal and recent profiles.

## Finding 2: relevance-led ranking passes

Design C: score = relevance (scaled 0..1) × (0.7 + 0.3 × boost), where boost is a weighted mean of importance and accessibility. The profile sets the balance inside the boost. Importance and accessibility can move a score by at most 30%.

| Corpus | Default | Goal / identity | Recent |
|---|---|---|---|
| 200 | 0.88 (±0.00) | 0.88 (−0.00) | 0.89 (+0.01) |
| 2,000 | 0.88 (±0.00) | 0.88 (±0.00) | 0.88 (±0.00) |
| 20,000 | 0.87 (−0.01) | 0.87 (−0.01) | 0.88 (−0.00) |

Margin gates (keep only memories within a similarity margin of the best) were worse for the right answer (10 to 11 points lost at margin 0.05), though they raised precision.

## Finding 3: gate size

Design C, right answer in top 10 against 0.88 for relevance alone:

| Gate | 2,000 memories | 20,000 memories |
|---|---|---|
| 20 | 0.88 | 0.88 |
| 50 | 0.88 | 0.87 to 0.88 |
| 100 | 0.88 | 0.87 to 0.88 |
| 200 | 0.86 | 0.86 to 0.88 |
| 500 | 0.84 to 0.85 | 0.84 to 0.88 |
| whole corpus | 0.70 to 0.78 | 0.84 to 0.87 |

A gate of 100 loses nothing measurable. A larger gate is worse, because more weakly relevant memories can be lifted by importance or recency.

## Answer to "can the gate exclude an important memory?"

Yes, by design: a memory outside the 100 closest by meaning is not shown, however important. In this test that did not cost right answers (they sit at relevance rank 1 to 2 at the median). Importance is meant to order relevant memories, not to surface unrelated ones.

## Limits

- Importance and recency were random, so they could not help. In real use they should correlate with usefulness; the real benefit is untested until there is real usage.
- The corpus is synthetic and English. Questions are a single type (asking for one fact).
- The 30% boost share, the profiles and the gate are starting values and should be re-tuned on real use.
