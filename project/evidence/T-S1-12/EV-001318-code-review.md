# T-S1-12 code review v3 (after the withdrawal fix)

Result: FAIL, 1 serious finding. Full suite 3040 passed, 16 xfailed; ruff clean.

## v2 serious finding: fixed
All legitimate removals now work: closed line (withdraw / retired / rejected), failed check plus withdraw, wrong
emergency number with no replacement, unapproved correction plus withdraw (shown for personal use, hidden publicly),
region rename plus withdraw, removing everything. I found no legitimate update that cannot be made.
Silent loss of a whole slot is refused: drop all, national dropped with regional kept, kind changed, pending,
downgraded to seed, typo in withdraw. Earlier fixes still hold (failed COMMIT, 2512 concurrent reads, YAML, links).

## Serious

S1. "withdraw" does not withdraw if the entry is still listed. pack.py: `withdrawn` is only used to excuse a missing
slot; nothing stops the entry being installed and shown. Reproduced: v2 = same entries as v1 plus `withdraw: [l]`
(or [e]) is ACCEPTED, nothing reported, and the number is still returned in both personal and public view.
Doc 21 and the refusal message say "to remove one on purpose, name its id under withdraw" and do not say to delete
the entry, so a person doing exactly that believes a wrong number is gone while callers still get it.
Fix (simplest): refuse a pack in which an id is both under `withdraw` and listed as showable (not retired/rejected);
an unapproved correction then uses a new id and withdraws the old one. Add a test; update doc 21.

## Not serious
1. Yes, a number can still vanish unnamed: with two entries in one (kind, region), dropping one is accepted (one of two
   crisis lines; one of two emergency numbers, e.g. police and ambulance). Stricter and simple: every primary id shown
   before must be shown afterwards in the same slot, or be named.
2. An id under `withdraw` that matches nothing is silently ignored.
3. nothing_to_show_for ignores region and view: a first pack of seeds reports () although public use shows nothing;
   a Guam-only emergency number counts as having an emergency number.
