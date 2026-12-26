# EXP-03: pattern or passing state (task X-03)

Run once on 2026-12-26 UTC (`result.json`, plan in `PLAN.md`). **Verdict, on these assumptions: reject. Do not rely on
automatic promotion by counting days.** No tested rule meets both marks: false promotion at most 2% and recall at
least 80%. Only day-counting rules were tested.

## Results on the test seeds (600 invented timelines per type)

| Rule | Bad week taken as a pattern | Real habit found | Median days to find it |
|---|---|---|---|
| no promotion | 0% | 0% | never |
| 2 days in 14 | 99.8% | 100% | 2 |
| 3 days in 14 | 97.2% | 100% | 4 |
| 5 days in 14 | 71.7% | 99.3% | 9.5 |
| **today's rule** (3 days, confidence 0.65) | **96.7%** | 100% | 4 |

Widened rules (3 to 5 days spread over at least 14, 21 or 28 days) were tried on the validation seeds, as the card
says. The best still took **26% of bad weeks** as a pattern (59% when nobody ever said things were fine), so none was
chosen and none was run on the test seeds. Full numbers with 95% intervals are in `result.json`.

## What this means
- A bad week is several different days, so counting days cannot tell it from a habit. Confidence does not help: a
  week of mentions pushes it high.
- Today's rule later closed only 35% of the bad weeks it had promoted.
- A promoted claim from a fading habit is almost never taken back. Among **fading** habits that were promoted, today's rule closed about
  1% by day 90. A claim also closes only below confidence 0.4, and past support keeps counting.
- The widened windows fail **because of stray mentions**, as the next section shows.

## How much this depends on stray mentions (added after review, exploratory)
The plan assumed that outside the bad week the state is still mentioned by chance on 2% of days. `stray.py`
(`stray.json`) repeats the validation seeds with that chance changed. It does not change the verdict.

| Stray chance a day | Today's rule takes a bad week as a pattern | Widened rules do | Widened rules passing (of 9) |
|---|---|---|---|
| 0% | 95% | 0% | 9 |
| 0.5% | 94% | 6 to 14% | 0 |
| 1% | 95% | 12 to 26% | 0 |
| 2% (planned) | 97% | 26 to 47% | 0 |

So today's rule fails at every rate tried, but a longer window would work if a state really never came up outside its
bad week. How often it does is unknown without real data.

## What is not affected today
Nothing in the app calls the person model, so nobody has been labelled by this rule.

## Options (not decided here; each changes product behaviour and needs Shashi's approval)
1. **Ask before promoting:** a repeated state becomes "evolving" only when the person says it is a pattern.
2. Recognise passing states when they are recorded, and never promote those.
3. Weigh recent evidence more than old, so a claim can fade; this needs its own experiment.

## Limits
The timelines are invented and their chances are guesses (see `PLAN.md`), so the percentages show how the rules
behave, not how often this happens to real people. Intervals are a bootstrap over timelines (each is drawn
independently, so there are no templates to cluster); median days has no interval. `result.json` lacks the lock-file
hash and hardware note the protocol asks for; `stray.json` records them for this machine. The simulation feeds one claim directly; it does not test how
a message is turned into evidence. Its counting is checked against the shipped `PersonModel` for today's rule only
(`tests/test_exp03.py`, 30 timelines).
