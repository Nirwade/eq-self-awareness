# T-A-004 code review at HEAD 6e14dfb. Verdict: OK for its own criterion, 0 open serious findings against it.
Criterion (S1 code task needs a passing review by someone who wrote neither code nor checks; stale on code
change): probe p20 re-run, holds. Check EV-000262 passes; 461 passed, 8 xfailed; ruff clean.
Limit: manager.py and evidence.py are shared with T-A-006, where 1 serious finding is open (check evidence not
tied to the check definition). Fixing it will need this task reviewed again.
