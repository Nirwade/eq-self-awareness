# Code review T-A-004 Independent code review gate - verdict: NO
Criterion: a code task from S1 on cannot complete without a passing review by someone who wrote neither the code nor its checks,
and the review goes stale when the code changes.
Ran: tests/test_review_and_dashboard_checks.py + tests/test_project_runtime.py; probe_gate.py (temporary project roots);
mutate.py / mutate2.py (on a copy of the code).

## Important
I1. The tests do not prove "wrote neither the code nor its checks". tests/test_review_and_dashboard_checks.py:43-50 uses "dev" and
    "lead", which are refused for not being "reviewer"/human, and accepts either exception type. With BOTH author rules removed
    (manager.py:117 and :123) all 48 tests in the two files still pass. With the reviewer-identity rule (manager.py:121) removed,
    all 48 also pass. Needed: separate cases (reviewer is assignee; reviewer defined the checks; human who is assignee; other agent),
    each asserting the specific exception.
I2. The review does not go stale when code changes unless the file is in a check's `inputs` (manager.py:105-106).
    a) Task with inputs ["ok.py"], artifact code.py: reviewed, completed, code.py rewritten: review_ok True, is_verified True.
    b) evidence.py:39: directory inputs hash only .py/.json/.jsonl/.md/.yaml. Editing .html/.sql or adding .js inside a covered
       directory leaves the task verified (src contains an .html file).
    c) Review recorded with inputs ["ok.py"], then set_checks adds code.py (manager.py:223, no status or authority limit): the old
       review still counts and the task completes although the review was never tied to code.py.
    Also, checks that rely on inferred inputs (no "inputs" key) are not included in the review hash.
I3. Author independence looks only at the current assignee and the latest checks author (manager.py:117, 123).
    a) "reviewer" starts the task and writes the code; lead runs board.assign to "developer" before submit; "reviewer" then records
       a passing review of its own code and the task completes.
    b) "reviewer" defines the checks (refused as reviewer); lead re-saves the identical checks; "reviewer" is now accepted and the
       task completes. Use the task history (all past assignees and check authors).
I4. (Ordering predates this change; the review condition was added to it.) manager.py:316-322: approve() records "approved" before
    checking coverage/review. Reproduced: awaiting_approval, code edited, approve refused ("re-verify first"), moved back to work,
    resubmitted, re-reviewed, verify -> "completed" with no new human approval, on the strength of the refused one.

## Minor
m1. Identity is a free string: any caller of the CLI may pass --reviewer reviewer (or a human name) and self-review (rc 0).
    Same trust model as the rest of the system, but the gate is a convention against a dishonest or careless author.
m2. The review hash is taken when the review is recorded, not when the code was read: an edit in between is silently covered.
    Letting the reviewer pass the commit/hash that was read would close this.
m3. board.py:150: moving to Done with only the review missing replies "criteria without independent passing evidence: a check
    failed", which is false.
m4. A nonexistent input path (typo) is accepted; the review is tied to "MISSING".
m5. board.py:56,72: a new task defaults to stage S0 and kind comes from the creator, so create_task(kind="doc", stage="S2") or the
    default stage needs no review. `review_required` in a task record overrides the rule.
m6. Removing the review condition from approve() leaves all 48 tests passing (mutation B): that path is untested.
m7. add_dependency does not check the actor is registered, and accepts an S1 task depending on an S2 task, which deadlocks
    against the stage gate (cycle check ignores gates).
m8. dashboard needs_human does not list a task that waits only for a code review.
