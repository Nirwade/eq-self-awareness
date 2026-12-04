# Re-review T-S1-01 Core hardening (commit d7fbad6) - verdict: YES
Ran: full test suite 408 passed, 8 xfailed; ruff on src tests project_runtime clean; probe_core2.py, probe_leak2.py,
probe_new_core.py, probe_lock.py, mutate3.py (on a copy).

## Earlier findings
I1 (registry race): CLOSED. probe_leak2: 0 of 20 runs leaked (was 20 of 20). probe_core2: 0 phantom counts at thresholds 1-700,
threaded run leaves nothing. The new test fails against the previous signal.py (1 failed).
M4 (recognize band) and M6 (clock today untested): closed (removing the clock `today` line now fails a test).
M5: closed for from_scores and band_for; the Distribution constructor still accepts NaN until band() is called.

## Minor
n1. signal.py: the lock is now non-reentrant. A signal handler that calls Link/Signal/signal_exists while the same thread holds it
    cannot get the lock (reproduced with a repeating SIGALRM handler: blocked/recursion). A __del__ doing the same did not hang in
    800k threaded or 200k single-thread iterations. No such caller exists in the code.
n2. Dead ids queue in `_dead` until the next Signal creation or lookup; bounded by what was alive, so acceptable.
n3. Still open from before: unreachable signals in a cycle count as existing until gc; unrelated signals may share a typed id;
    replace(link) raises once the end signals are gone while copy/pickle do not validate.
