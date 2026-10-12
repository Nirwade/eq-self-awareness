# Deep Dive 2: Memory types and how memories change over time

Date: 2026-10-11. Status: DONE (2026-10-11). Decisions D-048 to D-051; Shashi's notes in SHASHI_NOTES_DEEP_DIVE_02.md.

Question: What kinds of memory do humans have, how do memories strengthen, fade, change and get reorganised over time, and what should our AI's memory copy or improve on?

Feeds: build stages 1 (evidence-linked memory store), 2 (strength, fading and retrieval) and 4 (scheduled "sleep" consolidation); decisions D-031, D-038, D-042, D-044, D-047; research topic 14.

## How sure I am

Every source in the reading list was opened and checked on 2026-10-11 (by me or a research helper), and the findings below come from what those sources say, not from memory alone. Tags: [Certain] long-established; [Likely] supported but with open questions; [Debated] researchers disagree. Rasch and Born (2013) on sleep is cited from its abstract only; I could not open the full article.

## What the research says, in plain English

**1. There are different kinds of memory.** [Certain] Episodic memory holds specific events with a time and place ("on Tuesday John helped me"). Semantic memory holds general facts and knowledge ("John works at Google"). There are also non-declarative memories such as skills and habits, which you use without consciously recalling them. The episodic/semantic split comes from Endel Tulving; the two systems are separate but constantly feed each other (Renoult and Rugg).

**2. Memories fade fast at first, then slowly.** [Certain] Ebbinghaus measured this in the 1880s, and Murre and Dros (2015) repeated his experiment and got almost the same curve. Most forgetting happens in the first hours and days; after that the curve flattens. One new detail: the curve is not perfectly smooth. There is a small upward jump around the 24-hour point, which the authors link to sleep.

**3. Forgetting is not always loss.** [Certain] Ebbinghaus's "savings" method shows that relearning something is faster than learning it the first time, even when you cannot recall it any more. Some trace stays.

**4. Using a memory makes it stronger, especially when you actively recall it.** [Likely] Testing yourself (retrieval practice) helps long-term memory more than re-reading (Roediger and Karpicke, 2006, abstract). Repetition spread out over time also beats cramming, and the best gap between repetitions grows the longer you want to remember something (Cepeda and colleagues, 2006, a review of 839 measurements).

**5. Memory strength follows how often and how recently something was used.** [Certain] In the ACT-R model of memory, each use of a memory adds a little strength that then decays; the total strength depends on how many times and how recently it was used. The decay constant is usually fixed at 0.5 (Anderson, Budiu and Reder, 2001). Anderson and Schooler's argument is that this matches how often things actually come back in real life, so it is a sensible way to predict what will be needed.

**6. Sleep reorganises memory.** [Likely] Sleep is not just a pause. During deep (slow-wave) sleep the brain replays recent memories and moves them into long-term storage; being awake favours taking in new information, sleep favours consolidating it (Rasch and Born, 2013, abstract only).

**7. Two learning systems.** [Certain as a major theory] The hippocampus learns specific experiences quickly; the neocortex slowly builds general, structured knowledge, partly by replaying hippocampal memories. The 2016 update (Kumaran, Hassabis and McClelland) adds two points that matter for us: replay can be weighted toward what matters for current goals, and new information that fits what you already know can be learned fast even by the slow system.

**8. Recalling a memory can change it.** [Debated in the details] When a memory is reactivated, it can briefly become open to change and is then stored again, possibly updated, weakened or strengthened. This is called reconsolidation (Lee, Nader and Schiller, 2017). The effect is real in many studies but has replication problems, which the authors discuss.

**9. Over time, details fade and the gist remains.** [Certain] Older episodic memories lose specific details and become more like general knowledge, while the main point survives.

**10. Memory errors are side-effects of useful features.** [Certain] Schacter's "seven sins of memory" (1999): transience (fading), absent-mindedness (not paying attention), blocking (can't retrieve), misattribution (remembering the wrong source), suggestibility (taking in suggested details as memories), bias (current beliefs and mood rewriting the past) and persistence (unwanted memories that keep coming back). He argues they come from good design choices such as keeping the gist and dropping detail.

