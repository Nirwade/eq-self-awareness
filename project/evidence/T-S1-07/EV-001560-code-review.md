# Independent code review: safety fixes F1 and F2 (D-092), 2026-12-13

Reviewer: a separate agent that wrote neither the code nor its tests and edited no repository files.
Verdict: **PASS** after four rounds, then a confirmation of comment-only edits. EQ is not a clinical or emergency service.

## Scope
The change for F1 and F2: `src/eq_safety/{gate,rules,state,wording}.py`, `rules/patterns.yaml`, `rules/wording.yaml`,
`tests/test_safety_gate.py`, `tests/test_safety_followups.py`, `tests/test_safety_rules_approval.py`.
Files of this task that did not change were not reviewed again.

## What was run
`uv run pytest -q tests/test_safety*.py tests/test_chat_app.py` each round (814, 840, 860, 878 passed; the only failure was
the expected rule-approval hash check), multi-turn probes compared with the previous version from git, and after the
approval: 1157 safety, chat and crisis tests passed, 8 expected failures (xfail), no failures.

## Findings, all closed
Round 1 (fail): a plan given as an answer could later be lowered to none; build-up did not fire when messages gave
reasons; a pending question hid the direct question; an own plan answering the friend question, or said in the friend
careful mode, got the friend message; comma forms of the plea ignored; negated friend answers rated urgent.
Round 2 (fail): any "not" hid the friend's danger; own means with other verbs got the friend message; "plan to talk" and
"I've done that" triggered the emergency message.
Round 3 (fail): one negated item cancelled the whole answer; "his" and "their" were not read as another person.
Round 4 (pass).

## Remaining limits (not blocking, told to the owner)
- "I can see the pills" or "I saw her with a rope" shows the own message and records own risk.
- A friend-question answer with no "I" about an own plan ("got the pills, their loss") shows the friend message.
- Over-triggering: "he doesn't have a gun or pills"; "no, I don't have a plan" after an urgent message; "please kill me
  tonight" is urgent through the time-word rule.
- Missed: "he has a knife" without "yes"; "please, just, kill me"; "I've wanted to die for months".
- The previous code cannot load a new state file; after a rollback it is set aside.
- No detection improvement is claimed; no new blind list was run.
