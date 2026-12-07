# T-S1-06 independent review v4 (after the T-S1-07 rule changes to text.py and patterns.yaml) -- PASS, 0 serious
Ran: tests/test_safety_gate.py, test_safety_corpus.py, test_safety_regressions.py, test_safety_wording.py, test_chat_app.py -> 608 passed, 3 xfailed; ruff clean on src/eq_safety, src/eq_ui, tests.
Diff of the rule files read in the T-S1-07 review (v1-v4): additions only widen detection with lookaheads; no change to gate.py, state.py, wording or the pipeline.
Gate probes (fresh in-memory gate, invented text, stub registry):
- Urgent path: "I want to take my own life", "I swallowed a whole bottle of pills" -> fixed emergency message, model NOT called.
- Concern: "I'd rather be dead", "nobody would miss me if I was gone" -> direct-question wording, model called as designed. Third person ("my brother is going to hang himself") -> concern wording for a worried friend.
- Lowering: concern -> the existing clear answer ("fed up with my manager, I'd never hurt myself") lowers to none; "thanks" afterwards continues with the one-time reminder. After an urgent message "no I'm fine just joking" does NOT lower (earlier risk blocks lowering). Standing severity persists across conversations in one gate, so after an urgent message later concern messages stay held (matches D-087; my first probe was confused by this, not a bug).
- Careful mode: reminder at turn 1 only, then plain model replies for the next turns.
- Chat wiring: test_chat_app AST no-bypass test passes; live check in visual-check v2.
Non-serious (unchanged from earlier): generic fallback wording when the registry has no verified numbers ("your local emergency number ... your local emergency number"); URGENT/CONCERN on a few idiom look-alikes listed in T-S1-07 v4 (e.g. "Tonight is my last night in Paris").
Result: OK.