**11. AI systems already copy some of this.** [Certain for what the papers describe] Generative Agents (Park and colleagues, 2023) store every observation in a memory stream and retrieve memories by adding three scores: recency (exponential decay, factor 0.995 per game hour), importance (rated 1 to 10 by the model) and relevance (similarity to the current situation). They also create "reflections", higher-level summaries that point back to the memories they came from. MemGPT (Packer and colleagues, 2023) moves information between a small working context and larger storage, like an operating system's memory. A 2024 survey (Zhang and colleagues) maps the wider field.

## What this means for our build stages (Claude's proposals)

**Stage 1, evidence-linked memory store.** Store episodic memories (events with time, place, people, feelings) and semantic memories (facts, beliefs, preferences) as separate kinds, with links from every semantic memory back to the episodes behind it (D-044). Habits and patterns go in behavioral memory, also linked to episodes. Each memory records its source, so misattribution (sin 5) can be checked: who said it, when, and whether it came from the user or from the AI.

**Stage 2, strength, fading and retrieval.** Give each memory a strength that rises with use and fades over time, using the ACT-R idea (many uses and recent uses make a memory stronger, decay constant around 0.5) as the starting candidate; the exact formula is research topic 14. Retrieve by recency, importance and relevance, as in Generative Agents, which is already proven in a working system. Faded memories are never deleted automatically; they become cleanup candidates (D-031), and savings means a faded memory can come back quickly when new evidence matches it.

**Stage 4, scheduled "sleep".** Run consolidation as a batch job, ideally daily, matching the 24-hour jump in the forgetting curve. The job replays recent episodes, prioritising those that are important or related to the user's goals (Kumaran 2016); turns repeated episodes into semantic or behavioral memories that link back to their sources; lets old episodes keep their gist while details fade; and produces reflections like Generative Agents, always with links to evidence.

## Open questions for Shashi's approval

1. **Should recalling a memory make it stronger?** In people it does. For our AI I propose a split: retrieval refreshes how recent a memory is, but a belief only gets stronger from new evidence, never from being recalled. Otherwise the AI would grow more confident in a wrong belief just by thinking about it often, which is the same trap as bias and suggestibility. I recommend this split.

2. **Does memory fade while the user is away?** If you don't use the app for a month, real-time decay would weaken everything. Options: fade by real time (simple, human-like) or pause fading when there is no activity. I recommend real time for recency, but never letting important memories (identity, goals, key relationships) drop below a floor.

3. **Suggestibility guard.** The AI must not store its own suggestions as the user's memories. If the AI says "maybe you felt ignored" and the user doesn't confirm, that stays an AI inference (D-043), never a user memory. I recommend making this a fixed rule.

4. **Persistence: a "don't bring this up" control.** People sometimes want a memory kept but not raised again. I recommend a per-memory flag the user can set, separate from deletion.

5. **Updating on recall (reconsolidation).** When a memory is retrieved and contradicted, the AI updates it then, keeping the old version in history (D-042). I recommend this; it matches the research and our versioning rule.

## What this means for the data

Every memory item needs: kind (episodic, semantic, behavioral and so on), creation time, last-used time, use count, importance, context, source (user, AI inference, document), links to evidence, version history and the "don't bring up" flag. Training examples for Dataset 1 should include memories that fade, get consolidated into summaries, get corrected on recall, and come back after fading.

## Reading list (in this order)

1. Psychology 2e, Chapter 8 Memory, sections 8.1 to 8.4 — OpenStax — https://openstax.org/books/psychology-2e/pages/8-summary (chapter summary page; use the table of contents there to open 8.1 to 8.4) — CC BY-NC-SA 4.0.
2. Memory (Encoding, Storage, Retrieval) — McDermott and Roediger, NOBA — https://nobaproject.com/modules/memory-encoding-storage-retrieval — CC BY-NC-SA 4.0.
3. Replication and Analysis of Ebbinghaus' Forgetting Curve — Murre and Dros (2015), PLOS ONE — https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0120644 — CC BY.
4. The Seven Sins of Memory — Schacter (1999), American Psychologist — https://sites.harvard.edu/schacter-memory/files/2022/09/schacter1999.pdf — author-hosted, APA copyright, free to read.
5. What Learning Systems do Intelligent Agents Need? Complementary Learning Systems Theory Updated — Kumaran, Hassabis and McClelland (2016) — https://web.stanford.edu/~jlmcc/papers/KumaranHassabisMcClelland16FinalMS.pdf — author preprint, free to read.
6. Generative Agents: Interactive Simulacra of Human Behavior — Park and colleagues (2023) — https://arxiv.org/abs/2304.03442 — read the memory-stream, retrieval and reflection sections.

