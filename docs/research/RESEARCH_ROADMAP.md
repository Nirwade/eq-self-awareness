# Research Roadmap (draft v0.3)

Date: 2026-10-04. Status: DRAFT v0.3 (topic 14 and the staged build plan added 2026-10-11; topic 1 done; topic order review pending). Follows D-026 (research before math and dataset design).

## Purpose

This roadmap lists every research topic the Human Behavior AI needs before we design Dataset 1. Each topic has a question to answer, the part of the design it feeds, sources to read, and what it might mean for the data. Each topic has a clear finish line, so we know when the research is enough.

## How each deep dive works

Claude finds and verifies sources and writes a plain-English summary of the key ideas, marking what is well established and what is debated. Shashi reads and writes his own notes in his own words (D-032). Together we write the design implications: what the finding changes in the AI's design and data. A topic is DONE when it has (1) Shashi's notes, (2) a short findings summary with confidence levels, and (3) written design implications, all saved in `docs/research/`.

## Rules for sources

These sources are for reading and learning. They are not training data. Free to read is not the same as free to reuse: most sources below keep their copyright or use NonCommercial licenses (CC BY-NC-SA, CC BY-NC-ND). Before any text enters a corpus it goes through the license stage. Paywalled papers can be read through UB library access for personal study only and never go into the corpus.

Verification: VERIFIED means the page was fetched and title, authors and access matched (2026-10-04). NOT VERIFIED sources are listed separately and must not be relied on until checked. PubMed Central pages blocked automated checks, so several PMC links still need checking in a normal browser.

OpenStax Psychology 2e license (resolved 2026-10-11): the openstax.org pages state Creative Commons Attribution-NonCommercial-ShareAlike 4.0 (CC BY-NC-SA). Claude's earlier reading of "CC BY 4.0" came from a university adaptation (open.maricopa.edu) and does not apply to the original. Treat OpenStax as non-commercial.

## Order

1. Impression formation and updating (DONE 2026-10-11)
2. Memory types and memory over time (DONE 2026-10-11)
14. The math of learning, forgetting and consolidation (next; summary drafted 2026-10-11)
3. Social cognition and theory of mind
4. Trust and close relationships
5. Emotion and decision-making
6. Emotion regulation
7. Reward learning and prediction error
8. Personality and its stability
9. Metacognition and confidence
10. Fast and slow thinking
11. Affective computing
12. Privacy and context
13. Belief systems and traditional practices

Reason for the order: topics 1 to 4 feed the person model, memory and relationship graph we already designed (D-038, D-041, D-042, D-043), so their findings can correct that design early. Topics 5 to 7 feed the EQ and feedback loop (D-036, D-039, D-040). Topics 8 to 13 refine it.

---

## 1. Impression formation and updating

Question: How do humans build, revise and sometimes discard their picture of another person, without confusing what they observed, remembered and inferred?

Feeds: identity as a versioned model (D-042), social memory (D-043), evidence labels and strength.

Sources (VERIFIED):
- Social Cognition and Attitudes — Hess & Pickett, NOBA — https://nobaproject.com/modules/social-cognition-and-attitudes — CC BY-NC-SA 4.0 — schemas, heuristics, fast first impressions.
- 12.1 What Is Social Psychology? (Psychology 2e) — Spielman, Jenkins & Lovett, OpenStax — https://openstax.org/books/psychology-2e/pages/12-1-what-is-social-psychology — CC BY-NC-SA 4.0 — attribution and its biases.

Paywalled (read via UB library, not for corpus): A learning and memory account of impression formation and updating — Amodio (2025), Nature Reviews Psychology — https://www.nature.com/articles/s44159-025-00445-x — the key paper for this topic.

Possible data implications: examples where a belief about a person is formed, challenged by new evidence and refined with contexts and exceptions; labels for first impression versus repeated evidence.

## 2. Memory types and memory over time

Question: How do episodic and semantic memory differ, how do memories consolidate, and why do people forget?

Feeds: memory types (D-038, D-041), consolidation and selective forgetting (D-031), memory lifetimes (D-043).

Sources (VERIFIED):
- Psychology 2e, Chapter 8 Memory — OpenStax — https://openstax.org/books/psychology-2e/pages/8-summary — CC BY-NC-SA 4.0 — encoding, storage, retrieval, forgetting.
- Memory (Encoding, Storage, Retrieval) — McDermott & Roediger, NOBA — https://nobaproject.com/modules/memory-encoding-storage-retrieval — CC BY-NC-SA 4.0 — episodic versus semantic memory.
- An historical perspective on Endel Tulving's episodic-semantic distinction — Renoult & Rugg — https://ueaeprints.uea.ac.uk/id/document/56928 — repository manuscript, no license stated — how the two systems relate.
- The Yin and Yang of Memory Consolidation: Hippocampal and Neocortical — Genzel et al. (2017), PLOS Biology — https://journals.plos.org/plosbiology/article?id=10.1371%2Fjournal.pbio.2000531 — CC BY — sleep and novelty in consolidation (a primary study, not a review).

