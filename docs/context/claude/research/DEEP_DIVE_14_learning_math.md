# Deep Dive 14: The math of learning, forgetting and consolidation

Date: 2026-10-11. Status: Claude's summary and proposed formulas done; five design decisions and Shashi's notes pending.

Question: Which known models should the memory system use to strengthen, fade, unlearn, relearn and consolidate memories, and how do they fit our rules?

Feeds: build stages 2 (strength, fading and retrieval), 3 (outcome learning) and 4 (sleep consolidation), and later stage 5 (slow learning); decisions D-031, D-036, D-044, D-047, D-048 to D-051.

## How sure I am

Every formula below that is credited to a paper was checked against the source on 2026-10-11, except where marked. The way the formulas are combined for our AI is my proposal, not a research finding, and nothing here is final until tested in code (stage 2 onward). Tags: [Certain] established; [Likely] supported with open questions; [Proposal] my design.

## The key idea: two separate numbers per memory

The most important design point from our rules (D-048) is that every memory or belief needs two different numbers that must never be mixed up.

Accessibility: how easily the memory comes to mind. It rises with use and recency and fades with time. Recalling a memory raises it.

Confidence: how well the belief is supported by evidence. Only new evidence changes it. Recalling it never does.

A human mixes these up (a thought that comes to mind easily feels true). Our AI keeps them apart. [Proposal, directly implementing D-048 rule 1]

## The models, in plain English

**1. Accessibility from use and recency (ACT-R base-level learning).** [Certain] Each time a memory is used it adds a bit of strength that then fades. Total strength is

    B = ln( sum over past uses j of (time since use j) ^ (-d) )

