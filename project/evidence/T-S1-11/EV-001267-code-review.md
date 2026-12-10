# T-S1-11 re-review v2 (reviewer, 2026-12-10)
Voided by src/eq_ui/server.py. main now takes the data-folder lock and then runs the former body in _run: the FileVault check, warning print and pass-through to the window are unchanged. A refused second app exits 1 before the check, which is fine. The fdesetup subprocess does not keep the lock. startup_checks.py unchanged. Suite passes. 0 serious.
