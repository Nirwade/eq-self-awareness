# 20. Safety state when messages arrive together

Status: written by Claude; checked by `tests/test_safety_concurrency.py`, `tests/test_instance_lock.py` and `tests/test_safety_model_time_limit.py`. Code: `src/eq_safety/gate.py` and `src/eq_ui/instance_lock.py`.

## The rule
The safety gate checks one message at a time. Each check reads the saved state, decides, and saves under one lock, so a message sent at the same moment cannot overwrite what a crisis message just recorded. The chat window builds exactly one gate per running app. Model generation happens outside the lock, so a slow reply does not delay the next check.

## One app per data folder
`eq-chat` locks its data folder when it starts. A second one on the same folder (by any path to it) does not start and says why; a different `--data-dir` is fine. The operating system frees the lock when the process ends, a crash included, so the empty file `.eq-chat.lock` left in the folder blocks nothing.

## The optional severity model has a time limit
The model runs inside the lock above, so the gate waits for it at most 2 seconds (`model_time_limit`, never more than 10, cannot be switched off). Out of time counts as a failed model: nothing changes. A call that runs over cannot be stopped; its late answer is thrown away and the model is not asked again until it ends. Nothing connects a model today.

## Limits that remain
- The folder lock is used by `eq-chat`. A script that builds its own `SafetyGate` on the same state file bypasses it.
- The lock relies on the local disk. It is not tested on network or cloud-synced folders.
- The time limit cannot interrupt a model library that never lets other Python threads run.
- A crisis message queued behind several messages can wait up to the time limit for each one the model is slow on but still answers in time.
- Deleting `.eq-chat.lock` while the app is running lets a second app start on the folder.
- The model is called on a new thread each time. A model that holds objects tied to one thread (such as a SQLite connection) would always fail, visible only as `model_failed`.
