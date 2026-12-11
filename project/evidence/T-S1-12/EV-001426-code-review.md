# T-S1-12 re-review (reviewer, 2026-12-11)
Voided by the new refresh.py in src/eq_safety/resources. registry.py, pack.py, signing.py, present.py and the registry
tests are unchanged. The refresher now writes only if the row and pack version are unchanged, so it cannot undo a pack
install; held rows are never returned by `resources`. Suite 3176 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
