# T-S1-06 re-review v10: model time limit and one-app lock (reviewer, 2026-12-10)
Voided by src/eq_safety/gate.py and src/eq_ui/server.py. Also reviews instance_lock.py, the two new test files and docs/design/20. Suite 2914 passed, 16 xfailed; ruff clean.
Lock: 25 trials of 8 processes starting at the same instant on a not-yet-existing folder: exactly one winner every time. After kill -9 with child processes alive (including close_fds=False and os.system): lock free. Refused via trailing slash, ./ and different letter case.
Time limit: raising proposers (incl. MemoryError, RecursionError) -> model_failed, nothing changes; junk answers ignored; 50 callers plus a crisis on a hung model: 0.32 s at limit 0.3, one call, one thread; late answer changed nothing; flapping model never more than one thread; Ctrl+C during a hung call exits in 0.03 s; str/None limit rejected.
Serious: 0. Pass.
Non-serious:
1. Deleting .eq-chat.lock while an app runs lets a second one in. Doc could say so.
2. A data-dir that is a file gives a raw FileExistsError traceback.
3. KeyboardInterrupt/SystemExit/GeneratorExit raised by a proposer still propagate out of the check (as before this change).
4. The proposer now runs on a new thread each call, so one holding thread-bound objects (SQLite) always fails, silently as model_failed. Matters when one is wired.
Doc 20 checked: no statement found to be overstated.