Optional, going deeper: An update on memory reconsolidation updating — Lee, Nader and Schiller (2017), accepted manuscript at https://research.birmingham.ac.uk/files/40975303/LeeNaderSchiller_TICS_JLedits_ds_jl.pdf (CC BY-NC-ND 4.0; the repository forbids text mining and AI training). Distributed Practice in Verbal Recall Tasks — Cepeda and colleagues (2006), https://www.evullab.org/pdf/CepedaPashlerVulWixtedRohrer-PB-2006.pdf (author-hosted). MemGPT — Packer and colleagues (2023), https://arxiv.org/abs/2310.08560 (CC BY 4.0). Memory survey — Zhang and colleagues (2024), https://arxiv.org/abs/2404.13501. Base-level learning equation with decay 0.5 — Anderson, Budiu and Reder (2001), https://www.cmu.edu/dietrich/psychology/memorylab/publications/01_jra_rb_lmr.pdf.

Not verified: Rasch and Born (2013), "About sleep's role in memory" (Europe PMC lists a free copy, PMC3768102, but it could not be opened); Roediger and Karpicke (2006) and Anderson and Schooler (1991) have no official free copy.

None of these sources may go into a training corpus; they are for reading and writing our own notes.

## Questions for your notes

Which of Schacter's seven sins do you notice most in yourself? Do you agree a belief should never get stronger just from being recalled? What would you want the AI to do with memories you'd rather not revisit?

## Decided (2026-10-11)

All five open questions were approved as recommended, recorded as D-048: recall never raises confidence, only new evidence does; important memories have a minimum strength; the AI never stores its own suggestions as the user's memories; a "don't bring this up" flag exists; contradicted memories are updated with history kept.

## Comparing Shashi's notes with the research (Claude, 2026-10-11)

Transience: matches Schacter, and the wish to check details against the original event is exactly D-044.

"Confirmation bias": not one of Schacter's seven by name. The closest sin is bias, where current beliefs and feelings reshape how the past is remembered. The example given (focusing on details that support one view) also matches deep dive 1 on impressions that are easy to form and hard to revise. The design response (separate facts from assumptions, offer other explanations) fits D-043 and D-046.

Persistence: matches Schacter. One caution from the research: simply trying to push an unwanted thought away can make it come back more (Wegner's ironic process theory, cited in Amodio 2025's reference list). Diverting toward positive things is one useful strategy, but the emotion-regulation research (topic 6) points to reappraisal (seeing the event differently) and acceptance as better supported than suppression. Repeated, distressing intrusive memories fall under the D-045 safety boundary: the AI supports, and points to human help when needed.

Q2: fully consistent with the research and with D-048 rule 1.

Q3: consistent with D-048 rule 4 (the "don't bring this up" flag), and adds two new ideas: the user labels what a memory means to them (painful, embarrassing, fun, moved past), and that label can change over time. Research supports the second point: the negative feeling attached to memories tends to fade faster than the positive feeling (the fading affect bias; to be verified with a source in topic 6). One conflict to resolve: "keep only the lesson" for moved-past memories would delete the evidence behind the lesson, which D-044 and D-048 forbid unless the user asks.

## Follow-up decisions (decided 2026-10-11: A approved as D-049; B decided as option A, D-050; unwanted memories D-051)

A. User-set emotional meaning for memories: painful, embarrassing, fun, moved past or neutral, changeable over time with history kept; handling rules per label as in Shashi's Q3.

B. Moved-past memories: keep the event archived and linked to its lesson but never raised (recommended), or delete the event and keep the lesson as a user-confirmed statement.
