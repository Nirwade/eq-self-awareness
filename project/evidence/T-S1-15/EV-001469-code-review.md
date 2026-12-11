# T-S1-15 code review v1 (reviewer, 2026-12-11): PASS, 0 serious findings

Suite 3190 passed, 16 xfailed; ruff clean. Source pages fetched read-only with the product's fetcher. Installs only in
temporary folders.

## Numbers, checked on the pages today
All correct: 911 (nimh.nih.gov, usa.gov, va.gov); 988 (nimh.nih.gov, usa.gov, 988lifeline.org); Text HOME to 741741
(crisistextline.org); Tele MANAS 14416, also 1800-89-14416 (dghs.mohfw.gov.in); findahelpline.com loads as a helpline
directory. The 24-hour claims and Spanish for 988 are on the pages. A rebuild from today's pages gives the same
entries and sources. The stored hash of each quoted page equals today's.

## Status honesty
`verified` only for 911 and 988, each on three domains; the other three have one site and are `unreviewed_seed`.
Honest under the V-rules. No entry claims the public-use approval; public use shows no number.

## Section 7 candidates
911, 988, Crisis Text Line, Tele-MANAS and a directory are in; India 112 is recorded as left out.

## Signing, install, privacy
Shipped signatures load against the one pinned key. A changed pack and a missing signature are refused (exit 1).
Install twice is safe. All changed files read in full: no private data; the public key line carries no comment.

## Should fix (not blocking)
1. A corrected pack would not install. build_crisis_packs.py always writes version 1; reproduced: changed number,
   properly signed, install says "already installed", exit 0, old number still shown. Make the build raise the version
   above the shipped file, and make the installer say that nothing was updated when contents differ.
2. Evidence for agreement is not stored. For 911 and 988 only the NIMH address and hash are kept; the V3 check repeats
   that hash, so the second and third page cannot be traced from the pack. Record them (in doc 24 needs no re-signing).
   Hashes seen today: usa.gov/mental-health 025d96c241628f68962b4756e6f3873d345c6ba3f90bad6361b6dccbdd99f665;
   va.gov suicide-prevention c0320611818b0833310c98279dbc16e1aa9b00102d9305de57f5f330d6e325cf;
   988lifeline.org a5b03a8538e9174192562006a88d0c97bda33aa0c10c436b4368fa78917bc40a.
3. Doc 24 does not say that section 7's "other well-known helplines" for India were not assessed.

## Minor
- hours and languages are typed into the build script and not checked against the page by code.
- The build script stamps approved_by "shashi" on whatever is in its SOURCES list; the signature is the real gate.
