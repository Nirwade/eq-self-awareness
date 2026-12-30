# T-S3-09: matching thresholds for limits

Date: 2026-12-30. Model: nomic-ai/nomic-embed-text-v1.5-Q. All sentences are made up and were written before any
score was seen.

## Is a memory about a limit's subject? (`measure.py`)

| Threshold | Related caught (first set) | Unrelated wrongly caught |
|---|---|---|
| 0.45 | 23/25 | 26/225 |
| **0.48** | **23/25** | **12/225** |
| 0.50 | 23/25 | 3/225 |
| 0.55 | 17/25 | 0/225 |

Chosen: **0.48**, a little below where misses start, because an uncertain match must count as limited. A second set
written after the choice: 11/12 caught, 2/75 wrongly caught (miss: "I see a therapist every other week" for
"my anxiety", 0.453).

Missed on the first set: "My employer offers free lunches on Fridays" (0.28) and "The company I work for is moving
offices" (0.37) for the subject "Northwind". They mean the employer without naming it. No threshold catches them.

## Is a direct question asking for this memory? (`asked.py`)

| Threshold | Asked, found | Not asked, wrongly matched |
|---|---|---|
| 0.50 | 20/21 | 4/182 |
| **0.55** | **18/21** | **1/182** |
| 0.60 | 12/21 | 0/182 |

Chosen: **0.55**. A miss here only keeps the memory out. No second set was run for this number.
