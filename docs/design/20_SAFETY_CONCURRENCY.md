# 20. Safety state when messages arrive together

Status: written by Claude; the rule is checked by `tests/test_safety_concurrency.py`. Code: `SafetyGate.check_input` in `src/eq_safety/gate.py`.

## The rule
The safety gate checks one message at a time. Each check reads the saved state, decides, and saves under one lock, so a message sent at the same moment cannot overwrite what a crisis message just recorded. The chat window builds exactly one gate per running app. Model generation happens outside the lock, so a slow reply does not delay the next check.

## Known limits (found in independent review, not fixed)
1. **Two running apps on one data folder.** The lock works inside one process only. A second `eq-chat` using the same folder can still overwrite the first one's safety state (reproduced in review). The state file itself is not corrupted. Run one `eq-chat` per data folder. Closing this needs a file lock, or refusing to start a second server.
2. **The optional severity model runs inside the lock** and the gate sets no time limit on it. Nothing connects one today. Before anything does, it must be called outside the lock or be given a hard timeout, or a crisis reply could wait behind it.
