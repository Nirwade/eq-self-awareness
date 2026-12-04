# Re-review T-A-005 first criterion (commit d7fbad6) - verdict: YES
Second criterion (live page) not reviewed.
Ran: full test suite 408 passed, 8 xfailed; ruff clean; probe_dash.py (earlier forgeries), the script on a freshly written snapshot
(OK, 158 tasks), mutate3.py.

## Earlier findings
B1: CLOSED. Every earlier forgery is now reported (phases, requirements, needs_human, next_actions, active_tasks, approvals, events,
trace fields, coverage, evidence, task fields, duplicate row, people). Only generated_at, git_commit, git_dirty_tracked are ignored,
and the OK message says so.
I1: CLOSED. A test forges every leaf of a real snapshot; missing, extra and duplicate rows are tested.
m2 (task without id crashes differences): closed.

## Minor
n1. The test derives exclusions from IGNORED and pins only some sections: adding needs_human, next_actions, active_tasks, trace_ok,
    source_lock, adhoc_tasks or trace_violations to IGNORED keeps all tests passing. Assert IGNORED equals the three names.
n2. main() not calling recount() keeps all tests passing (only recount itself is tested).
n3. A snapshot that is not an object, or has a non-object task row, still ends in a traceback (recount uses t.get).
n4. "Records" for most fields is the snapshot rebuilt by the same code; only task status is recounted from tasks.jsonl. Acceptable
    for this criterion.
