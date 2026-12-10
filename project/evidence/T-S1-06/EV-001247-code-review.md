# T-S1-06 re-review v8: chat memory threading fix (reviewer, 2026-12-10)
Voided by src/eq_ui/app.py. Also reviews tests/test_chat_memory_threads.py. Suite 2891 passed, 16 xfailed; ruff clean.
Fix: all memory work goes through a single-worker executor.
- Routes to the store: only _with_memory calls _memory(); list/add/update/delete/chat search all use it. No other caller in eq_ui.
- Deadlock: no work function calls _with_memory again.
- Errors: re-raised on the request thread; missing id and empty text return 500 with the error name, later requests work.
- Stress: 8 threads x 15 rounds of add/update/chat/delete over HTTP: 0 errors, nothing hung.
- Shutdown: Ctrl+C idle exits at once; during a 5 s memory operation it exits when the operation ends (4.6 s).
- New tests against HEAD app.py: 2 fail with ProgrammingError, 2 pass.
- Safety gate path unchanged: only the search call inside generate() moved.
Non-serious: no timeout, so a stuck memory operation would block later memory requests and Ctrl+C.
Serious in this change: 0. Pass.

Separate, pre-existing, not caused by this change:
A. Safety state lost update: SafetyGate.check_input does load, decide, save with no lock. Two concurrent chat requests (urgent + harmless, same ChatApp): the urgent state (standing, careful mode, history) was gone afterwards in 103 of 200 trials; run one after the other it is kept in both orders. The urgent reply itself is still returned. Needs near-simultaneous requests (two tabs or a script; the race window is milliseconds). Suggested fix: a lock around the input check.
B. The window's Add, Change and Forget handlers have no error handling, so a failed memory request shows nothing.
