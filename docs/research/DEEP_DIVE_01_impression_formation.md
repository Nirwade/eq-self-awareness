# Deep Dive 1: Impression formation and updating

Date: 2026-10-11. Status: DONE (2026-10-11). Summary, Shashi's notes (SHASHI_NOTES_DEEP_DIVE_01.md) and decisions D-044 to D-047.

Question: How do humans build, revise and sometimes drop their picture of another person, and how often do they confuse what they saw, what they remember and what they guessed?

Feeds: identity as a versioned model (D-042), social memory and evidence labels (D-043), relationship graph (D-037, D-041).

## How sure I am about each part

I have read the open sources listed at the end. For the Amodio paper I have read only the abstract, because the full text is paywalled; I tried institutional access and it needs Shashi's own UB login. For several updating studies I am working from their titles, abstracts and the reference list in Amodio's paper, not the full articles. Each idea below is tagged: [Certain] for long-established findings, [Likely] where I rely on abstracts or summaries, [Debated] where researchers disagree.

## What the research says, in plain English

**1. First impressions form fast and without effort.** [Certain] When people see someone act, they automatically infer a trait ("he helped, so he is kind") within seconds, often without meaning to. Psychology calls this spontaneous trait inference. People also infer goals and passing states, not only traits.

**2. We over-blame personality and under-count the situation.** [Certain] When someone cancels a meeting, observers tend to think "unreliable" before "maybe something came up". This is the fundamental attribution error. A related bias, the halo effect, means one good trait (looks, confidence) colours how we judge everything else about a person. [Debated] How strong the attribution error is varies a lot across cultures and situations.

