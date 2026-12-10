# T-S1-06 re-review v9: safety state race fix (reviewer, 2026-12-10)
Voided by src/eq_safety/gate.py and src/eq_ui/app.py. Also reviews tests/test_safety_concurrency.py. Suite 2895 passed, 16 xfailed; ruff clean.
- State access: load and save happen only inside _check_input, reached only through the locked check_input. check_output does not touch state. ChatApp builds the only gate, now under a setup lock.
- Deadlock: plain lock, nothing inside calls check_input again; a raising check releases it. Generation runs outside the lock.
- Over real HTTP, crisis + harmless sent together: 0 of 200 lost with a cold app, 0 of 200 warm; crisis always urgent. Control on HEAD code: 59/60 cold and 60/60 warm lost a turn or the state.
- New tests on HEAD code: 3 fail. With only the setup lock removed: 1 fails.
- Latency: crisis reply 0.005 s while a 5 s generation runs; behind a 100 KB message 0.15 s; behind 1 MB 1.7 s.
Serious: 0. Pass.
Notes (non-serious):
1. The optional proposer runs inside the lock and the gate enforces no timeout, so a slow proposer would delay a following urgent reply. Not wired today. Resolve before wiring one (call it outside the lock, or require a hard timeout).
2. The lock is per process. Two processes on one data folder (for example a second eq-chat on another port with the default folder): simultaneous checks lost a turn in 100/100 and the urgent state itself in 43/100. The file is replaced atomically, so it is not corrupted. Should be written down as a limit, or closed with a file lock / refusing a second server.
