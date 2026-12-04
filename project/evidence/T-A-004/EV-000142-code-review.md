# Re-review T-A-004 Independent code review gate (commit d7fbad6) - verdict: NO
Ran: full test suite 408 passed, 8 xfailed; ruff clean; probe_new_gate.py, probe_new_gate2.py (temporary roots), mutate3.py.

## Earlier findings
I1 (author rules untested): CLOSED. Removing the author rules fails 4 tests; removing the identity rule fails 1.
I2 (not stale on change): CLOSED for artifacts, all file types and files added to checks after review.
I3 (reassign / re-save bypass): CLOSED (both probes refused).
I4 (refused approval reused): CLOSED (task now waits in awaiting_approval for a new approval).

## Important (new, introduced by the fix)
N1. A non-file artifact makes a task permanently unreviewable, and un-verifies a completed one.
    manager.py `_review_inputs` adds every entry of task["artifacts"]; `add_code_review` refuses any that does not exist on disk.
    Artifacts are free text: board.submit_evidence documents "a file path, link or a description", `submit --artifact` takes any
    string, and the existing record T-S0-01 holds 'git log: dbe491c, ...'. Artifacts are only ever added (reopen keeps them).
    Reproduced:
    - artifact link or description: "review inputs do not exist", task cannot complete;
    - completed and verified task, assignee attaches a PR link: is_verified becomes False; new review refused; after reopen and
      resubmit still refused; the task cannot complete;
    - a task that deletes a file and lists it as artifact: refused;
    - absolute path outside the project: ValueError traceback; 400-character description: OSError "File name too long".
    No test covers a non-file artifact. Direction: hash only artifacts that are paths inside the project (record a deleted one as
    MISSING), list the others as not covered, and never raise on arbitrary text.

## Your known limits: none is important for this criterion
Free-string reviewer identity (trust model; document it). Hash taken at recording time. Files named in neither checks nor
artifacts (for the three current tasks the check inputs do cover the changed files; a reviewer should confirm that each time).
S0 default and creator-chosen kind.

## Minor
n1. Removing the author rule from review_ok alone leaves all 57 tests passing (a reviewer who becomes an author after reviewing).
n2. A check script named in args but not in explicit `inputs` can be changed after the review; review_ok stays True.
n3. An artifact such as project/tasks.jsonl is accepted and goes stale at the next task event.

## Outside this criterion, recommend its own task (predates these changes)
After an approved task is reopened and its code changed, verify completes it on the OLD human approval (reproduced: N4 in
probe_new_gate.py). Approvals are not tied to files or to the attempt.
