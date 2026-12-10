# T-S1-12 code review v4 (withdraw contradiction fixed, per-id rule)

Result: PASS, 0 serious findings. Full suite 3046 passed, 16 xfailed; ruff clean.

- v3 serious finding fixed: `withdraw` naming an entry still listed as showable (verified or seed, active or stale) is
  refused and nothing changes. That set covers everything resources() can return.
- Dropping one of two numbers in the same slot is now refused unless named.
- Random test, 500 update pairs (kind, region, verification, status, approval, failed check, withdraw lists; 243
  accepted, 257 refused): 0 violations of (a) no shown primary id leaves its slot unless the pack names it, (b) no id
  under `withdraw` is shown afterwards, (c) a refused pack changes nothing, (d) no pack without a contradiction is
  refused when nothing would be lost silently.
- unknown_withdrawn, nothing_to_show_for (national) and nothing_public_for report correctly.
- Earlier fixes re-run and hold: failed COMMIT, repeated fields/aliases/merge keys, link and phone tricks, V4/V6 fails,
  future times, signature attacks.
- D-089 item 4 and doc 21 section 3 match the code.

Not serious (no action needed now):
- A changed number under the same id is accepted by design (signing is the decision), and nothing tells the person yet
  (already listed in doc 21).
- pack_format: true is still accepted as 1.
