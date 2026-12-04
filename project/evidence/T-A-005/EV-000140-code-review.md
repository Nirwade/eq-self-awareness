# Code review T-A-005, first criterion only - verdict: NO
Criterion: "A script compares a dashboard snapshot with the task records and reports every mismatch".
The second criterion (live page confirmation) was not reviewed.
Ran: probe_gate.py (tampered copies of a fresh dashboard.snapshot passed to differences()), mutate.py, and the script itself on
project/dashboard.json (it runs, and reports the expected differences of the stale file).

## Blocker
B1. project_runtime/checks/dashboard_check.py:18-29 compares only four top-level keys (totals, board, current_phase,
    requirements_totals) and six task fields. differences() returned 0 mismatches for each of these forged snapshots:
    - phases[1] percent_verified/completed/verified changed
    - requirements[0] verification_status="verified", implementation="complete"
    - needs_human, next_actions, active_tasks, events changed or emptied
    - a fabricated human approval added to approvals
    - trace_ok flipped, trace_violations and source_lock changed
    - every task's coverage set to covered; every evidence item set ok/fresh with another producer
    - task status, next_action, blocked_reason, attempts, deps, requirements, approval_required, checks_defined_by, last_event
    - an extra duplicate task row with a wrong status (line 24 builds a dict by id, the last row wins)
    - people, adhoc_tasks, git_commit
    On success the script prints "OK: N tasks match the records", which overstates what was checked.
    Direction: compare the whole snapshot recursively with an explicit, documented exclusion list (generated_at, perhaps git fields),
    match list items by id, and report duplicates.

## Important
I1. tests/test_review_and_dashboard_checks.py:86 ("reports every kind of mismatch") only mutates totals, one missing task, one extra
    task and effective_status. Reducing TASK_FIELDS to ("effective_status",) or KEYS to ("totals",) still passes all 6 tests.

## Minor
m1. "Records" means dashboard.snapshot() recomputed by the same code that built the page, so an error in snapshot() itself is
    invisible. This should be stated, or key figures recounted straight from tasks.jsonl.
m2. A malformed snapshot (task without id) crashes with KeyError instead of reporting a mismatch.
