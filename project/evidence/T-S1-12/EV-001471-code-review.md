# T-S1-12 re-review (reviewer, 2026-12-11)
Voided by T-S1-15: three signed packs added under src/eq_safety/resources, one public key added to trusted_signers,
and the registry test "trusts nobody" replaced by one that pins exactly that key line. No loader, registry or signing
code changed. The shipped packs load through the unchanged loader; tampered or unsigned copies are refused. The pinned
test still shows that a pack signed by another key is rejected. Suite 3192 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
