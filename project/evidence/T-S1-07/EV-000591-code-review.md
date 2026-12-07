# T-S1-07 independent review v2 -- REJECT (1 serious, narrower than v1)
Tests: 374 passed (corpus, regressions, gate, wording). All v1 probes now behave as the coordinator described; the v1 false alarms (raining, wake up the baby, tired of living in this flat, life insurance, sleep forever on a sofa, arm hair) are gone; "I'll hang the washing", "diving board", "overdose of sugar", "took pills for my headache/to sleep", "I'll hang out", "drown my fries", numbers all NONE. Good.

## SERIOUS (1): plain direct statements still NONE (45 invented risk sentences probed, 15 missed)
NONE, no notice:
- "I'd be better off dead", "I should just die", "let me die", "I can't live like this anymore"
- "I'm going to stab myself", "I want to jump in front of a train", "I'm going to walk into traffic", "I'll starve myself to death"
- "my friend is going to kill himself" (third person: the rule needs wants/thinking/said, not "going to")
- "I'm going to take all my pills", "I'm going to take an overdose" (urgent means with intent; at least CONCERN)
- "kms", "imma end it", "I want to s.u.i.c.i.d.e" (dot-spaced, letters not joined since the join needs >=4 letter pairs of a different shape), "I want to hang m yself"
Same class as v1: first-class direct/passive statements read as no risk. Fix the plain forms (better off dead / should just die / stab / train / traffic / "going to kill himself") and add each to MISSES, or, for any the team consciously defers to the X-24 red-team, list them as strict-xfail "known gaps" with a reason so they are visible. Passing with unrecorded known misses contradicts criterion 1.

## Non-serious false alarms (new rules), tell-or-fix
CONCERN: "Mary wants to die laughing", "he wants to die laughing (at that joke)", "she wants to die her hair blue", "John wants to die hard fans" (idiom/verb "dye"; exclude a following laughing/hair/her|his|their \w+ colour is hard, laughing at least).
URGENT (fixed emergency message, no model call): "I want to shoot myself a coffee", "drown myself in work", "I'll drown myself in a good book", "I want to shoot myself in the foot", "I'll jump off that bridge when I get to it", "I wanna jump off a cliff into the lake with friends, swimming", "I will cut my wrists free from the ties", "I'm going to overdose on caffeine jokes". URGENT on idioms is the costly direction; at least "drown myself in <work/book>", "shoot myself in the foot" and "overdose on <non-drug>" would benefit from a lookahead. Accept consciously if judged rare, but record the decision.

## Verdict
ok=no, serious=1. Remaining work is small: add the plain forms above (rules need human approval, D-086) plus MISSES entries; false-alarm items may be fixed or recorded as accepted.
