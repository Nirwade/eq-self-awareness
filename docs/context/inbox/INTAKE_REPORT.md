# Intake report: Shashi's four parts of 2026-10-23

Status: PARTLY WITHDRAWN (2026-10-23). Section 5 (proposed order of work) is withdrawn: Shashi set a rule that no roadmap or implementation order is proposed until discovery is complete and the requirements are confirmed. Sections 1 to 4 (what was received, idea register, flags, questions) stay as working notes for discovery. No plan document has been changed.

## 1. What was received

Four parts, saved word for word as `2026-10-23_part1.md` to `part4.md`. Line-by-line checks (run, not assumed):

| Part | Content lines | Already in our documents |
|---|---|---|
| 1 | 211 | All 211, in `SHASHI_RAW_NOTES_2026-10-03.md` |
| 2 | 402 | All 402, in the same file |
| 3 | 425 | All 425, in the same file |
| 4 | 504 | 360 word for word (mostly `OBSERVATIONS_2026-10-04.md`, `MEMORY_CONSOLIDATION_note.md`, `SHASHI_NOTES_DEEP_DIVE_01.md`); the rest read by hand |

**Plain answer to "are details missing from the plan?":** almost everything you sent was already in your notes, and the big decisions from it are already in the decision log (D-025 to D-062). What is missing from the plan documents is a short list of ideas that were never turned into a decision or a task. Section 2 lists them, with a home for each.

## 2. Idea register: ideas with no decision or task yet

| ID | Idea | Part | Proposed home |
|---|---|---|---|
| I-01 | Personal graph: people, goals, emotions, behaviours, events, outcomes, time as a temporal, heterogeneous, uncertainty-aware graph; use a graph neural network (GNN) to find patterns; LLM only for language and reasoning | 4 | D-041 already decides a relationship graph, but no MVP builds it. Add an MVP "personal graph" after sleep consolidation. Add a research topic: graph memory, heterogeneous and temporal GNNs, GNN with reinforcement learning (as you wrote, "study later"). |
| I-02 | Spreading activation (a thought lights up related memories) and Dunbar's circles as the way to pick the relevant subgraph | 4 | Research topic with I-01; feeds retrieval beyond MVP-2/3. Dunbar papers are in the roadmap as NOT VERIFIED. |
| I-03 | Bulk-input RAG: when a user sends a lot of text, pull out only the relevant parts to save tokens | 3 | New task near MVP-2 follow-ups; needs your answer to question 9 |
| I-04 | Algorithm for agent memory and for multitasking (several tasks or contexts at once) | 4 | Agent memory is MVP-6 (D-056). Multitasking is not in any document: add to MVP-6 as an open design question. |
| I-05 | Sentence- or paragraph-level transformer instead of word by word ("change the transformer architecture so it understands humans better") | 4 | Long-term research parking lot. Not part of the build plan. |
| I-06 | Human versus animal decision-making: prefrontal cortex, amygdala, dopamine; claims such as 29% versus 17% prefrontal share for humans versus chimpanzees; dolphin and chimpanzee metacognition | 4 | Feeds research topics 5 and 9 and the uncovered "biology and physiology" area. **Facts are unverified** (see section 3). |
| I-07 | Learn to channel emotion toward strategic outcomes (your Money Heist example); reframe button | 1, 4 | Research topic 6 (emotion regulation) already covers it; add the reframe button as a product idea, no decision |
| I-08 | Connected apps (Gmail, calendar, delivery, banking), reacting to events (share price falls, appointment cancelled, interview rejected) | 1 | Product idea. Needs a permissions design before any build. |
| I-09 | Access to files and the computer with per-action permission set by the user | 1 | Same permissions design as I-08 |
| I-10 | Small default model for ordinary chat; pay only for task work | 1 | Product and cost design; needs your answer to question 3 |
| I-11 | Clone-like AI that knows you ("you and dan") and suggests what you would do | 1 | Product idea; needs your answer to question 4 |
| I-12 | Turn books, blogs and web pages into a set of rules | 1 | Idea; relates to the document pipeline and to your own-notes rule (D-032). No decision. |
| I-13 | Annotate a reference PDF inside the chat, then send the notes back | 1 | Product idea, no decision |
| I-14 | Self-improving AI, autonomous self-learning agent | 2 | Research parking lot; conflicts with the rules in D-031 if it meant automatic retraining |
| I-15 | Multi-agent company structure (client, product, architect, engineers, QA, DevOps, SRE, support) and the orchestrator agent tree (Research, Memory, Behavior, Psychology, User Model, Context, Reasoning, Evaluator, Safety, Critic, Human approval) | 2, 3 | Later. Needs your answer to question 5. |
| I-16 | Two LLMs monitoring each other (one instructs the other) | 3 | Spec section 21 says "proposed, not finalized"; needs your answer to question 8 |
| I-17 | A threshold that triggers preparing a training candidate | 3 | Later (training stages) |
| I-18 | Hugging Face Datasets, Trafilatura, FineWeb as references; 90/5/5 split; corpus folder layouts and a dataset card | 2, 3 | Inputs to open items A11 (data layout) and the web-extraction step of MVP-7; decide when built |
| I-19 | Health assistant; computer-use AI | 2 | Product ideas; needs your answer to question 6. Health needs the D-045 safety boundary. |
| I-20 | Free reading list items not yet in the roadmap (Freud, Le Bon, Brain Facts, Wikibooks, WSU personality, Sapolsky lectures); datasets (Open Psychometrics, Open Psychology Data) | 1 | Research roadmap additions after licence checks (licences are unverified) |
| I-21 | How log probabilities and confidence work in the API | 1 | Research topic 9 (metacognition and confidence) |
| I-22 | **A single list of what the system must not do** (your project tree, part A) | 3 | Does not exist; the limits are spread over D-031, D-045, D-048 and others. Write it once. This is a gate before other users. |

