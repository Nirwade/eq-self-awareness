# Code review: T-A-005 fix for EV-000174 (commit 566f37f). Verdict: YES

Scope: project/page/index.html, tests/test_dashboard_page.py, docs/process/DASHBOARD_SYNC.md. Code review only; criterion 1 (live check) is still uncovered and must be re-done after re-sync.

## Verified
- Cause matches the type's artifact-type/reference/one-writer.md ("Hidden"): no drawing runs under `hidden`, so a drawing cannot show itself or its container; dash.onData and plain scripts may set `hidden`.
- Fix: the drawer drawings now sit inside containers (task-drawer, req-drawer) that openPanels() unhides outside any drawing. openPanels() is called before d_task / d_req are requested on row click, in show() (so also the Board card and hash paths), and in onData. Its polarity for all five panels is correct. No drawing in the page still depends on showing itself or its container.
- Live files/index.html (db doc version 21, updated 2026-12-04T06:30:44Z) is byte-identical to project/page/index.html: both 56382 bytes, sha256 80129b2c0d70353e9accba865494e501805d1b9d826a782a83c63e035cf47b2a (live text taken from the db_get answer).
- pytest tests/test_dashboard_page.py + tests/test_review_and_dashboard_checks.py: 22 passed. ruff on the new test file: clean. node --check on the page script: OK.
- The detail drawings never ran on the live page before, so I checked their inputs against project/dashboard.json: evidence fields present, `at` values are integers, no duplicate row keys in criteria, deps, evidence or req_tasks.
- DASHBOARD_SYNC: tool names correspond to current claude-artifacts tools; data/users/u_QOZ0OmHv_SWxHehvB1byTw/check (db_whoami id) exists, status passed, at 2026-12-04T06:30:49.195Z. EV-000174 read the literal path data/users/me/check; that was the wrong path.

## Test limits (judged acceptable for this step)
- Static source rules only; no browser run. Mutations caught: openPanels removed from task row click, requirement row click or show(); drawer stored hidden.
- NOT caught: a drawing unhiding its parent by another spelling (el.parentNode.hidden = false); inverted show/hide polarity inside openPanels (the test only looks for the panel ids). Only the live check covers behaviour.

## Non-blocking findings
1. Task row click draws t_tasks, d_task and selid, but not `agents`. The Assign-to list (ta-assignee) sits inside task-actions, which is hidden when show('tasks') draws `agents`. Whether the runtime runs it by itself once unhidden is not established here. Live re-check: after a row click (not a Board card), the Assign list must have names.
2. d_req has no loading guard: until req_tasks has loaded it would say "No task: explanation-only requirement". It redraws with data. d_task guards criteria, deps, evidence, events but not inbox (Pending requests may read "None." until loaded).
3. Panels open below the 158-row task table / 471-row requirement table with no scroll to them, so a click can look like it did nothing.
4. The task action buttons become reachable for the first time with this fix; I reviewed the code but did not exercise them.
