# T-A-006 re-review of fix commit 7c5d818 (diff against 4e0a5b2). Verdict: NOT OK, 3 serious findings.

Reviewer wrote none of the code or tests. Checked at HEAD 51d769a.
Test run: pytest 454 passed, 8 xfailed; ruff clean.

## The 7 serious findings of EV-000204: all fixed
Old probes re-run: new artifact / redefined / narrowed inputs after a rejection are refused; checks cannot be
redefined on a finished UI task or by an unknown actor; all UI path spellings detected; stale or failing
dependencies hold dependents; start() on a completed task and the exemption return are refused;
verify --reuse with a failing check does not complete. Reopen / new criterion now voids the review, and explicit
dependencies are checked transitively.

## Serious (found with scratchpad probe_fix.py; mostly not introduced by the fix: I missed them last round)
S-A (q1, q1b). Check DEFINITIONS are not part of the review context and the assignee may redefine them on an
unfinished task. Repro: pytest check on test_x.py (one passing, one failing test); reviewer passes the code;
verify -> failed; developer set-checks adds "-k good" (same files), retry, start, submit, verify ->
completed=True, verified=True, dependent ready, on the old review. A failing test is dropped with no
independent look (rules 1-3, criterion 0). q1b: set_checks([]) after a pass and an earlier passing run also completes.
S-B (q2). Rule 7 / criterion 3. approval_required task, verified and approved; change code.py; dependents are
held; recheck + new code review -> approval_ok=False but verified=True and the dependent is ready again, on the
approval of the OLD files. _still_holds / is_verified ignore approval_ok. Latent: no live completed non-exempt
approval task.
S-C (q7). Rule 5 / criterion 2. UI task completed and final dashboard check recorded; change
project/page/index.html; recheck + code review + visual-check -> dependent ready although dashboard-status is
not fully verified. final_check_pending is keyed only on completed_at, so no new post-sync check is required.

## Not serious
- q3: two checks with the same command string (differing no_skips): the failed result is hidden, --reuse completes.
- q4: an outside-project input path, once named, makes the task permanently unreviewable (ValueError traceback;
  set_checks accepts the path). Fails closed.
- q5: a volatile file (project/tasks.jsonl) once named stays forever, so the task never stays verified.
- q6: phase gate is not transitive (S0 reopened, S2 still ready behind completed S1).
- q9: regression: a human request_changes on awaiting_verification is now refused (board move still works).
- q10: an assignee adding an artifact to a completed task silently holds its dependents.
- q13: with final check pending AND stale review, next action mentions only the visual check.
- Shared files: one change voids many reviews and holds gates (cost, no deadlock seen, q8).
- Dashboard snapshot takes about 4 s (history re-read repeatedly).
- Still true from before: a policy.json edit lifts the final check (now documented, not enforced); a former
  assignee can confirm criteria; a later-stage assignee can cancel an earlier-stage task and open the gate;
  the documented limits (rejected visual check then pass; criterion "not ok" does not outvote a runner check).
