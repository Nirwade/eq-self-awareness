# T-S1-01 independent re-review v9 (src/eq_core)

Tracked files under src/eq_core, src/eq_self and tests are unchanged against HEAD (git status shows only the untracked src/eq_core/messages.py and tests/test_messages.py). The new messages.py does not import or modify signal.py, clock.py, uncertainty or bus; it only imports `new_id`, `UNKNOWN`, `Distribution`, `band_for`. Full suite 1547 passed, 8 xfailed; ruff clean. The six T-S1-01 criteria tests (signal ids, link refers to existing ids, injectable clock, Distribution rejects NaN/inf/negative, bounded bus history, link validated at creation) are within that run and pass.
Process note (not a code finding): src/eq_core is an input of T-S1-01's checks, and a new file inside it changes the input hash, so the runner may want to re-run T-S1-01's checks (I did not run verify/refresh). The review pass itself is for unchanged code.

## Verdict: PASS
Serious findings: none.
