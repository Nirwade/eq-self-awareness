# T-A-005 re-review at HEAD 1baf80d. OK, 0 serious.
Comparison script reports mismatches (tests and earlier probes, p19) and on the current snapshot:
"OK: the whole snapshot matches the records (159 tasks)". 466 passed, 8 xfailed; ruff clean.
The serious gap recorded on T-A-006 (rejected final dashboard check ignored by dependency gating) is outside this
task's two criteria; fixing it in manager.py will make this review stale.
