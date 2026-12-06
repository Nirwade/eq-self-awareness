# T-S1-01 independent review v10
No tracked file under src/eq_core, src/eq_self or tests differs from HEAD. messages.py only imports new_id, UNKNOWN, Distribution, band_for. Full suite 1566 passed, 8 xfailed; ruff clean, including the six T-S1-01 criteria tests. Process note: src/eq_core is a check input of T-S1-01, so messages.py changes its input hash; re-running its checks is the runner's call (I ran no verify/refresh).

## Verdict: PASS
Serious findings: none.