with the decay d fixed at 0.5 in ACT-R work (Anderson, Budiu and Reder, 2001). Many uses and recent uses give high strength. Old uses still count a little, which is why a faded memory comes back quickly when used again (Ebbinghaus's "savings", Murre and Dros 2015). This one formula covers learning, forgetting and relearning.

**2. Retrieval by recency, importance and relevance (Generative Agents).** [Certain for that system] Park and colleagues (2023) score each memory as recency + importance + relevance, each scaled to 0 to 1 and weighted equally; recency decays by a factor of 0.995 per hour, importance is rated 1 to 10 by the model, relevance is similarity to the current situation.

**3. Learning from surprise (Rescorla–Wagner).** [Certain] The change in a learned value equals a learning rate times the gap between what happened and what was expected: ΔV = αβ(λ − V) (Rescorla, Scholarpedia 2008). Large surprises cause large updates; when the outcome matches the expectation, nothing changes. This is the same idea as the dopamine prediction-error finding.

**4. Unlearning is new learning, not erasing (Bouton).** [Certain] In extinction research, the old learning is not destroyed; new, context-specific learning is added on top. That is why old responses return when the context changes (renewal) or after time passes (spontaneous recovery) (Bouton 2004).

**5. Learning faster when things change.** [Likely] Models in the Pearce–Hall tradition raise the learning rate after large recent surprises and lower it when things are stable. I could not open an official free copy of Pearce and Hall (1980) or Behrens and colleagues (2007), so the exact form below is my proposal in that spirit, not a quoted formula.

**6. Protecting old skills while learning new ones (EWC).** [Certain for the method] Elastic weight consolidation adds a penalty for changing weights that were important for earlier tasks: L(θ) = L_new(θ) + Σ_i (λ/2) F_i (θ_i − θ*_old,i)², where F measures how important each weight was (Kirkpatrick and colleagues, arXiv 1612.00796; formula read through a text extraction, to be re-checked against the published PDF). This only applies to stage 5.

## Proposed formulas for our AI [Proposal]

**Accessibility (stages 2 and 4).** Use the ACT-R formula above, with d = 0.5 as the starting value. A "use" is any time the memory is retrieved into a conversation or confirmed by new evidence. For protected memories (identity, goals, key relationships, D-048 rule 2), accessibility is never allowed below a floor value.

**Retrieval score (stage 2).** score = w1 × accessibility + w2 × importance + w3 × relevance, each scaled 0 to 1, starting with equal weights as in Generative Agents. Memories flagged "don't bring this up" (D-048, D-050) or labelled painful (D-049) are excluded from anything the AI raises on its own, and only used when the user raises the topic.

**Confidence (stages 1 and 3).** For each belief, keep a count of supporting evidence and a count of contradicting evidence, each piece weighted by how strong it is (observed more than reported, reported more than inferred, D-043) and how believable its source is (deep dive 1). Confidence is the share of support, and it is reported only in the plain bands we agreed (strongly supported, possible, uncertain, unknown, D-043). If evidence is deleted or expires, it is removed from the counts (D-044). Recall never touches these counts (D-048).

**Outcome values (stage 3).** For each strategy or kind of advice, keep a value per context and update it with the Rescorla–Wagner rule after each outcome. Unlearning in one context adds a context-specific value instead of overwriting the general one, so old patterns can return in other contexts or under stress (Bouton; D-047). Silence ("no feedback") does not update anything (D-041).

**Adaptive learning rate (stage 3).** After each outcome, nudge the learning rate toward the size of the latest surprise: α_new = (1 − η) α_old + η × |surprise|, with a small η. Big repeated surprises (for example after a move or a job change) make the AI adapt faster; stable periods make it steadier.

**Sleep consolidation (stage 4).** A scheduled job replays recent episodes in order of importance and relevance to current goals (Kumaran and colleagues 2016), creates or updates semantic and behavioral memories with links to their episodes, lets details of old episodes fade while keeping the gist, recomputes accessibility, and lists cleanup candidates for the user (never deleting on its own, D-031).

**Slow learning (stage 5).** Adapter training on approved, consolidated data, replaying older examples, with EWC tested against replay alone.

## Decisions for Shashi's approval

1. **Two numbers per memory.** Accessibility (changes with use and time) and confidence (changes only with evidence) are stored and treated separately. Recommended: yes. It is how D-048 rule 1 actually gets enforced.

2. **Time unit for fading.** Real elapsed hours, so memories fade even while you are away, with the floor protecting important ones (D-048 rule 2). Alternative: count only active days. Recommended: real hours, because it matches the research and the floor already protects what matters.

3. **Sleep schedule.** Once a day when the system is idle (for example overnight), plus a manual "run now". Recommended: yes; the forgetting curve's one-day jump (Murre and Dros) supports a daily rhythm.

4. **Who rates importance.** The AI suggests a rating (as in Generative Agents), fixed rules mark protected categories (identity, goals, key relationships) as important, and you can always override. Recommended: yes.

5. **Starting values, to be tuned by testing.** d = 0.5, equal retrieval weights, a small η, and a floor set so protected memories always stay retrievable. These are starting points only; stage 2 tests will show whether they behave sensibly on realistic examples, and any change is recorded. Recommended: yes, as starting values only.

## What this means for the data

Every memory needs a list of its use times (not just a count), importance, the user's emotional label, flags, and links to evidence; every belief needs its weighted supporting and contradicting evidence; every outcome needs the expected value, actual value, context and learning rate at the time. Dataset 1 should include sequences over weeks that show fading, savings on relearning, context changes and the return of old patterns.

## Reading list (in this order)

1. Rescorla–Wagner model — Rescorla (2008), Scholarpedia — http://www.scholarpedia.org/article/Rescorla-Wagner_model — free to read, no license stated.
2. Context and Behavioral Processes in Extinction — Bouton (2004), Learning & Memory — https://learnmem.cshlp.org/content/11/5/485.full — free full text, no license stated.
3. Replication and Analysis of Ebbinghaus' Forgetting Curve — Murre and Dros (2015), PLOS ONE — https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0120644 — CC BY (already in deep dive 2).
4. Base-level learning equation with decay 0.5 — Anderson, Budiu and Reder (2001) — https://www.cmu.edu/dietrich/psychology/memorylab/publications/01_jra_rb_lmr.pdf — free to read.
5. Generative Agents — Park and colleagues (2023) — https://arxiv.org/abs/2304.03442 — section on the memory stream and retrieval (already in deep dive 2).
6. Overcoming catastrophic forgetting in neural networks — Kirkpatrick and colleagues (2017) — https://arxiv.org/abs/1612.00796 — free to read.

Supporting: Evidence for a fading affect bias — Hoehne and Zimprich (2025), Frontiers in Psychology — https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2025.1608751/pdf — CC BY. Cognitive reappraisal and expressive suppression — Cutuli (2014), Frontiers in Systems Neuroscience — https://www.frontiersin.org/journals/systems-neuroscience/articles/10.3389/fnsys.2014.00175/full.

Not verified: Pearce and Hall (1980) and Behrens and colleagues (2007) have no free official copy found; Sutton and Barto's book is free at http://incompleteideas.net/book/the-book-2nd.html but its chapter 14 could not be checked; Wegner (1994) is author-hosted as a scan at https://dtg.sites.fas.harvard.edu/DANWEGNER/pub/Wegner%20Ironic%20Processes%201994.pdf but its text could not be read.

None of these sources may go into a training corpus.

## Questions for your notes

Can you explain in your own words why accessibility and confidence must be separate numbers? Think of one belief of yours that came back after you thought you had moved past it: what changed in the situation (context) when it came back? Would you want the AI to adapt faster or slower than you do after a big life change, and why?
