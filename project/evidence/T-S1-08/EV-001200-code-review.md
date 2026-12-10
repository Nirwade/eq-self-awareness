# T-S1-08 re-review v8 (reviewer, 2026-12-09)
Voided by tests/test_egress_logs.py. The only change adds eq_core/startup_checks.py to the network-import allowlist, limited to "import subprocess"/"from subprocess", same as secrets.py. The module runs only /usr/bin/fdesetup status (reviewed in T-S1-11-v1.md). egress.py and logging.py unchanged. Full suite passes. 0 serious.
