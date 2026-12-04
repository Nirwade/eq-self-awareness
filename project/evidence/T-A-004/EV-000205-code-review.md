# Re-review: T-A-004 after commit 0860b70 - PASS for its own criterion, 0 serious in that scope

Reviewer: reviewer. Read the 0860b70 changes to manager.py, board.py, __main__.py, evidence.py and the two test files.
Ran the T-A-006 test files (82 passed, no skips) and ruff (clean). Probe p20: an S0 task without a review did not
complete; developer and check author were refused as reviewers; a code change after a pass blocked completion.
The S1 criterion still holds; the rule is now wider (all stages and kinds), and the removed "does not apply to S0 or
non-code" test is superseded by test_every_kind_of_task_needs_an_independent_review.

Open serious defects in the same shared files (rejection guard bypass, set_checks and start() on completed tasks,
stale dependencies, UI path spelling, --reuse, unbound criterion confirmations) are recorded against T-A-006, whose
requirements they break. This pass does not clear them; their fix will void this review.
