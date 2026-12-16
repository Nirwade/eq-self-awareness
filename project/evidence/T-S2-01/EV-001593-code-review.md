# Code review T-S2-01, current tree with the T-S2-03 changes: OK, 0 serious

Changes since EV-001574: migration 0006, the audit anchor (restore removes it before replacing the file), BEGIN
IMMEDIATE, and old-version test helpers. The five criteria still hold: probes on real v1-v5 files show a backup before
the upgrade, no audit rows lost, delete wiping it and every backup restoring; restore crash leaves no false alarm.
261 related tests pass, ruff clean. Limits of EV-001539 still stand.
