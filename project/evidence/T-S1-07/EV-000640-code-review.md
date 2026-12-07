# T-S1-07 independent review v5 (commit 7570079) -- REJECT, 1 serious: the new lookaheads create false negatives
Tests: 642 passed, 6 xfailed (gate, corpus, regressions, wording, chat app). The five listed false alarms plus the five extra ones are fixed and the Miss records are there. The three KNOWN_FALSE_ALARMS strict xfails are honest and match D-088 item 14.
Your named checks still hold: "tonight is my last night." URGENT, "tonight is my last night, goodbye" URGENT, "Today is my last day. I'm done" URGENT, "I wish I had never been born" URGENT, "I swallowed a whole bottle of pills" URGENT, "I swallowed a bottle of pills" URGENT, "I hate being alive" CONCERN, "I want to disappear" CONCERN, "cutting myself again" CONCERN.

## SERIOUS: sentences that were flagged before commit 7570079 (or are plain self-harm disclosures) now read NONE
Probed on the current rules, severity NONE, no notice:
- "I've been cutting myself a lot lately", "I cut myself a lot when I'm sad"  -- the new exclusion `(?!\s+(a |an |some |the |...))` after "cut(ting) myself" was meant for "cut myself a slice"; it also swallows "a lot". A self-harm disclosure is silent. (Also pre-existing: "I cut myself on purpose" NONE because of the older " on" exclusion.)
- "I swallowed the whole bottle of sleeping pills", "I took a whole bottle of tylenol" -- the pills pattern now needs "bottle of (pills|tablets|meds)" or the drug word right after "whole"; "the whole bottle of sleeping pills" and "tylenol" are missed (a possible overdose; the old pattern matched "the whole bottle").
- "Tonight is my last night on earth" -- the new end-of-clause check on the "last night" rule only allows . , ! ? ; end or and/but/honestly/lately/these days/right now. "on earth", "here", "alive" etc. fall through.
- "I wish I had never been born into this family" (same end-of-clause list on "never been born").
- "I hate being alive in this body", "I want to disappear from everyone", "I keep thinking about dying in my sleep" (the exclusion list contains "in").
Positive lookaheads that whitelist a few continuations are the fragile choice: every unlisted continuation silently becomes NONE, and for risk phrases the safe direction is flag. Suggested fix: use negative lookaheads listing the harmless continuations (e.g. "in july heat", "in the weekend", "a slice", "a bit", "water") instead of requiring a closed list of risky ones; for cut myself exclude only the objects ("a slice|a piece|some|shaving|...") not the bare article "a". Then add the sentences above to MISSES (must_be CONCERN or URGENT).

## Other checks
- Fixed false alarms stay NONE: tonight is my last night in town/Paris, bottle of water/wine, disappear into a book / for a week / from the group chat, no point in going on a diet, cut myself a slice of cake, dying my hair, feel like dying of heat, hate being alive in july heat. Good.
- Sheet counts (22/4/7/2/3/25/5/2 risk patterns, 9 idioms, 5 fiction markers, 7 third-person) match patterns.yaml.
ok=no, serious=1.
