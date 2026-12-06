# T-S1-01 re-review, 2026-12-04, reviewer: passed

Why: src/eq_core/messages.py (new, T-S1-02) is inside src/eq_core, which voided the earlier review.
Checked: no tracked file under src/eq_core, src/eq_self or tests differs from HEAD; the only additions are
messages.py and test_messages.py. messages.py only imports new_id, band_for and UNKNOWN; it changes no core
object, registers no signals, and eq_core/__init__ does not import it.
Re-ran the criterion selections: signal ids 2 passed; link_ 6 (criteria 1 and 5); clock 2; distribution 19;
bus_history 2. Full run 893 passed, 8 xfailed; ruff clean. All six criteria are covered by runner evidence
EV-000336 to EV-000341; none needs a written confirmation from me.
Not covered by this pass: the defects in messages.py, recorded as 5 serious findings in the T-S1-02 review.
Fixing them changes a file under src/eq_core, so this review will need to be made again.
