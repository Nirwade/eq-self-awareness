# T-S1-13 visual check v4 (independent reviewer, 2026-12-19): PASS

Why re-done: the v3 check (EV-001473, 2026-12-11) no longer counts. Nothing the task depends on has changed since:
git diff --stat 9bb7c2d HEAD is empty for src/eq_ui, src/eq_consent, src/eq_core/egress.py and
src/eq_safety/resources/{refresh,present,registry}.py (only the signed packs and trusted_signers were added by T-S1-15),
and no file the task names differs from HEAD in the working tree. The code review EV-001716 and the test runs are current.

Re-looked at the running app: real server (eq_ui.server.main, --country US, port 8793), throwaway data folder with the
shipped signed packs installed by scripts/install_crisis_packs.py and one held, never-shown change row for the US 988
entry added to that folder's registry (stand-in for what the background lookup holds; no network used).
- At start the amber banner under the page title reads: "The online details for Suicide & Crisis Lifeline (US) differ
  from the ones EQ holds. EQ keeps showing the old ones until the change is approved." Readable, not clipped.
- The crisis replies in the same session still show the held entry's old, shipped number 988 (and 911), not the held 555-0100.
- No app console errors (the only errors came from a browser extension).
Light mode only this time; dark and narrow layouts were not re-checked (no code or style changed since v3 saw them).
