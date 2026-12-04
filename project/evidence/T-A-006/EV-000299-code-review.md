# T-A-006 fourth review: fix commit 84964e1, at HEAD 1baf80d. Verdict: NOT OK, 1 serious finding.
Reviewer wrote none of the code or tests. pytest 466 passed, 8 xfailed; ruff clean.

## EV-000265: fixed
probe_fix2.py n1, n1b, n2 no longer succeed (borrowed results do not count), n3 and n4 hold. Results under
different inputs are not borrowed; the same spec with reordered keys counts; a later failing run supersedes a
pass (probe_fix3.py m5, m6). Earlier serious findings stay closed. Removing the duplicate-command refusal is
safe with per-spec matching.

## Serious (probe_fix4.py m7, m9; probe_fix3.py m1): a REJECTED final dashboard check does not hold dependents
UI task completed; dashboard-visual-check ok=yes; dependent ready. Then dashboard-visual-check ok=no (twice, or
again after a new sync). Result: the UI task stays verified and not pending; the dependent and the next-phase
gate state are unchanged; the dependent was started, reviewed and completed. Only dashboard-status says false.
Cause: final_check_pending reads only passing records (`if r["ok"] and ...`), and record_dashboard_check lists in
`completed` only tasks that were still pending, so a later rejection names no task at all.
Breaks user rule 4 (no dependent begins until verification is finished) and 5, T-A-006 criterion 2, and the
documented "Only the last final check counts": the last look said the published page is wrong.
Not introduced by 84964e1 (same at 7c5d818 and 5058cad); I did not report it before.
Suggested fix: a failing final check applies to every completed UI task it looked at (not only pending ones),
and final_check_pending takes the latest record naming the task, passing or not. Add the test pass -> reject ->
dependent held -> pass -> released.

## Not serious
- m2: after a passing final check, a rejected task visual check then a pass (files unchanged) releases the
  dependent again on the older final check, although the rule text says a check made before the current visual
  check does not count (enforced only when the check is recorded).
- m3: final check at A; change to B, re-reviewed, no final check (held); revert to A: released on the A check.
  The files equal what was seen; dashboard-status stays false.
- n5: stale approval on a finished task is not shown in needs_human. q13: next action names only one of the
  missing items (T-A-006 live: next action omits the visual check).
- Evidence from other definitions or without input files is still listed as passed/fresh although it covers
  nothing (e.g. T-A-005 EV-000175..177, EV-000181).
- Documented limits unchanged.
