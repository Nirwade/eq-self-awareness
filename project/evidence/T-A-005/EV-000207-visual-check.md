# Visual check: T-A-005 on the published dashboard - OK, with two wording defects noted

Reviewer: reviewer. Observed 2026-12-04 about 06:56-06:58 UTC in a new Chrome tab (closed afterwards), BEFORE I recorded
this round's code reviews. No inbox-writing control was pressed; nothing was written to the artifact.

Source: all 16 file datasets point at /_blob/39ff734abde8c9e9ce238034dc7bc6d6 (updated 06:51:48Z).
The 17th dataset is the inbox store. Asset sha256 794202df...96cc44 and size match local
project/dashboard.json (bytes of the blob not fetched). dashboard_check.py on that file: OK against the records.
Live files/index.html version 23 is byte-identical to project/page/index.html (sha256 4706a8db...eeefda).
Health doc check: status passed at 06:50:53Z; no runs doc.

Seen:
- Header and totals: phase S1; 159 tasks, 30 completed, 1 in progress, 0 blocked, 126 remaining, 28 verified;
  444/444 plan requirements covered, 27 process, 39 of 422 verified (22 legacy, 17 new); sync 06:51 UTC, a91121e.
- Roadmap rows S0-S7 match the snapshot. Next action T-S1-05. Board 126/0/0/1/30; T-A-006 in In Review.
- Task details open from the Tasks row. "Independent review / Visual check": T-A-005 missing/missing; T-A-006
  missing/missing; T-A-004 missing/not needed; T-S1-01 passed/not needed; T-A-001 exempt/not needed. All match records.
- T-A-005 criteria (EV-000203, EV-000181), dependency gate:S0 and evidence rows with pass/fresh flags match.

Defects seen (wording, figures themselves match the records; non-blocking for this change):
- T-A-005 and T-A-004 show Verified "no" next to "Next action: None (verified)".
- Board reads "Done (verified by evidence)" = 30 while only 28 are verified.

Not checked: Requirements and Inbox tabs this round. The page shows the state before this round's records; it needs a
new sync.
