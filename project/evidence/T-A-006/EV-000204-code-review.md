# Code review: T-A-006 (commit 0860b70 and later record commits) - REJECTED, 7 open serious findings

Reviewer: reviewer. I wrote neither the code nor its tests. HEAD 4e0a5b2.
Ran: the four task test files (82 passed, 0 skipped), ruff on project_runtime and tests (clean), probes in temporary
project roots (probe_policy.py, probe_policy2.py, probe_policy3.py). No project source, test or doc was edited.
The existing tests pass; none of them exercises the paths below.

## Serious (each reproduced)
S1. The "rejected, so files must change" guard is bypassed with unchanged code (rule 2, criterion 1).
    manager.add_code_review only blocks when the input LIST and hash equal the rejected ones. After a rejection:
    (a) the assignee submits a made-up artifact path (`evidence --kind artifact --ref notes.md`), or
    (b) redefines check inputs to add an untouched file, or (c) to drop the faulty file.
    Each time a pass was accepted and the task completed with the rejected code byte-identical.
    Fix: refuse a pass unless a file that was in the rejected review has changed content; set changes alone do not count.
S2. set_checks has no status or actor restriction (rules 4, 5, 6; criterion 2). On a COMPLETED UI task waiting for the
    final dashboard check, redefining the checks without the page makes needs_visual false: the dependent was released
    with no final visual check and the task still reads verified. An unregistered actor with an empty check list also
    released it. Fix: refuse set_checks on completed tasks (require reopen), require a registered actor, and never
    let the set of UI files a task has ever named shrink.
S3. A completed task can be reopened without counting it (rules 4, 5, 7). TRANSITIONS allows completed -> in_progress,
    and both start() and request_changes() use it without raising `reopened`. (a) start + submit + verify completed an
    approval-required task again on the OLD approval, without asking. (b) An exempt task restarted this way, turned
    into UI work and completed again became exempt again: no final visual check, dependent released.
    Fix: only reopen() may leave completed (or every exit raises the count).
S4. A completed dependency stays "satisfied" after its review is voided or its recheck fails (rule 6, criterion 2
    "until dependencies are fully verified"). _dependency_status looks only at final_check_pending. Probes: A's code
    changed after completion (A not verified) and B completed; A's recheck failed and B was released. Live now:
    T-A-004 and T-A-005 read completed and satisfied while not verified. If Shashi intends "completed once is enough",
    that is a decision for him; the rule text as written says otherwise.
S5. UI path detection depends on spelling (rule 4). Check inputs are not normalised: "./project/page/index.html",
    "project//page/index.html", "project/Page/index.html" (macOS is case-insensitive) and an absolute path all give
    needs_visual = False. Artifacts are normalised; check inputs must be too.
S6. `verify --reuse` completes a task although one of its defined checks has a latest FAILING result on unchanged files,
    as long as another check covers the criterion (rule 3, every task tested and verified). Probe: verify -> failed;
    retry, resubmit, verify --reuse -> completed. Fix: every defined check needs a latest fresh passing result.
S7. A per-criterion confirmation (`review --criterion`) is tied to no files, reopen count or criterion text (rules 2, 3).
    After reopen + code change + new code review, the old confirmation still "covered" the criterion and the task
    completed and read verified without anyone re-verifying it. Replacing the criterion's text also kept it covered.
    This is the old-approval-after-reopen defect again, for criterion evidence.

## Works as stated
Pass with --serious > 0 refused; plain rejection then pass on identical inputs refused; later content change voids a
review; developer and check author cannot review; every non-exempt kind/stage needs a review and a check run; open or
reopened explicit dependency blocks verify and approve; final-check gate holds dependents and the next phase; a stale
snapshot is refused by dashboard-visual-check; approvals now carry a digest of criteria, files, artifacts and reopen
count (the earlier old-approval finding is fixed for reopen(), but see S3); snapshot-less approvals do not count.
policy.json exempts exactly the 27 tasks completed before adoption; T-A-004, T-A-005, T-S1-01 are under the full rule.

## Non-blocking
- Nothing enforces "never add to policy.json": an added entry lifted the final visual check. Pin it (completed_at before
  adoption, or a recorded hash). D-084 says the exemption is Claude's choice, to be confirmed by Shashi: still open.
- reopen / request-changes with no file change keeps the old code review valid; a criterion added after a review does not
  void it.
- A reviewer's "not ok" on a criterion is outvoted by a runner check covering it.
- A former assignee can confirm criteria after reassignment.
- The assignee of a later-stage task can cancel an open earlier-stage task and so open the gate.
- Reopening A does not hold C when C depends on completed B which depends on A.
- A rejected visual check can be followed by a pass with nothing changed (may be right for re-sync, not for page code).
- Dashboard wording: completed but unverified tasks show "Next action: None (verified)"; the Board column reads
  "Done (verified by evidence)" and counts 30 while 28 are verified; exempt UI tasks show visual "not needed"; a
  rejected visual check shows as "missing".
- Any ruff or script check counts as "a test run".
