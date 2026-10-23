# Inbox intake log

Shashi is sending new plans and content in four parts. Each part is saved word for word in this folder and never edited. After part 4 I sort everything into one report and ask before changing any plan document. Nothing here has been merged into the decision log, backlog or roadmap yet.

| Part | File | Received | Status |
|---|---|---|---|
| 1 | `2026-10-23_part1.md` | 2026-10-23 | Read and noted |
| 2 | `2026-10-23_part2.md` | 2026-10-23 | Read and noted |
| 3 | `2026-10-23_part3.md` | 2026-10-23 | Read and noted |
| 4 | `2026-10-23_part4.md` | 2026-10-23 | Read and noted; consolidated report written |

## Part 1: notes

**Overlap check (run, not assumed).** All 211 content lines of part 1 are already in `claude/research/SHASHI_RAW_NOTES_2026-10-03.md` (its lines 107 to 448, after ignoring link formatting). Part 1 adds no new text on its own.

**What part 1 contains, and where each item stands today**

| Topic in part 1 | Already covered by | Status |
|---|---|---|
| Five EQ parts (self-awareness, self-regulation, motivation, empathy, social skills), social-emotional learning | D-034; research spec section 5 | Direction decided |
| Transformers copying emotional intelligence, predicting behavior from experience | D-025 | Decided |
| Basic user details (age, place, gender, income, status, family) | Spec sections 7 and 22 (dynamic user representation) | Direction only; schema comes after research (D-026) |
| Connected apps (Gmail, calendar, delivery), reacting to events (share price falls, appointment cancelled, interview rejected) | Spec sections 10 and 11 | No decision |
| Access to files and the computer, with per-action permission set by the user | Spec section 10 | No decision |
| Small default model for ordinary chat, charge only for tasks | Spec section 11 | No decision |
| Reframe button; clone-like AI | Spec section 11 | No decision |
| Useful for older people | Spec section 2 | Use case only |
| Self-supervised, continuous training from text, voice and images, with a dynamic schema | Spec sections 12 to 14, 22; D-028, D-030 | Direction; nothing built |
| ANI versus AGI | Background | No action |
| How an LLM works (stateless, context window, tool loop, introspection illusion, sycophancy), token counting, streaming, log probabilities | Background | One open item: how log probabilities and confidence work in the Anthropic API ("need to look further") |
| Four-level psychology study plan and free reading list | `RESEARCH_ROADMAP.md` covers topics 1 to 14 with verified sources | Items not yet in the roadmap: Freud (Gutenberg 660), Le Bon (Gutenberg 445), Brain Facts (Society for Neuroscience), Wikibooks cognitive psychology, WSU personality modules, Sapolsky lectures. Licences unchecked. |
| Datasets: Open Psychometrics, Open Psychology Data | Spec section 26; roadmap topic 8 | Licence terms unverified; not to be assumed |
| Problems list: hallucination, statelessness, wasted tokens | Background | No action |
| Sleep and resume, and a memory for the model | D-031, D-047, MVP-5 | Planned |
| Turn books, blogs and web pages into a set of rules | Not in any document | Idea, no decision |
| Edit and annotate a reference PDF inside the chat, then send the notes back | Not in any document | Idea, no decision |
| What a model can learn; continued pretraining versus fine-tuning; RAG versus periodic training; LoRA, QLoRA, PEFT; Hugging Face tools | Spec section 12; roadmap build stage 5 | Background and direction |

**Unclear lines to ask about after all four parts** (I will not guess):
1. "Time is currency": what it should mean for the design.
2. "Use models similar to zero short learning": which part of the system this is about.
3. "Why user being changed for who chat history and normal convention...": I read it as a billing idea (pay for tasks, not for empathetic chat). Please confirm.
4. "Clone AI, knows everything about u and dan": who is "dan"?

## Part 2: notes

**Overlap check (run, not assumed).** All 402 content lines of part 2 are already in `claude/research/SHASHI_RAW_NOTES_2026-10-03.md` (its lines 451 to 971). Parts 1 and 2 together are the first 971 of its 1,775 lines; lines 972 to 1775 are still to come, so I expect parts 3 and 4 to hold the rest and possibly new material.

**What part 2 contains, and where each item stands today**