NOT VERIFIED: Squire et al. (2015) "Memory Consolidation", Cold Spring Harbor Perspectives.

Possible data implications: what makes an event worth keeping (importance, repetition, emotion), and how summaries of many events become stable facts.

## 3. Social cognition and theory of mind

Question: How do humans infer other people's beliefs, intentions, feelings and goals, and how reliable is that?

Feeds: temporary inferences about other people (D-043), empathy.

Sources (VERIFIED):
- The social neuroscience of mentalizing: challenges and recommendations — Kliemann & Adolphs (2018), Current Opinion in Psychology — https://authors.library.caltech.edu/records/ezyew-03v17 — free accepted manuscript, no commercial reproduction — where mentalizing research is weak.

NOT VERIFIED: Frith & Frith (2010) "The social brain" (PMC2842701); Frith & Frith (2006) "The Neural Basis of Mentalizing"; Schurz et al. (2014, 2021) theory-of-mind meta-analyses.

Possible data implications: examples of the AI reasoning about another person's state, labelled as inference, then confirmed or corrected.

## 4. Trust and close relationships

Question: How do closeness and trust form and change, and how are relationships layered?

Feeds: relationship graph (D-037, D-041), user-to-person relationship model (D-043).

Sources (VERIFIED):
- Love, Friendship, and Social Support — Brannan & Mohr, NOBA — https://nobaproject.com/modules/love-friendship-and-social-support — CC BY-NC-SA 4.0.
- 7.2 Close Relationships: Liking and Loving over the Long Term — Jhangiani & Tarry, Principles of Social Psychology (BCcampus) — https://opentextbc.ca/socialpsychology/chapter/close-relationships-liking-and-loving-over-the-long-term/ — CC BY-NC-SA 4.0 — intimacy, self-disclosure, communal versus exchange relationships.

NOT VERIFIED: Dunbar's friendship-layer papers ("The Anatomy of Friendship" 2018; Royal Society Open Science papers; PMC8103230).

Possible data implications: relationship fields (closeness, trust, type, history) and events that change them.

## 5. Emotion and decision-making

Question: How do emotions shape judgment and choice, and what evidence supports emotion as a "value signal"?

Feeds: value signal and EQ (D-034, D-039).

Sources (VERIFIED):
- Emotion and Decision Making — Lerner, Li, Valdesolo & Kassam (2015), Annual Review of Psychology — https://jenniferlerner.com/wp-content/uploads/2017/12/emotion-and-decision-making.pdf — author's copy, all rights reserved — the standard review.
- The somatic marker hypothesis: A critical evaluation — Dunn, Dalgleish & Lawrence (2006) — https://www.mrc-cbu.cam.ac.uk/personal/tim.dalgleish/dunnsmhreview.pdf — manuscript, read-only — the main critique of Damasio's theory.
- Functions of Emotions — Hwang & Matsumoto, NOBA — https://nobaproject.com/modules/functions-of-emotions — CC BY-NC-SA 4.0.

Possible data implications: situations where emotional state changed a decision, with the outcome recorded.

## 6. Emotion regulation

Question: How do people manage strong emotions, and which strategies (such as reappraisal) work best?

Feeds: channelling emotions toward good outcomes (D-039), the reframe idea.

Sources (VERIFIED):
- 10.4 Emotion (Psychology 2e) — OpenStax — https://openstax.org/books/psychology-2e/pages/10-4-emotion — CC BY-NC-SA 4.0.
- Emotion Regulation — Zarolia, McRae & Gross (2015), Emerging Trends in the Social and Behavioral Sciences — https://emergingtrends.stanford.edu/files/original/91918bc0b9659cda25dabb59beb8be03d91e2313.pdf — read-only — Gross's process model and reappraisal.

