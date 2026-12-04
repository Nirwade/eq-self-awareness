# Re-review T-A-004 Independent code review gate (commit 9ebf380) - verdict: YES
Ran: full test suite 411 passed, 8 xfailed; ruff on src tests project_runtime clean; probe_new_gate.py, probe_new_gate2.py,
probe_art.py (temporary project roots); mutate4.py (on a copy).

## N1 (non-file artifacts block review): CLOSED
Links, descriptions, outside paths, very long text and a deleted file can all be reviewed. A link attached after completion leaves
the task verified. Excluded entries are listed in the review record's note. A missing check input is still refused.
Mutations: reverting the fix, dropping deleted artifacts, dropping artifact coverage, allowing a missing check input, removing the
author rules, the identity rule, the subset check or the review check in approve() each fail at least one test.
Earlier I1-I4 remain closed.

## No blocker or important findings

## Minor
n1. manager.py `_artifact_path`: an artifact naming a self-referencing symlink raises RuntimeError on Python 3.12 (only OSError and
    ValueError are caught). Contrived.
n2. A word with "." or "/" and no spaces ("N/A", "v1.2") is treated as a missing project file: reviewable, but adding one after
    completion un-verifies the task until it is reviewed again. A deleted file whose name has spaces, or has neither "." nor "/",
    drops out of coverage (the old review still goes stale, and the note lists it).
n3. A directory artifact containing the task records (for example "project") goes stale at once.
n4. A check script not listed in explicit `inputs` can change after the review; removing the author rule from review_ok alone is
    not tested (unchanged from before).

## Outside this criterion, still open
A reopened and changed task completes on its old human approval (N4 in probe_new_gate.py).
