# T-S1-12 re-review (reviewer, 2026-12-11)
Voided because refresh.py was added to src/eq_safety/resources. registry.py, pack.py, signing.py, present.py and the
registry tests are unchanged. Pending rows written by the refresher are never returned by `resources`, and a pack
install replaces them with the rest of the country. The refresher's own write path can undo a pack that retires an
entry while a lookup is running; that defect is in refresh.py and is recorded under T-S1-13 v1, finding 2.
Suite 3158 passed, 16 xfailed; ruff clean.
Serious: 0 for this task. Pass.
