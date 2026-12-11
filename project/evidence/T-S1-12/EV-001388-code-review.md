# T-S1-12 re-review (reviewer, 2026-12-11)
Voided by: new src/eq_safety/resources/present.py, a busy_timeout argument in registry.py, one line in docs/design/21.
registry.py: default stays 5.0 s, so loader behaviour is unchanged; no check or query changed. present.py gets entries
only through CrisisRegistry.resources, so unverified entries stay hidden and personal_use is respected. pack.py and
signing.py unchanged. The doc line is accurate. Suite 3098 passed, 16 xfailed (registry tests included); ruff clean.
Serious: 0. Pass.
