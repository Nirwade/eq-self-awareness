# T-A-006 fifth review: fix commit b3ad5a2, at HEAD 158f8d9. Verdict: OK, 0 serious.
Reviewer wrote none of the code or tests. pytest 468 passed, 8 xfailed; ruff clean.

## EV-000299: fixed
probe_fix4 m7/m9: a rejected final check now holds the UI task and its dependents (a dependent can no longer be
started). The earlier non-serious m2 and m3 are closed too: a new visual check or review needs a new final check.
New probes (probe_fix5): rejection recorded while a task is stale still holds it after a revert; a pass made while
stale does not release; a dependent started before a rejection cannot complete and later dependents are held; one
later pass releases a chain of two UI tasks; a recheck does not change the key. Earlier serious findings stay
closed (all older probes re-run).

## Documented finishing order
Run on a scratch copy of the repository without data/ (simcopy): reviews, visual checks, verify, sync, final
check, refresh, sync, check again: dashboard-status exit 0 in the second round and T-S1-02 released. Then reject:
T-S1-02 held, T-A-005 and T-A-006 awaiting_final_check; pass, refresh, sync, pass: exit 0 and released again.

## Not serious
- probe_fix5 w1: final check passed at page A; files change to B without re-review (held); a pass recorded then
  names no task; revert to A releases on the A check. The files equal what was reviewed and seen.
- A rejected final check can be followed by a pass with nothing changed (same kind of limit as the documented
  visual-check one; not written down for the final check).
- A rejection holds all finished non-exempt UI tasks, so the next pass needs a reviewer independent of all of
  them (a human can always do it unless they authored one).
- n5: stale approval on a finished task is not in needs_human. q13: next action names only part of what is missing.
- Evidence from other definitions or without input files is listed passed/fresh though it covers nothing.
- Documented limits unchanged.
