# T-S1-14 re-review v5 (reviewer, 2026-12-11): FAIL, 1 serious finding (shared with T-S1-13)
Changes here: a test docstring and doc 22; presenter code unchanged. Suite 3158 passed, 16 xfailed; ruff clean.

Section 10 coverage: every listed test exists and passes (wrong number on a single page, look-alike domain, unlisted
redirect, disagreement, changed primary, offline, stale warning, unknown country, instructions in a page, outbound
request contents, presenter fields). "Every shipped non-seed entry has a verification record" is only covered by the
rule that an entry without one is never shown; nothing is shipped yet, so T-S1-15 should add a test over the real packs.

Serious: criterion 2 rests on refresh.py, where a redirect lets one planted page count as two independent sources and
replace a text line (T-S1-13 v1, finding 1). The wrong-number protection of section 10 does not hold in that case.
