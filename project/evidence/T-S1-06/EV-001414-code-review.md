# T-S1-06 re-review v12 (reviewer, 2026-12-11)
Voided by src/eq_ui/server.py: held-change warnings are added to the startup warnings (`held_warnings` never raises)
and, with a country set, a daemon thread runs the weekly lookup. The gate, wording and chat path are unchanged; the
lookup takes no gate lock and the registry stayed readable during 150 refreshes. Suite 3158 passed, 16 xfailed; ruff
clean. Defects found in the lookup itself are recorded under T-S1-13.
Serious: 0 for this task. Pass.