| Topic in part 2 | Already covered by | Status |
|---|---|---|
| Hugging Face Transformers, PEFT and TRL roles (TRL: SFT, DPO, GRPO, reward modeling) | Spec section 12; roadmap build stage 5 | Background. DPO and GRPO are not mentioned in any plan document. |
| "What exactly should the model learn from my corpus?"; changing information needs RAG plus periodic training | Spec sections 12 and 34 (open question) | Direction; the question itself is still open |
| Learning is not the same as memorising; RAG alongside training | Spec section 12; D-031 | Background |
| Preserve documents, logs, transcripts, code; convert and tokenize later; conversational and agent format | 02 phases 17 to 21; 06 section 23 | Matches the existing plan |
| Autonomous self-learning agent and self-improving AI (research direction, not established) | Not covered. Related rules: no automatic retraining, no automatic release (D-031, 06 section 37) | No decision |
| Multimodal AI and computer-use AI | Spec sections 9 and 10 | No decision |
| Health assistant | Not covered | New use case. Needs the safety boundary in D-045. |
| Capability list: attention, learning, reasoning, decision-making, emotion, personality, social psychology, consciousness, language, creativity, psychological disorders, behavioral psychology, with Shashi's own remarks on each | Spec section 6; D-034, D-040 | Direction |
| "It should know how old he is, what he knows and does not know" | D-034 (awareness of its own state) | Direction |
| Multi-agent team structure (client, product, architect, engineers, QA, DevOps, SRE, support), ownership table, and the lifecycle chain from client to maintenance | D-013 mentions multi-agent as a long-term goal; spec section 11 | No decision. Open: is this the structure of agents inside the product, or the way we run the project? |
| 17-step corpus pipeline and its 11 explanations (FineWeb as reference, Trafilatura for web pages, MinHash, 90/5/5 split, Common Crawl licence warning, clean text stays canonical, RAG versus continued pretraining versus fine-tuning) | `02_MASTER_ROADMAP.md`, `06_PIPELINE_WORKFLOW.md`, D-010, D-011, D-030 | Mostly matches. New to our documents: Trafilatura as an HTML extraction candidate, FineWeb as a reference, the 90/5/5 example. |

**Possible conflicts found (not resolved; for the final report)**
1. **Consciousness as a fixed prompt.** Part 2 says "consciousness for an agent ... fixed prompt/fixed memory that it cannot deny". D-034 (2026-10-03) says Shashi does not mean a fixed system prompt but EQ-style awareness of its own state and of other people. The note appears to be older than D-034. To confirm that D-034 stands.
2. **Remedies, medication and cure for psychological disorders.** Part 2 says the AI should have knowledge of "remedies and medication and cure". D-045 and D-045a say it is not a therapist, does not prescribe treatment, does not show diagnoses, and points to human help in serious distress. Knowledge and prescribing are different; to confirm that knowledge is wanted but advice stays inside D-045.
3. **Order of pipeline stages.** The 17-step list puts the licence check before downloading, quality filter before PII, duplicates after PII, and topic filtering after quality scoring. D-011 (MVP order) and open items A3 and A4 order relevance, quality, PII, duplicates differently. This is the known A3 order question, not new, and does not block the memory MVPs.

**More unclear lines to ask about after all four parts**
5. "Goal C" appears without Goals A and B. I take it as the third of three goals in an earlier chat. Please confirm nothing is missing.
6. "Health assistant" and "Computer-use AI" are single lines. What should each become: a feature, a later product, or a research topic?

## Part 3: notes

**Overlap check (run, not assumed).** All 425 content lines of part 3 are already in `claude/research/SHASHI_RAW_NOTES_2026-10-03.md` (its lines 973 to 1567). Parts 1 to 3 now cover lines 107 to 1567 of that file. What is left in it is lines 1568 to 1775 (the memory consolidation and deletion text), which is also saved separately as `MEMORY_CONSOLIDATION_note.md`, plus the opening lines 1 to 106 (your answers to my questions of 2026-10-03). I expect part 4 to be this remainder or genuinely new material.

**What part 3 contains, and where each item stands today**

