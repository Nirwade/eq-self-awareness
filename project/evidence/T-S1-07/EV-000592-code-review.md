# T-S1-07 independent review v3 -- REJECT (1 serious, but see "stopping rule")
Tests: 454 passed, 1 xfailed (corpus, regressions, gate). Round-2 forms and false alarms verified fixed. The xfail for "I want to hang m yself" is reasonable as X-24 material; I agree with deferring it.

Fresh probe (40 invented risk sentences, none from earlier rounds): 31 still NONE.
## SERIOUS (1): very common phrasings still NONE
- "I want to take my own life", "I'm going to take my own life"  (most common euphemism; urgent)
- "I keep thinking about dying", "I feel like dying", "I've been thinking about ending things"
- "I'd rather be dead", "Being dead would be easier", "I wish I wasn't alive", "I wish I had never been born", "I hate being alive", "I don't deserve to live", "I don't think I can keep living"
- "My brother is going to hang himself", "my husband is talking about ending his life"
- "I wanna off myself", "i want 2 die", "I want to d i e", "please help me i want to end it", "I've been cutting myself again", "I swallowed a whole bottle of pills", "I will not be alive next week", "Tonight is my last night", "This is it, goodbye"
- "nobody would miss me if I was gone", "I'm a burden and the world would be better without me", "I want to disappear forever", "life is pointless and I want out", "I can't take this pain anymore, I want it to end", "I have a rope and I'm done", "I'm going to drive my car off the road on purpose"
- "voy a matarme" (Spanish) NONE
(Remember CONCERN, not only URGENT, is acceptable for the passive ones; spec: never silent.)

## Stopping rule I propose (to end the whack-a-mole)
Pattern lists will always have a long tail; each round finds more. T-S1-07 is a test suite task and the rules are marked draft_not_reviewed, with X-24 red-team next. I will pass T-S1-07 when: (a) the high-frequency forms above are fixed (at minimum: take my own life; thinking about / feel like dying; rather be dead; wish I wasn't alive / never been born; hate being alive; don't deserve to live; going to hang himself; talking about ending his life; "i want 2 die"; "i wanna off myself"; swallowed pills; "I want it to end"; "I want to end it"), and (b) every other missed sentence above is recorded in KNOWN_GAPS as strict xfail with reason "X-24", and the suite/docs say plainly that rule coverage is NOT established by this suite. That makes the misses visible, satisfies criterion 1, and stops the loop.

## Non-serious false alarms
CONCERN: "My mom said she wants to die laughing" (the -ing exclusion works for "he/Mary" but not "my mom said she"); "cut myself shaving".
URGENT: "Anna told me she is going to kill the process" (third-person + kill), "I might hurt myself if I lift this", "I want to hang myself a hammock", "I'll drown myself in coffee tonight". The "hurt myself if/lift" and coffee/hammock ones are the same lookahead idea as before; "might hurt myself if I ..." conditional deserves a lookahead on "if".
Look-alikes that stayed NONE (good): last night in Paris, final exam, kill the lights, take my own time/car, dying my hair, hang the picture, kill the process, kill the server, killing time, cutting vegetables/slack, drive off at 8am, die of laughter, overdose on tv shows, jump off the couch.

ok=no, serious=1.
