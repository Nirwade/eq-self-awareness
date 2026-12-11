# T-S1-03 re-review (reviewer, 2026-12-11)
Voided by the import table: eq_safety may now import eq_consent (file 14 and tests/test_bus_ports.py, same one-line
change in both). eq_consent imports only eq_core, so no cycle. The only user is eq_safety/resources/refresh.py, which
goes through the ConsentLedger API and does not touch its tables. The choice is recorded in D-090 item 7 (proposed).
The "only the crisis lookup permission" note is not enforced by a test. Bus and port code unchanged.
Suite 3176 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
