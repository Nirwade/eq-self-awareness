# Code review T-LEG-04, current tree with the T-S2-02 changes: OK, 0 serious

src/eq_memory now opens every database with foreign keys on and adds migration 0005 (constraints and triggers). This
task's tests pass in the current tree (230 passed with the other memory, integrity and migration tests). Probes on real
older files showed no lost rows, and add, delete, re-embed and search work after the upgrade. Databases are now v5.
