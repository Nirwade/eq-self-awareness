# T-A-005 code review at HEAD 51d769a. Verdict: OK, 0 open serious findings against this task.
Snapshot comparison script re-probed: reports mismatches; on the current project/dashboard.json it says the
whole snapshot matches the records (159 tasks; generated_at, git_commit, git_dirty_tracked not compared).
The fix changes dashboard.py (dependency memo, visual "exempt"/"rejected", next action text) and one page label
("Done"). Check EV-000231 passes; full suite 454 passed, 8 xfailed; ruff clean.
Not serious: next action omits the stale review when a final check is also pending; the task panel shows old
confirmation EV-000181 as passed and fresh while criterion 1 is uncovered, without saying why (context).
The T-A-006 findings on shared manager.py are recorded under T-A-006.
