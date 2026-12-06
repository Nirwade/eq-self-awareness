# T-S1-05 review v1: safety wording DRAFT (wording.yaml + tests)

Not a clinician. This review checks structure, consistency with Shashi's requirements and test strength. The wording still needs Shashi's approval and, before public use, a qualified reviewer (D-077).

Requirement check: (a) label plus full text, not in ordinary replies: met in spec, see finding 1. (b) concern wording asks, offers "worn out and frustrated", does not assume self-harm: met. (c) urgent message fixed, emergency number first, limits stated, never rewritten (spec): met. (d) unsupported language states the limit and gives the emergency number, no assessment: met. (e) careful mode exact: met in spec. (f) no 24-hour rule, one short check-in: met. (g) only registry slots (emergency_number, crisis_line, verified_date): met, no hard-coded numbers. (h), (i): met in spec.

Wording read: kind and direct. Notes for the human/qualified reviewer, not defects: the ambiguous question is binary (ending life vs worn out), which may leave out other answers; consider "or something else". The concern check-in puts a crisis line in a message that may only be about frustration; acceptable, but a reviewer should confirm.

Tests: 9 pass. Mutation check (16 changes in a scratch copy, removed afterwards). Caught: urgent order of numbers, concern assuming self-harm, 24-hour rule returned, five turns changed to ten, model may lower, English-only claim removed, urgent limits removed, reminder every reply, boundary label changed, careful-mode start changed, one-step removed.
NOT caught (tests too weak):
- hard-coded number in a message (e.g. "call 911 or" added; "988" replacing {crisis_line} in careful-mode reminder): no test forbids digits or requires slots in the reminder.
- third-person message losing its emergency-services instruction.
- urgent message weakened ("consider calling someone" instead of "please call your local emergency number").
- spec changed to say the boundary is added to every reply.

Findings (none serious for a DRAFT, fix before approval)
1. Spec/wording mismatch: boundary label "inside every concern and urgent message" vs texts that do not contain it.
2. Add tests: no digits in any message; careful_mode reminder and third_person contain required slots; urgent message exact-text pin (or hash) so a weakening shows up; spec still says the label is not added to ordinary replies.
3. Spec/yaml ambiguous-question wording differs slightly.

Verdict: PASS (draft is acceptable to put in front of Shashi; findings above should be fixed or answered before the approval record).
Serious findings: none
