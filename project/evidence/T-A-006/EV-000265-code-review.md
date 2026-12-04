# T-A-006 third review: fix commit 5058cad, at HEAD 6e14dfb. Verdict: NOT OK, 1 serious finding.
Reviewer wrote none of the code or tests. pytest 461 passed, 8 xfailed; ruff clean.

## Earlier findings
q1, q1b, q2, q7 (EV-000233) as reproduced then no longer succeed; all earlier probes p1-p6, p8, p11, p12, p14,
p17-p21 still hold. Duplicate commands and outside-project inputs (also via symlink) are refused; a human can
request changes on awaiting_verification, an agent cannot.

## Serious (probe_fix2.py n1, n1b, n2): the S-A fix is incomplete
Check evidence is not tied to the check definition that produced it. The review context now holds the current
definitions, but restoring a definition revives the old review, and evidence run under another definition stays.
n1: criteria "works", "is secure"; the only check covers [0]; reviewer passes; verify leaves 1 uncovered.
Assignee: set-checks covers [0,1]; verify (not completed: review missing); set-checks back to the original;
verify -> completed=True, verified=True, dependent ready, original review reused, ZERO confirmations of
criterion 1, and the defined check covers only [0].
n1b: the same done before the review: the reviewer only ever sees the proper definition, verify completes.
n2: no_skips check fails; same command loosened to no_skips false and run; definition restored;
verify --reuse -> completed and verified on the original review although the defined check never passed.
Breaks rule 3 (every defined check passing; passing evidence for every criterion) and rules 1-2.
Not introduced by this commit; I did not report this variant before. Suggested fix: store a digest of the whole
check spec in its evidence and count runner evidence only if it matches a currently defined check.
No live task was found whose coverage comes from an undefined command/covers pair (tasks with checks, not exempt).

## Not serious
- n3: change page A->B, new final check, revert to A: the old A record counts although the last look was at B
  (dashboard-status stays false).
- n4: a final dashboard check recorded while the task is stale releases dependents after its re-review, with no
  check after that (dashboard-status false).
- n5: a finished task with a stale approval shows only "Completed earlier, but not verified"; needs_human is
  empty, so the human is not told a new approval (after reopen) is needed.
- Live record T-S1-01 has two checks with the same command (covers [1] and [5]): set-checks would now refuse to
  re-save that list. Identical otherwise, so nothing is hidden today.
- q13 remains: with final check pending and stale review, next action mentions only the visual check.
- Documented limits (gate not transitive, former assignee confirmations, cancel opens gate, artifact holds
  dependents, volatile file, policy.json) remain as written.
