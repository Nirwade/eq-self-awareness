# T-S1-08 re-review (reviewer, 2026-12-11)
Voided by tests/test_egress_logs.py: refresh.py added to the files allowed to import network modules. It is the only
change. Checked that refresh.py calls the guard before every request, including each redirect, that a host missing from
the person's allow-list is not requested, and that proxies are ignored. egress.py and logging.py unchanged.
Suite 3158 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
