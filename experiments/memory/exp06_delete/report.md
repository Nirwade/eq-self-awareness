# EXP-06: does deletion reach every layer? (task X-06)

## Question
After a memory is deleted, is any trace of it left in anything the system keeps, including after a crash at any step?

## How it was judged
Not by the system's own check. The search index file is loaded and asked for the deleted entry (added in v4). Every case plants made-up words that occur nowhere else, plus the memory's stored
vector. After deleting, the experiment reads the raw bytes of every file in the data folder, runs searches, and
restores the oldest backup and looks again. Before deleting it confirms the words and vector can be seen, so a pass
is not caused by a judge that sees nothing. One trace is a failure. All data is synthetic. Real embedding model
(`nomic-ai/nomic-embed-text-v1.5-Q`), both search backends.

## Cases (96, fixed by seed 6, listed in `items.jsonl`)
| Arm | Cases | What varies |
|---|---|---|
| matrix | 64 | backend; updated or not; claim: none, forget, keep, shared; 0 or 2 backups; exported or not |
| crash | 24 | process killed (`os._exit`) inside the transaction, after each step, in the middle of wiping a backup |
| turn | 8 | the same words also in a saved conversation turn, then removed by erase, conversation delete, expiry or redaction |

## Results
| Run | Code | Result |
|---|---|---|
| `result-v1.json` | as pushed for T-S2-10 | **reject**: 88 clean; all 8 turn cases left the text in the backups |
| `result-v2.json` | first fix | keep: 96 of 96 |
| `result-v3.json` | fix that also works when restoring over a damaged file | keep: 96 of 96 |
| `result-v4.json` (decides) | same code; the judge now also checks the index file | keep: 96 of 96 |

The four runs use the same cases. The product code changed between v1, v2 and v3; the judge (and lint in `run.py`)
changed for v4. v2 broke restoring over a
damaged database, which the unit tests caught, not the experiment. v3 and v4 were run on uncommitted source
(`uncommitted_source: true`); their recorded commit is the one before the fix.
The independent review showed that before v4 a broken index layer passed every case; with the direct check, the same
breakage fails 78 cases.

## What v1 found
Erasing, expiring or redacting a conversation turn changed only the live database. Backups kept the old text, and
restoring one would have brought it back. Fixed in `sqlite_store.py` and `migrations/__init__.py`; unit tests in
`tests/test_turn_backups.py`.

## What this does not show
- Zero hits in 64 matrix cases bounds the true rate only below about 5% (rule of three); 24 crash cases, about 13%.
- Graph, summaries and the training manifest named on the card do **not exist yet**, so they are not tested. They must
  be added here when they are built.
- Copies the program does not control (Time Machine, swap, the disk itself, other programs) are not tested.
- Deleting a memory still does **not** delete the conversation turn it came from; the deletion ends as
  `needs_review`, and the person has to erase the turn.
- Claims the person chooses to keep, and their exported files, keep the words by design.
- The model server's log and the diagnostics file were switched off here; their checks are unit-tested only.
- A kill stops the process, not the power: disk caches are not tested.
