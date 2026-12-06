# T-A-006 task-level visual check v5 (page synced at commit f147c6b, 07:17Z)
Checked https://claude.ai/artifact/FnAKAVNPLgsrxTBC39YpeD in a real browser: Overview, Roadmap, Recent activity, Tasks (search T-S1-0, T-S7-R1, T-A-006 with detail), Board.
- Totals 160 / 32 completed / 1 in progress / 0 blocked / 125 remaining / 29 verified: match dashboard.json. Board 125+0+0+1+32 (+2 cancelled) = 160.
- Roadmap S1: 19 tasks, 5 done, 3 verified, 1 active, 13 remaining; S0 15/14/13; S7 25 tasks (24 remaining, 1 cancelled): all match dashboard.json. T-S1-05 shown awaiting_verification (Current focus, Board In Review, Tasks). T-S7-R1 appears (S7, not_started, waiting for T-S1-07 and gate:S6).
- T-A-006 row and detail render correctly: completed, all 5 criteria covered by EV-000506, next action "Waiting for a visual check of the synced dashboard", requirements none. No layout problems.
Problems seen (not about T-A-006's own display):
1. Header says "Traceability check: FAILS (1)". Real: `trace` reports "T-S7-R1: task cites no requirement", although tasks.jsonl lists R-PROC-20 for T-S7-R1 (the register row R-PROC-20 in docs/design/07 lists T-S1-05, T-S1-06, T-S1-07 only; likely needs T-S7-R1 added, then sync-requirements). The S0 gate requires trace to pass.
2. T-S1-02 is shown completed but Verified "no" ("Completed earlier, but not verified for the current files"), whereas live `show T-S1-02` now says verified. The page is out of date against the repo; re-sync needed. Only T-S1-01 shows verified among the two.
3. T-S7-R1 title still reads "Qualified safety review before any public use", stale after D-087.
Verdict for T-A-006 (task-level): its own record is displayed correctly. Dashboard-level closing check should wait for fixes to 1 and 2.