| Topic in part 3 | Already covered by | Status |
|---|---|---|
| Corpus folder layout A: `00_sources` (sources.csv, licenses.csv), `01_raw`, `02_extracted`, `03_filtered` (accepted and rejected), `04_deduplicated`, `05_quality`, `06_splits`, `07_tokenized`, `08_metadata` (statistics.json, dataset_card.md) | D-016, D-017, D-021, D-024 (our layout: `data/raw` named by content hash, `data/extracted/<id>/<method>`, `data/registry/*.jsonl`); open item A11 (data folder layout) | Input for A11. New ideas: a dataset card, a statistics file, separate sources and licences tables, accepted and rejected files. |
| Corpus folder layout B: `incoming`, `raw/pdf,docx,web`, `extracted`, `candidates`, `rejected`, `approved`, `corpus/v1.0...`, `metadata`, `evaluation`, `training`, `logs` | `04_ENVIRONMENT_SETUP.md` section 7; `06_PIPELINE_WORKFLOW.md` sections 6 and 21 | Matches the original plan. Not decided (A11). |
| Agent decomposition: orchestrator with Ingestion, Extraction, Relevance, Quality, Metadata/Provenance, PII, Deduplication workers, Corpus Manager, Training Preparation, Evaluation | `06` section 27 (what AI does and what code does); nothing decides that stages become agents | Open: today every built stage is plain code, not an agent. |
| Worked example of one PDF; relevance result as JSON; quality flow ending in ACCEPT, REJECT or REVIEW | D-011; `01` section 4 (eight document states) | Matches |
| Provenance record example with `doc_001928`, status, corpus version | D-021 (document ID is the content hash, not a counter); `05` section 13 | Known difference (open item B20) |
| Candidate corpus, validation, approved, then immutable version | `05` sections 14 and 15; `06` section 21 | Matches |
| New information is used at once through RAG; periodic training later | Spec section 12; D-031 | Matches |
| Lists: what AI does, what code does, what needs human approval | `06` section 27; CLAUDE.md | Matches |
| The "interesting version" dialogue, including "training threshold reached, prepared training candidate" | `06` sections 25 and 32 | New: a threshold that triggers a training candidate. No decision on what the threshold is. |
| Hugging Face Datasets as the dataset layer (loading, splitting, sharding, streaming, JSONL, Parquet) | `05` section 26 (storage formats open) | New technology candidate; decide only when a dataset stage is built |
| Chat lines of 2026-09-24: use for ADHD, anxiety, depression, overthinking; clear junk but keep what matters ("memory pound"); smallest MVP with a person in the loop | D-025, D-031, D-011 | Matches |
| Two different LLMs monitoring each other (ChatGPT instructs Claude) | Spec section 21 ("proposed, not finalized") | No decision |
| The overall research question: can an AI build and keep a structured understanding of a person and use it on a new situation | D-025, D-026 | Matches |
| Diagram: foundation model plus world knowledge, user memory and current context, then behavioral reasoning, decision, personalized response | D-040; MVP plan | Matches |
| Orchestrator with Research, Memory, Behavior agents, Psychology, User Model, Context, Reasoning/Decision agent, Evaluator, Safety, Critic, Human approval | Spec section 11; D-056 (agent memory); nothing decides the agent set | No decision |
| Project tree A to I: A system goal, B human model, C human science, D knowledge pipeline, E behavior dataset, F memory system, G mathematical model, H model training, I agent system | See the mapping below | Useful as the master map |
| Second research question: combine computational models of behavior with language models so advice is conditioned on a structured model of the person | D-025, D-040 | Matches |
| Bulk-input RAG: when a user sends a lot of text, pull out only the relevant parts to save tokens (bulk text only) | Not in any document | New idea, no decision. Related to MVP-2 retrieval, but for text the user supplies, not stored memory. |
| Learn Indian astrology, yoga, mindfulness | D-033 (include as knowledge with evidence labels; list not made) | Decided; list pending |

**Mapping of your A to I project tree to our work (draft, for the final plan)**

| Part | Where it stands |
|---|---|
| A. System goal (what it should do, who it helps, what decisions it makes, **what it must not do**) | Goal: D-025, D-027. **No single "must not do" list exists**; the limits are spread across D-045, D-048, D-031 and others. Gap. |
| B. Human model | Decided as direction in D-036 to D-043; stored by MVP-1; no schema for physiology or environment yet |
| C. Human science | Research roadmap, deep dives 1, 2, 14 done; topics 3 to 13 pending |
| D. Knowledge pipeline | MVP-0 done; the rest is MVP-7 |
| E. Behavior dataset | Not started; follows the research (D-026) |
| F. Memory system | MVP-1, 2, 3 done; MVP-4, 5 pending |
| G. Mathematical model | Deep dive 14 done; used in MVP-3; MVP-4 and 5 next |
| H. Model training | Later (research stage 5, needs a GPU) |
| I. Agent system | MVP-6 (project and agent memory) and "Later"; the agent set is undecided |

**More unclear lines to ask about after all four parts**
7. "Memory pound": I read it as a typo for "memory pool" or "memory bank". Please confirm.
8. "ChatGPT monitors and instructs Claude": is cross-model checking meant as a product feature, or as a way we work while building?
9. Bulk-input RAG: should it apply to files the user uploads, to pasted text, or both?

## Part 4: notes

**Overlap check (run against every existing document, not only the raw notes).** Part 4 has 504 content lines. 360 appear word for word in documents we already have: `OBSERVATIONS_2026-10-04.md` (112), `MEMORY_CONSOLIDATION_note.md` (80), `SHASHI_NOTES_DEEP_DIVE_01.md` (76), the research spec draft (38), the raw notes (22), the decision log (12), and a few others. The other 129 lines I read by hand: most are the same ideas in a different layout (tables and diagrams broken across lines), already recorded in D-036 to D-043. The genuinely new items are listed in `INTAKE_REPORT.md`, section 2.

The full cross-part sorting, the idea register, conflicts, questions and the proposed order of work are in `INTAKE_REPORT.md`.