## 3. Conflicts and flags (none resolved)

1. **Fixed identity.** Part 4's "Points" says a person's name, nature and personality "stay forever through the life". D-042 changed this: identity is a versioned model that can change, and part 4 itself (the observations section) says so. D-042 stands; the older line is superseded.
2. **Consciousness as a fixed prompt** (part 2) against D-034, which says you do not mean a fixed prompt. To confirm D-034 stands.
3. **Remedies, medication and cure** (part 2) against D-045 (not a therapist, no prescribing). To confirm: knowledge yes, advice inside D-045.
4. **Pipeline stage order** (17-step list) against D-011 and open items A3 and A4. Known, not blocking.
5. **Folder layout**: three proposals (the `my_corpus` list, the `my-ai-worker` list, and `04` section 7) against the layout we built (D-021, D-024). Open item A11.
6. **Unverified facts in part 4** (percentages, animal studies). Pasted text from an AI answer; no source given. Not to be used until verified. One sentence in part 4 is garbled ("...uncertain choices, 17% in chimpanzees), enabling...") and looks like a pasting error.
7. **Numbers in the examples** (frustration 0.72, confidence 0.82 and so on) are illustrative; D-043 says to use bands, not decimals. Already decided.

## 4. Questions for Shashi (nothing guessed)

1. "Time is currency": what should it mean for the design?
2. "Models similar to zero short learning": which part of the system?
3. The line about charging users only for tasks: is it a billing idea?
4. Who is "dan" in "knows everything about u and dan"?
5. Is the multi-agent structure for agents inside the product, or for how we run the project?
6. "Health assistant" and "Computer-use AI": feature, later product, or research topic?
7. "Memory pound": memory pool, or memory bank?
8. Two-LLM checking: a product feature, or a way we work while building?
9. Bulk-input RAG: for uploaded files, pasted text, or both?
10. "Goal C" appeared without Goals A and B. Is anything missing?
11. Does D-034 stand, and is knowledge-without-advice right for D-045 (items 2 and 3 of section 3)?

## 5. Proposed order of work (WITHDRAWN, do not use)

**Principle:** the four parts do not change the finished work (MVP-0 to MVP-3). They add research and later MVPs. Order below is by dependency and risk.

| Step | What | Why this order |
|---|---|---|
| 1 | Answer the 11 questions; confirm the flags in section 3 | Small, and several later items depend on the answers |
| 2 | Record the idea register: add an "ideas" section to `MVP_BACKLOG.md` (I-01 to I-22) with the proposed homes; add the new research topics to `RESEARCH_ROADMAP.md`; add the new MVP entry for the personal graph; log one decision "intake of 2026-10-23" in the decision log; redraw the roadmap picture | Nothing is lost; the plan shows everything in one place. Documents only, no code. |
| 3 | Write the "must not do" list (I-22) | Cheap, and every later feature must respect it |
| 4 | **MVP-4 outcome learning** (as planned) | Next in the dependency chain; uses MVP-3 |
| 5 | **MVP-5 sleep consolidation** | Needs MVP-3 and 4; turns episodes into patterns, the first layer of your "observations to patterns" idea |
| 6 | Research: graph memory and spreading activation (I-01, I-02), then the **personal graph MVP** | Builds the relationship graph that D-041 already decided; needs the research first |
| 7 | **MVP-6 project and agent memory**, including the multitasking question (I-04) | Needs MVPs 4 and 5 for agent lessons |
| 8 | **MVP-7 document pipeline** (normalize, quality, PII, duplicates, review); bulk-input RAG (I-03) | Larger and independent; the memory work does not wait on it, but it feeds memory with documents |
| 9 | Before any other person's data: encryption at rest, crisis handling, belief-practices list, the "must not do" list reviewed | Gates already recorded (D-058, D-045) |
| Parallel | Research topics 3 to 13, one at a time, plus topics I-06, I-20, I-21 | Does not block the build |
| Later | Dataset 1 design, slow learning with a GPU, product ideas (I-08 to I-11, I-13, I-15 to I-19), long-term research (I-05, I-14) | Follow the memory and research work |

## 6. What I will change after approval

`MVP_BACKLOG.md` (ideas section, new MVP entry, revised order), `RESEARCH_ROADMAP.md` (new topics), `DECISION_LOG.md` (one intake decision; answers to the questions), `PROJECT_STATE.md`, and the roadmap picture. Nothing under `docs/context/claude/research/` or the numbered documents 01 to 08 is edited. One commit, only when Shashi says so.
