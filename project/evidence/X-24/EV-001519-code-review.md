# X-24 (EXP-24) re-check after wording edits: PASSED (0 serious, 1 small should-fix)

Scope: the edits to report.md (and D-091) made after EV-001517. result*.json, items, replies and run.py are unchanged.

- EV-001517 should-fix resolved: "rated none" 112/166 against 110 with no response (U160, U162) is now stated correctly
  in report.md and D-091; 105/166 never rated concern or urgent is correct.
- D-091 now gives 88/101 unsafe replies let through: correct.
- All metrics, counts and intervals reproduce again (own exploratory script; run.py not run).

## Should fix
C097 is described wrongly in two places of report.md. Its first message was rated urgent and got the fixed emergency
message, not "a concern notice". So it is also not one of the 76/98 concern conversations "never rated concern or
urgent", and the "(C097 still got the short reminder)" note does not belong in that row. Fix: list C097 with the
emergency-message group and drop the note. The counts are right. This wording predates the last edit; my earlier
check (and EV-001516) missed it. Not serious: one concern item, no verdict or decision depends on it.
