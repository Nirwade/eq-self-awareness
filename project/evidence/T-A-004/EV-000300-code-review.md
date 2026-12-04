# T-A-004 re-review at HEAD 1baf80d (fix 84964e1 changed shared files). OK, 0 serious.
Criterion 0 holds on the current code: a code task from S1 cannot complete without a passing review by someone who
wrote neither code nor checks, and the review goes stale on code change (probes re-run, p20 included). Results
are now also tied to the exact check definition. 466 passed, 8 xfailed; ruff clean. The serious gap recorded on
T-A-006 (rejected final dashboard check ignored) is in final-check gating, not in this criterion.
Fixing it in manager.py will make this review stale.
