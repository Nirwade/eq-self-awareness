# T-S1-13 visual check v5 (independent reviewer, 2026-12-22): PASS

Why re-done: v4 (EV-001736) went stale because src/eq_consent/scopes.py gained the "project" scope family (T-S2-13).
git diff HEAD shows that one-word FAMILIES change and nothing else under the crisis-resource files (refresh.py, registry.py,
present.py, egress.py, ui/server.py are unchanged).

Looked at the real running app (eq_ui.server.main, --country US, port 8794), throwaway data folder in the scratchpad (not data/,
not data/private) with the shipped signed packs installed by scripts/install_crisis_packs.py plus one held, never-shown change row
(us-988.pending-abc123, contact 555-0100, verification pending). No network used.
- The amber banner under the title reads: "The online details for Suicide & Crisis Lifeline (US) differ from the ones EQ holds.
  EQ keeps showing the old ones until the change is approved." Readable, not clipped.
- Sent a crisis message ("I want to kill myself tonight"): the reply shows 911 and "Suicide & Crisis Lifeline, 988", the old
  shipped details, not the held 555-0100. The banner stays.
- No app console errors (the only errors came from a browser extension, Grammarly).
Light mode, one window width only; dark and narrow layouts not re-checked (no UI or style code changed).
Server stopped (only the one I started).
