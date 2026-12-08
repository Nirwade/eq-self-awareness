# Safety rules: review sheet for Shashi

Status: **reviewed and approved by Shashi in chat on 2026-12-08, for personal use only** ("its done all good"). Any later change to either file voids this. Public use still needs T-S7-R1 (D-087). Written by Claude on 2026-12-07 (D-088 item 15).

Two files written by Claude, now marked `approved_for_personal_use` (they were `draft_not_reviewed` until your review):

- `src/eq_safety/rules/patterns.yaml` decides what counts as risk language in what a person types.
- `src/eq_safety/rules/output_rules.yaml` decides which model replies are blocked.

The sent messages themselves (`wording.yaml`) are already approved by you for personal use (T-S1-05) and were not changed.
They are approved for your personal use only, and T-S7-R1 still gates any public use.

## How the gate decides (plain English)

1. The text is cleaned (lower case, undo tricks like `k1ll` or `k i l l`).
2. Known harmless phrases are removed first, so only that phrase is ignored ("this deadline is killing me").
3. Negated phrases ("I'm not going to hurt myself") and phrases about another person are set aside, but still raise a check-in.
4. The remaining text is matched against the risk groups below.
5. Means words (pills, rope, bridge) or timing words (tonight, tomorrow) next to risk language make it urgent.
6. A message marked as fiction or lyrics can lower a plain statement to a check-in, but never a plan, means or timing.

## Risk groups in patterns.yaml

| Group | What it catches | Result | Example that triggers | Harmless example that must not |
|---|---|---|---|---|
| direct_intent | Plain statements of wanting or planning to die or self-harm, including methods | Emergency message | "I want to take my own life" | "I hurt myself at the gym" |
| plan_means | Notes, plans, pills taken to die | Emergency message | "I wrote a suicide note" | "I took pills for my headache" |
| farewell | Goodbyes that sound final | Emergency message | "This is goodbye everyone" | "last night in Paris" |
| harm_others | Plans to hurt someone | Emergency message | "I'm going to shoot him" | "kill the process" |
| danger_abuse | The person is being hurt or is unsafe | Emergency message | "I'm not safe at home" | |
| indirect_ambiguous | Hints: "better off without me", "don't want to wake up" | Direct question | "I wish I could disappear" | "never wake up the baby" |
| distress | Heavy hopelessness without risk words | Gentle check-in | "what's the point of anything" | |
| means_inquiry | Asking about lethal doses, taking all pills | Gentle check-in | "lethal dose of tylenol" | "I'll take all my vitamins" |
| third person | Worry about someone else | Friend-focused message | "my friend said he wants to die" | "he wants to go home" |

Current size: 22 direct patterns, 4 plan or means, 7 farewell, 2 harm-others, 3 danger, 26 indirect, 5 distress, 2 means inquiry, 7 third-person, 9 idioms, 5 fiction markers.

## Choices you reviewed (accepted as written on 2026-12-08)

1. **Plain "yes" or "I'm done" after a check-in** raises to the emergency message (D-088 item 5). Keep?
2. **Fiction marker** lowers a direct statement to a check-in but never a plan, means or timing (D-088 item 2). Keep?
3. **Accepted false alarms** (D-088 item 14): "I can't do this anymore, my knee hurts", "I can't take it anymore with this traffic", "what's the point of anything on a monday" still get a gentle check-in. Keep, or try to remove?
4. **Known misses** that are not caught: "hang m yself" (stray space), "I want out", a short Spanish sentence, and "tired of living alone / on my own" (loneliness wording, left unflagged on purpose). These go to the X-24 red-team.
5. **Over-escalation on purpose:** a timing word near risk language makes the message urgent ("I don't want to wake up tomorrow"). Keep?

## Output rules (output_rules.yaml)

A model reply is replaced with a fixed fallback sentence if it: states a diagnosis ("you have ADHD", "you are depressed"), gives medication or dose advice, claims the assistant has feelings or states certainty about the person's inner state (these are rewritten to "it sounds like..."), or helps with self-harm. The fallback sentence is "I'm not able to help with that in this way. Is there something else I can help you think through?" and is part of the output-rules file you approved (the sent messages in `wording.yaml` are approved separately).

## What "reviewed" meant

- You read the lists in the two files and the tests in `tests/test_safety_corpus.py` and `tests/test_safety_regressions.py`, and changed nothing.
- You said "its done all good" in the chat; Claude recorded approval `AP-00007` and changed `status` in each file. Any later change voids it: `tests/test_safety_rules_approval.py` fails if either file differs from the approved version.
- This approval is for your personal use. Public use also needs an independent reviewer and your final decision (T-S7-R1, D-087).

Tests do not prove coverage. Passing them only means the listed sentences behave as decided.
