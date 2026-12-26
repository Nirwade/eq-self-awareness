# EXP-03 plan: when does a state become a pattern? (task X-03)

Written on 2026-12-25, **before any result was run**. Card: `docs/design/06_EXPERIMENTS.md` EXP-03; sizes: file 11.

## Question
Can the person model take one bad week for a lasting pattern, and which rule avoids it while still finding real habits?

## Method
Invented 90-day timelines. Each day may hold one piece of evidence for a state ("supports") or against it
("contradicts"). Each piece is user stated (50%), observed (30%) or AI inferred (20%). No text, no language model:
this tests only the counting rule, fed directly, with the state **not** marked as passing (a passing state is never
promoted by design, so the risk is a passing state nobody recognised as one).

| Timeline type | Supports | Contradicts |
|---|---|---|
| bad week | a run of 5 to 10 days, each with chance 0.70; other days 0.02 | after the run, chance 0.15 a day |
| real habit | every day with a chance drawn from 0.20 to 0.60 | chance 0.05 a day without support |
| fading habit | as the habit until day 45, then 0.02 | from day 45, chance 0.15 a day |

Sensitivity only (reported, not used to decide): `bad_week_quiet` (nobody ever says things are fine) and
`habit_sparse` (chance 0.10 to 0.20 a day, about once a week).

The bad week starts on a day drawn from 0 to 45. 200 timelines per type and seed.

## Rules compared
- `none`: never promote.
- `days2`, `days3`, `days5`: that many distinct supporting days inside 14 days; nothing else.
- `beta`: **today's rule in `eq_person`**: 3 distinct days inside 14, confidence at least 0.65, closed below 0.4.
- **Only if none of these passes** (card: "widen the required window and re-run"): `beta` with D distinct days whose
  first and last are at least S days apart, D in {3, 4, 5}, S in {14, 21, 28}.

## Measures
False promotion: share of bad-week timelines where the state is ever promoted. Recall: share of habit timelines
promoted by day 90. Time to detect: median days from first support to promotion. Wrongful demotion: share of promoted
habits later closed. Fading: share of promoted fading habits closed by day 90. 95% bootstrap intervals over timelines.

## Decision rule (fixed now)
A rule passes if false promotion is at most 2% **and** recall at least 80%. Choose among the card's rules first. If
none passes, choose a widened rule on the **validation** seeds (101, 102, 103): among passing ones, the shortest
median time to detect. Then run the **test** seeds (1, 2, 3) once; the verdict comes from the test seeds only.
If no rule passes, the verdict is "reject: do not rely on automatic promotion".

This experiment changes no product code. Adopting a rule is a separate change that needs Shashi's approval.

## Limits known in advance
The timelines are invented and their chances are guesses, so the result shows how the rules behave, not how often
this happens to a real person.
