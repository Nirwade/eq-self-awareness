# T-S1-01 re-review, 2026-12-04, reviewer: passed

Why: src/eq_core/messages.py changed (T-S1-02 fixes) and is inside src/eq_core.
No tracked file under src or tests differs from HEAD; the additions are messages.py and test_messages.py.
messages.py now also imports Distribution and only calls top() on a new instance; it changes no core object,
registers no signals, and eq_core/__init__ does not import it. Full run 1535 passed, 8 xfailed; ruff clean.
All six criteria are covered by runner evidence EV-000349 to EV-000354; none needs my written confirmation.
