# T-S1-01 independent re-review v11
Tracked src/eq_core files other than messages.py (signal, clock, uncertainty, bus) are unchanged against HEAD e40cb9b; the diff touches only messages.py among src. messages.py still imports only new_id, UNKNOWN, Distribution, band_for. Full suite 1572 passed, 8 xfailed; ruff clean; the six T-S1-01 criteria tests are in that run and pass. As before, src/eq_core is an input of T-S1-01's checks, so the runner may need to refresh its evidence (I ran no verify or refresh).
## Verdict: PASS
Serious findings: none.
