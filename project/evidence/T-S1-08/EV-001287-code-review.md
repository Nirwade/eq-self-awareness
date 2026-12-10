# T-S1-08 code review v9 (re-review: network-import allow-list gained eq_safety/resources/signing.py)

Result: PASS, 0 serious findings.

- The only change among this task's files is in tests/test_egress_logs.py: signing.py is added to the allowed set and
  to the local-only list, so it may import subprocess and nothing else network-related.
- Read signing.py: one subprocess.run of the fixed program /usr/bin/ssh-keygen with "-Y verify", arguments as a list
  (no shell), absolute resolved paths, pack bytes on stdin, 10 s timeout. It makes no network call.
- No other src/eq_safety/resources file imports a network or subprocess module (the test passes in the full suite).
- Full suite 2984 passed, 16 xfailed; ruff clean.
(T-S1-12 itself failed review for reasons unrelated to egress.)
