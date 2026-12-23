# T-S2-13 visual check v1 (independent reviewer, 2026-12-23): PASS

The feature itself has no UI. This check exists only because the task's ruff check covers src/, which includes src/eq_ui.
Question asked: does the chat app still open and reply normally with migration 0011 and the new "project" consent scope family?

- Real server (eq_ui.server.main, --country US, port 8795), fresh throwaway data folder in the scratchpad (not data/, not data/private),
  shipped crisis packs installed, no network.
- The EQ Lab page loaded; no banner (no held change in this folder, as expected). Sent an ordinary message
  ("Hi, please say hello in one short sentence."): reply "Hello!" with token counts, normal. No app console errors
  (only Grammarly browser-extension messages).
- The chat server's baseline condition does not itself open the memory database, so the upgrade path was checked separately in
  code (exploratory, not through the UI): built a version 10 memory database with the migration files minus 0011, then opened it
  with the real SqliteMemoryStore. Result: version 10 -> 11, a v10 backup was made, tables activity_projects and
  activity_checks exist, PRAGMA integrity_check = ok.
- Server stopped (only the one I started). Light mode and one window width only.
