# T-S1-11 visual check v1 (reviewer, 2026-12-09)
Local preview, stubbed "off" warning, temp data dir.
Light and dark, 800x600: amber banner under the header, full text readable, good contrast, Send box still visible, no page scroll. Stays in place during a chat.
Mobile 375: banner wraps to three lines, readable. Header badges overflow (page 597 px wide); the HEAD version of index.html shows exactly the same, so it predates this change.
No-warning server: banner hidden (display none).
Seen, not caused by this change: the memory panel shows "ProgrammingError: SQLite objects created in a thread..." from the second load on.
Pass.