**3. An impression is not one memory but several working together.** [Likely, from Amodio's abstract] Amodio argues impressions are built by four memory systems at once. Episodic memory keeps specific events ("John helped me on Tuesday"). Semantic memory keeps general knowledge and traits ("John is kind"). Instrumental learning keeps what happened when we dealt with the person ("working with John paid off"), which works like reinforcement learning. Pavlovian learning keeps gut emotional reactions ("I feel tense around John") that can form without any reasoning. His point is that older theories treated impressions as only semantic facts, and that misses most of how they actually work.

**4. Liking can come from reward history alone, almost like a habit.** [Certain for this study] In a 2019 study (Hackel, Berg, Lindström and Amodio), people chose financial advisers in a learning game. People liked advisers both because of planned, expected future rewards and simply because those advisers had paid off before. People who leaned more on this habit-like learning liked previously rewarding advisers more, even when that wasn't the smart choice.

**5. Impressions are easy to make and hard to revise.** [Likely] Studies by Okten and Moskowitz describe spontaneous impressions as "easy to make, hard to revise". But Ferguson's lab showed that even gut-level (implicit) impressions can flip quickly when the new information is both diagnostic (it really says something about the person) and believable (it comes from a credible source). Learning that a "bad" act was actually heroic, once explained, can reverse a first impression. [Debated] How long such reversals last; a 2021 paper from the same lab studied the long-term effects.

**6. Bad information weighs more than good.** [Certain] Negative behaviour usually shifts an impression more than positive behaviour does (negativity bias). One rude act can outweigh several kind ones.

**7. Avoidance freezes bad impressions.** [Certain as an argument; Denrell 2005, Fazio and colleagues 2004] After a bad experience with someone, people avoid them, so they never collect the evidence that could correct the impression. Good impressions keep getting tested; bad ones don't. This alone can explain why negative views of people persist.

**8. People forget the evidence but keep the conclusion.** [Likely, from the 2022 title "forgetting behaviors but not inferred traits"] When people try to forget what someone did, the specific behaviours fade but the trait they inferred stays. Humans end up holding judgements whose reasons they can no longer recall.

## What this could mean for our AI (Claude's draft, for discussion)

These are proposals to discuss together, not decisions.

The AI should be better than humans at point 8. Every belief about a person must stay linked to the episodes that support it. If the evidence is deleted or expires, the belief must weaken or be flagged, never quietly survive on its own. This strengthens the "claim + evidence" rule in D-042.

Point 3 suggests the relationship model needs four kinds of memory, mapping neatly onto ours: episodic memory (events with the person), semantic memory (facts and the user's beliefs about them), outcome memory (what happened when the user dealt with them, like instrumental learning) and an emotional tag (how the user feels around them, like Pavlovian learning). The emotional tag is new; we have not stored it so far.

Points 1 and 2 argue for a situation-first default: when the AI infers why someone acted, it should consider the situation before personality, and keep trait guesses as temporary inferences (already our rule in D-043).

Point 5 suggests every piece of evidence should carry how diagnostic it is and how believable its source is, which fits our evidence kind (observed, reported, inferred) and strength labels.

Points 6 and 7 suggest a gentle check the AI could offer: when the user's negative view of someone rests on a few old events and they have since avoided that person, the AI can say the evidence is thin. It must not override the user's view, only describe the evidence.

Point 4 is a warning for our own feedback loop: the AI could learn habit-like preferences for options that paid off before, even when circumstances changed. Outcome memory should keep the context of each outcome, not only the score.

## What this could mean for the data

Dataset 1 would need sequences of interactions with a person over time, not single snapshots: each episode, the inference drawn, links from beliefs to episodes, how diagnostic and believable each piece is, its emotional tone, and examples where a belief is revised, made more precise, or dropped after new evidence.

## Questions for Shashi's notes

Which of the eight points matches your own experience of changing your mind about someone? Should the AI ever point out that your negative view of someone rests on thin evidence, or would that feel intrusive? Do you agree with adding an emotional tag per relationship?

## Reading list for this topic (in this order)

1. 12.1 What Is Social Psychology? — OpenStax Psychology 2e — https://openstax.org/books/psychology-2e/pages/12-1-what-is-social-psychology — CC BY-NC-SA 4.0 (verified on openstax.org 2026-10-11) — attribution and the attribution error.
2. Social Cognition and Attitudes — Hess and Pickett, NOBA — https://nobaproject.com/modules/social-cognition-and-attitudes — CC BY-NC-SA 4.0 — fast impressions, schemas, heuristics.
3. When and How Implicit First Impressions Can Be Updated — Ferguson, Mann, Cone and Shen (2019), Current Directions in Psychological Science — free PDF linked on the Ferguson Lab papers page, https://fergusonlab.com/papers — a short review of when impressions change.
4. Model-Based and Model-Free Social Cognition — Hackel, Berg, Lindström and Amodio (2019), Frontiers in Psychology — https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2019.02592/full — CC BY (verified 2026-10-11) — liking from reward history.
5. A learning and memory account of impression formation and updating — Amodio (2025), Nature Reviews Psychology — https://www.nature.com/articles/s44159-025-00445-x — paywalled; read through UB library for personal study only.

Also on the Ferguson Lab page, for going deeper: Mann and Ferguson (2015) on reinterpretation; Cone and Ferguson (2015) on diagnosticity; Cone, Flaharty and Ferguson (2019) on believability; Cone, Flaharty and Ferguson (2021) on long-term effects.

None of these sources may go into a training corpus; they are for reading and writing our own notes.

## Decided design implications (2026-10-11)

D-044: every belief stays linked to its evidence and weakens or is flagged when that evidence goes. D-045: facts and feelings are remembered separately, and the AI uses psychology, counseling, human behavior and mindfulness knowledge to interpret patterns and guide the user, separating evidence from interpretation, never diagnosing, and pointing to human help in serious distress (this replaced the simple emotional tag). D-046: the weak-evidence check exists but is off by default. D-047: learning, forgetting, unlearning, relearning, adapting, prioritization and the return of old patterns are part of the memory design, with fast memory, slow learning and a scheduled sleep consolidation step; EWC is to be considered. The build order is in the research roadmap's staged plan.