PARTLY VERIFIED: The Future of Emotion Regulation Research — Petrova & Gross (2023), Affective Science (lab copy via https://spl.stanford.edu/papers; PMC10751286).

Possible data implications: examples of a strong emotion, a regulation strategy suggested, and what happened.

## 7. Reward learning and prediction error

Question: How do humans (and RL agents) learn from the gap between expected and actual outcomes?

Feeds: feedback loop and learning signal (D-036, D-041).

Sources (VERIFIED):
- Reward Predictions and Computations — O'Doherty (2011), Neurobiology of Sensation and Reward, NCBI Bookshelf — https://www.ncbi.nlm.nih.gov/books/NBK92783/ — free to read, publisher copyright — dopamine prediction errors and temporal-difference learning.
- Affective Neuroscience — Harmon-Jones & Harmon-Jones, NOBA — https://nobaproject.com/modules/affective-neuroscience — CC BY-NC-SA 4.0.

NOT VERIFIED: Sutton & Barto, Reinforcement Learning: An Introduction, 2nd ed., free official PDF at http://incompleteideas.net/book/the-book-2nd.html (license not confirmed); Glimcher (2011) PNAS (PMC3176615); Schultz (2016).

Possible data implications: expected outcome versus actual outcome fields in the outcome record.

## 8. Personality and its stability

Question: What are personality traits, and how much do they change across life?

Feeds: stable versus evolving identity (D-042).

Sources (VERIFIED):
- Personality Traits — Diener & Lucas, NOBA — https://nobaproject.com/modules/personality-traits — CC BY-NC-SA 4.0 — Big Five overview.
- International Personality Item Pool — https://ipip.ori.org/ — items and scales stated to be in the public domain — the cleanest source for trait questionnaires.

NOT VERIFIED: Roberts, Walton & Viechtbauer (2006); Bleidorn et al. (2022) PsyArXiv preprint; Open Psychometrics raw data terms (https://openpsychometrics.org/_rawdata/) — do not assume a license.

Possible data implications: which traits to represent, and how slowly they may update.

## 9. Metacognition and confidence

Question: How do people know when they might be wrong, and how is confidence measured?

Feeds: self-monitoring, evidence strength labels (D-039, D-043).

Sources (VERIFIED):
- How to measure metacognition — Fleming & Lau (2014), Frontiers in Human Neuroscience — https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2014.00443/full — CC BY — separates confidence bias from whether confidence tracks being right.
- Human metacognition across domains — Rouault, McWilliams, Allen & Fleming (2018), Personality Neuroscience — https://doi.org/10.1017/pen.2018.16 — CC BY-NC-ND.

Possible data implications: whether the AI's stated confidence matches how often it is right (calibration checks).

## 10. Fast and slow thinking

Question: When do people decide by intuition versus deliberation, and how solid is the System 1 / System 2 model?

Feeds: decision process design.

Sources (VERIFIED):
- Maps of Bounded Rationality — Kahneman, Nobel lecture (2002) — https://www.nobelprize.org/prizes/economic-sciences/2002/kahneman/lecture/ — free to read, Nobel Foundation copyright.
- Advancing theorizing about fast-and-slow thinking — De Neys (2023), Behavioral and Brain Sciences — https://www.wdeneys.org/data/Advancing%20fast-and-slow%20BBS%20target.pdf — author copy — a critique and alternative model.

NOT VERIFIED: Evans & Stanovich (2013).

## 11. Affective computing

Question: What can AI reliably infer about emotion, and where does inference fail?

Feeds: affective state as evidence-based inference (D-039).

Sources (VERIFIED):
- Affective Computing — Picard, MIT Media Lab Technical Report 321 — https://hd.media.mit.edu/tech-reports/TR-321.pdf — read-only — the founding paper.
- Emotional Expressions Reconsidered — Barrett, Adolphs, Marsella, Martinez & Pollak (2019), Psychological Science in the Public Interest — https://journals.sagepub.com/doi/full/10.1177/1529100619832930 — free to read — why reading emotion from faces is unreliable.

NOT VERIFIED (license): Text-based emotion detection: Advances, challenges, and opportunities — Acheampong et al. (2020), Engineering Reports, DOI 10.1002/eng2.12189.

## 12. Privacy and context

Question: When is it appropriate to keep and use information about someone?

Feeds: social memory policy and third-person privacy (D-043).

Sources (VERIFIED):
- Privacy as Contextual Integrity — Nissenbaum (2004), Washington Law Review — https://digitalcommons.law.uw.edu/cgi/viewcontent.cgi?article=4450&context=wlr — free to read, no license stated.
- Privacy and Human-AI Relationships — Register, Khan, Giubilini, Earp & Savulescu (2025), Philosophy & Technology — https://link.springer.com/article/10.1007/s13347-025-00978-2 — CC BY 4.0 (check volume/issue via DOI before citing).

## 13. Belief systems and traditional practices

Question: What do people believe and practice, how does it shape their decisions, and what is the evidence for each practice? (D-033)

Sources (VERIFIED):
- Meditation Programs for Psychological Stress and Well-Being — Goyal et al. (2014), AHRQ report — https://www.ncbi.nlm.nih.gov/books/NBK180102/ — US government work.
- Mindfulness-based programmes for mental health promotion in adults in nonclinical settings — Galante et al. (2021), PLOS Medicine — https://journals.plos.org/plosmedicine/article?id=10.1371%2Fjournal.pmed.1003481 — CC BY — small benefits, moderate to very low evidence quality.
- Hatha yoga for acute, chronic and/or treatment-resistant mood and anxiety disorders — Vollbehr et al. (2018), PLOS ONE — https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0204925 — CC BY 4.0.
- Yoga for anxiety: a systematic review and meta-analysis — Cramer et al. (2018), accepted manuscript — https://opus.lib.uts.edu.au/bitstream/10453/123082/1/Cramer%202018%20Yoga%20for%20Anxiety%20SR%20Accepted.pdf — no license stated.
- Zodiac and Personality: An Empirical Study — Gauquelin (1982), Skeptical Inquirer — https://cdn.centerforinquiry.org/wp-content/uploads/sites/29/1982/04/22165422/p59.pdf — no license stated.

Still to do: the include/exclude list of practices (Vedic astrology, numerology and others), and sources on why people believe in them (belief as behavior, not as evidence).

---

## 14. The math of learning, forgetting and consolidation

Question: Which known models of learning and forgetting should the memory system use, and how do the fast and slow learning systems hand knowledge to each other?

Feeds: D-047 (and D-031, D-036, D-042, D-044).

Models to study (well-known; sources to be verified during the deep dive):
- Forgetting curve and savings (Ebbinghaus): memory fades over time; relearning is faster than first learning.
- ACT-R base-level activation: each use refreshes a memory; strength depends on how often and how recently it was used.
- Rescorla–Wagner learning and reward prediction error: values change in proportion to surprise.
- Extinction, renewal and spontaneous recovery: unlearning adds new learning on top of old learning; old responses can return, especially in a different context or under stress.
- Learning-rate adaptation under change (for example volatility-based learning rates): learn faster when the environment changes.
- Memory retrieval by recency, importance and relevance (Park et al., 2023, "Generative Agents").
- Complementary learning systems (McClelland, McNaughton & O'Reilly, 1995): fast hippocampal learning, slow neocortical learning, replay during sleep.
- Continual learning in neural networks: elastic weight consolidation (Kirkpatrick et al., 2017), replay, and parameter-efficient adapters such as LoRA.

Possible data implications: every memory item needs a creation time, last-used time, use count, importance, context and links to its evidence; every outcome needs the expected result and the actual result.

## Staged build plan for learning and memory (D-047)

Each stage is built and tested on its own before the next one starts. Stages 1 to 3 need no model training and no GPU.

Stage 1 — Evidence-linked memory store. Memory items for the eight memory types, each with time stamps, use count, importance, context and links to supporting evidence (D-038, D-044). Beliefs weaken or are flagged when their evidence goes. Test: deleting an episode weakens every belief that depended only on it.

Memory rules that apply to stages 1, 2 and 4 (D-048): recall never raises a belief's confidence, only new evidence does; important identity details, goals and key relationships have a minimum strength; the AI never stores its own suggestions as the user's memories; a "don't bring this up" flag keeps a memory but stops the AI raising it; contradicted memories are updated with the previous version and evidence kept in history. Internal psychological assessment follows D-045a and D-045b. Emotional labels (D-049), archived moved-past memories (D-050) and reappraisal before suppression (D-051) also apply.

Stage 2 — Strength, fading and retrieval. Each memory has a strength that grows with use and fades with time; retrieval ranks by recency, importance and relevance; weak memories become cleanup candidates, never silently deleted (D-031). Test: with fixed time stamps, ranking and fading follow the chosen formulas exactly.

Stage 3 — Outcome learning. Outcome records (D-036, D-041) update the value of advice and strategies in proportion to the gap between expected and actual outcome, kept per context; unlearning lowers values without erasing history, so old patterns can return. Test: repeated failures in one context lower that strategy's value there but not in another context.

Stage 4 — Scheduled "sleep" consolidation. A periodic job merges duplicates, turns repeated episodes into semantic or behavioral memories with links back to the episodes, fades and cleans up, and prepares candidates for slow learning. Test: running it twice on the same input gives the same result, and every new consolidated memory points to its source episodes.

Stage 5 — Slow learning. Occasional training of an adapter on approved, consolidated data, with replay of older examples and EWC evaluated against simpler options to protect existing skills; every trained model is evaluated and approved by a person before use (D-031, model release rules). Test: skills measured before training do not drop after training beyond an agreed limit.

Stage 6 — Weak-evidence check (D-046) and psychologically informed guidance (D-045) built on top of stages 1 to 3, including the safety boundary for serious distress.

---

## Not covered yet

Biology and physiology (Brain Facts, sleep and stress), development across life, culture and religion, and behavioral economics are in the knowledge areas (D-025) but have no topic here yet. They will be added after the first four deep dives, once we see what the person model needs most.
