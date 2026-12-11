# T-S1-11 re-review (reviewer, 2026-12-11)
Voided by src/eq_ui/server.py (new --country option, passed to ChatApp) and a one-line test stub in
tests/test_startup_checks.py. startup_checks.py, index.html and diagnostics.py unchanged. The check still runs at start,
the warning is still printed and passed to the window; the stub change only accepts the new argument and the test's
assertions are unchanged. Suite 3098 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
