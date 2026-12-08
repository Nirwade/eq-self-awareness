# T-S1-01 re-review v4 (2026-12-08): PASS, 0 serious

Voided again because egress.py and logging.py changed (src/eq_core is a check input). clock.py, signal.py and tests/test_core_hardening.py are unchanged (git diff empty). Full suite passes; T-S1-01 test files pass; ruff clean. egress.py now also imports `_socket` and `.logging.redact`, which do not touch clock or signal. Expect it to go stale once more when T-S1-08 S4 is fixed.
