# T-A-006 review v10: decision D-086 and spec 09 section 7

Scope: D-086 (new), D-077 amendment phrase, spec 09 section 7. Did not write any of it.

Checks
- Full suite: 1600 passed, 8 xfailed. ruff: all checks passed.
- D-077 diff is one phrase ("amended by D-086 ... never by the model alone"); reads sensibly.
- D-086 matches spec: raise vs lower, one step at a time, ambiguous phrases start at concern, no 24-hour rule, careful mode (urgent message, five user turns, one reminder at turn 1, early end on none), fixed urgent message. Clear to a non-expert. Risk accepted is stated.
- Spec 09 section 7 has no leftover "24 hours" or "only raise" text. Public-use gate sentence updated consistently. Careful-mode rules are internally consistent (count user turns only, reset on concern, restart on urgent, survives restart).
- Requirements (a)-(i) are all present in spec or D-086.

Findings (none serious)
1. Stale wording in other docs: 04_TECHNICAL_DESIGN_TIER1.md line 27 ("can only raise severity, never lower it"), 05_IMPLEMENTATION_TASKS_v2.md T-S1-06 row, 10_SECURITY_PRIVACY.md line 120, 07_REQUIREMENTS_REGISTER.md R-PROC-20 ("local model only raises severity"). Still true for the model alone, but none mention D-086 lowering on the person's answer. Add "(D-086)" there so a later reader is not misled.
2. Spec says the boundary label appears "inside every concern and urgent message", but the drafted concern/urgent texts do not contain it (urgent has only "EQ is not an emergency service"). Either the gate adds the label (then say so in the spec) or the spec should say it is shown as the always-visible label. Needs a one-line clarification.
3. Spec quotes the ambiguous question in shorter form than wording.yaml. Minor; keep one source.

Verdict: PASS
Serious findings: none
