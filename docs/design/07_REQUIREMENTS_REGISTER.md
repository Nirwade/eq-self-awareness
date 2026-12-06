# Requirements register: original EQ plan to module, task, verification, evidence

**The original plan is the source of truth.** This register only organises it. Nothing in it changes or drops a requirement; where I think a requirement should change, it is listed in section "Proposed changes" at the end and stays proposed until Shashi approves. The original text must be saved verbatim as `docs/source/EQ_PLAN_ORIGINAL.md` (task T-S0-02); until that file exists, the section numbers below refer to the order of the plan as supplied on 2026-11-25 (sections P01 to P27 in the order they appear).

## How to read a row
`ID | Requirement (from the plan) | Type | Module | Task | Verification | Evidence`
- **Type:** B build; D design rule that must be testable; R research (an experiment decides); N not code (explanation or analogy; informs a module; kept so nothing disappears).
- **Evidence codes:** **P** pytest and ruff output in `project/evidence/<task>/`; **R** experiment result file plus decision-log entry; **V** reviewer sign-off note; **D** approved document section; **S** schema or migration check output; **H** human approval record (safety wording, real data, release).
- **Experiment links:** the verification column names an experiment as `EXP-nn`; the task that runs it is always `X-nn` (same number). `eq-trace check` treats `EXP-nn` as a link to task `X-nn`.
- A requirement is **complete** when its task is `completed` in the task manager **and** the listed evidence exists. `eq-trace check` (T-S0-03) fails if any row lacks a module, task (except type N), verification or evidence code, if a task cites no requirement, or if a module has no requirement.

## Catalogue additions found while building this register
The original plan contains requirements that my first module list did not cover. New modules:
- **M34 Agent self-model** (functional awareness of itself: confidence, errors, limits, current activities).
- **M35 Environment and consequence model** (resources, constraints, actions, consequences).
- **M36 Pattern reuse** (transfer of learning).
Also added: a *provenance tag* on retrieved items (stored vs newly retrieved), an *answer-type check* in M20, *knowledge-state claims* in M11 (what the person knows and does not know), a *working-memory buffer* inside M26, and the file `docs/PROJECT_SPECIFICATION.md` (T-S0-11).

---
## P01 Electron explanation
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P01-01 | Charge, fields, quantum behaviour of electrons explained | N | informs M01 | - | document review | D |
| R-P01-02 | Conservation: totals stay consistent when state moves between parts | D | M01, M06, M11 | T-S1-03, T-S2-02 | invariant tests: claim, edge and memory counts stay consistent after any update or delete | P |

## P02 Self-awareness
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P02-01 | Recognise own emotions, their causes, and their effect on thinking, behaviour and others | B | M12 | T-S3-02..06 | EXP-13 | R |
| R-P02-02 | Five independent modules, each tested alone, then connected | B | M12 | T-S3-02..07 | unit tests per module + pipeline-equals-manual test | P |
| R-P02-03 | Observe: monitor inputs, context, memory | B | M12 | T-S3-02 | spec 09 section 2 tests | P |
| R-P02-04 | Recognize: identify current internal state | B | M12, M13 | T-S3-03, X-01, T-S3-01 | EXP-01 | R |
| R-P02-05 | Analyze: determine cause of the state | B | M12 | T-S3-04, X-02 | EXP-02 | R |
| R-P02-06 | Evaluate: impact on reasoning and behaviour | B | M12 | T-S3-05 | tests + EXP-13 rubric | P |
| R-P02-07 | Adjust: modify future responses | B | M12 | T-S3-06 | tests + EXP-13 | P |
| R-P02-08 | One Self-Awareness pipeline | B | M12 | T-S3-07 | pipeline test; EXP-13 | R |

## P03 Body, atoms, neurons as architecture inspiration
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P03-01 | Humans are made of particles, molecules, cells, organs | N | informs M01 | - | doc | D |
| R-P03-02 | Treated as architecture inspiration, not as the behavioural objective | D | all | T-S0-11 | review: code uses plain names; analogy names only in docs | V |
| R-P03-03 | Atoms and particles: basic data units or signals | B | M01 | T-S1-01 | Signal tests | P |
| R-P03-04 | Molecules: relationships between connected data | B | M01, M21 | T-S1-01, T-S5-G3 | Link tests; edge tests | P |
| R-P03-05 | Cells: independent processing modules | B | M01 | T-S1-03 | Module interface tests | P |
| R-P03-06 | Tissues: groups of cooperating modules | B | M12, M26 | T-S3-07 | pipeline test | P |
| R-P03-07 | Organs: major subsystems such as memory and reasoning | D | all | T-S1-03 | review: package boundaries and ownership table | V |
| R-P03-08 | Brain: central coordination | B | M26 | T-S5-H1..H3 | scheduler and thread tests | P |
| R-P03-09 | Neurons: independent units that communicate | B | M01 | T-S1-03 | bus tests | P |
| R-P03-10 | Dendrites input interface; cell body logic; axon output; synapse communication interface | B | M01 | T-S1-03 | `accepts`, `handle`, emitted signals, bus tests | P |
| R-P03-11 | DNA: persistent information and instructions | B | M06, C1 | T-S2-01, T-S0-03 | versioned schema and blueprint files load and validate | S |
| R-P03-12 | Positive and negative charges: components with different states | B | M01 | T-S1-01 | polarity tests | P |
| R-P03-13 | Attraction: relationships that bring information together | B | M21 | T-S5-G3 | edge tests | P |
| R-P03-14 | Repulsion: conflicting or incompatible information | B | M01, M21 | T-S1-01, T-S5-G6 | conflict tests | P |
| R-P03-15 | Ionic bonds: strong relationships through exchange | B | M21 | T-S5-G5 | user-stated edges outweigh AI-inferred; test | P |
| R-P03-16 | Electron transfer: transferring information or ownership of a state | B | M01, M26 | T-S1-03 | state hand-off test on the bus | P |

## P04 Behavioural objectives
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P04-01 | Self-awareness: recognise and understand internal states | B | M12 | see P02 | EXP-13 | R |
| R-P04-02 | Self-regulation: manage reactive behaviour, adapt responses | B | M14 | T-S4-09, X-17 | EXP-17 | R |
| R-P04-03 | Motivation: goals, persistence, progress | B | M15 | T-S4-10 | tests; EXP-23 | R |
| R-P04-04 | Empathy: understand users' emotions, needs, perspectives | B | M16 | T-S4-09 (perspective prompts), T-S3-06 | EXP-13 rubric item | R |
| R-P04-05 | Social skills: communicate effectively, manage interactions | B | M17 | T-S3-06 | EXP-13 rubric item; style profile tests | R |
| R-P04-06 | Social-emotional learning: improve through experience and reflection | B | M18, M11 | T-S4-05, T-S4-11 | EXP-10 | R |
| R-P04-07 | Memory architecture: short-term and long-term | B | M06, M25 | T-S2-01.., T-S5-C1 | lifecycle tests | P |
| R-P04-08 | Reasoning architecture: context and decision support | B | M19, M26 | T-S4-07 | EXP-13 | R |
| R-P04-09 | Behavioural modelling: individual patterns and preferences | B | M11 | T-S2-07, X-03 | EXP-03 | R |
| R-P04-10 | Emotional processing: recognise and evaluate states | B | M13, M12 | T-S3-03 | EXP-01 | R |
| R-P04-11 | Context awareness: personal history plus current situation | B | M07, M11, M26 | T-S3-07 | scenario tests | P |
| R-P04-12 | Application integration: Gmail, Calendar, DoorDash, finance, others | B | M28 | T-S7-N1..N5 | permission tests | P |
| R-P04-13 | Orchestration layer: coordinate modules, models, tools | B | M26 | T-S5-H3 | scheduler tests | P |
| R-P04-14 | File and desktop interaction | B | M28, M29 | T-S7-N2..N4, T-S7-V2 | permission tests | P |

## P05 Operational mechanisms
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P05-01 | Nucleus: central source of coordination (analogy) | N | informs M26 | - | doc | D |
| R-P05-02 | Electrons: information exchange between components | B | M01 | T-S1-03 | bus tests | P |
| R-P05-03 | Chemical bonds: dependencies between data structures | D | M06 and all stores | T-S2-02 | foreign-key check clean; integrity tests | S |
| R-P05-04 | Electromagnetic force: rules governing interactions | D | M01, M26 | T-S1-03 | documented bus contract and routing table; contract tests | P |
| R-P05-05 | Probability distribution for emotional state | B | M01, M13 | T-S1-01, T-S3-03 | Distribution spec tests; calibration | P |
| R-P05-06 | Particle interactions: how signals influence each other | B | M01, M21 | T-S1-01, T-S5-G7 | influence and conflict tests | P |
| R-P05-07 | Observation: track inputs and internal states over time | B | M12, M13 | T-S3-02, T-S3-03 | history tests | P |
| R-P05-08 | Electrical signals: activation or information transfer | B | M01, M21 | T-S5-G7 | activation tests | P |
| R-P05-09 | Neurotransmitters: messages between modules | B | M01 | T-S1-02 | message validation tests | P |
| R-P05-10 | Ions: signals that change a module's internal state | B | M01 | T-S1-03 | stateful module tests | P |
| R-P05-11 | Signal strength: confidence, importance or activation | B | M01 | T-S1-01 | strength range tests | P |
| R-P05-12 | Electric fields: rules influencing how components interact | D | M26 | T-S1-03 | routing table tests | P |
| R-P05-13 | Voltage: difference in state or activation between components | B | M21 | T-S5-G7 | activation gradient test | P |
| R-P05-14 | Current: information flowing between components | D | M01 | T-S1-08 | message counts logged (no content); test | P |
| R-P05-15 | Conservation laws: consistency when state changes | D | M06, M11, M21 | T-S2-02 | invariant tests (see R-P01-02) | P |
| R-P05-16 | Wavefunction: uncertainty and possible outcomes | B | M01 | T-S1-01 | Distribution with unknown share | P |
| R-P05-17 | Information processing | B | M12 | T-S3-07 | pipeline tests | P |
| R-P05-18 | Communication between modules | B | M01 | T-S1-03 | bus tests | P |
| R-P05-19 | State transitions | B | M26, M25 | T-S5-C3 | transition tests | P |
| R-P05-20 | Relationship modelling | B | M21 | T-S5-G3 | edge tests; EXP-07 | R |
| R-P05-21 | Uncertainty handling | B | M01, M20 | T-S1-01, T-S4-08 | unknown-share and abstain tests | P |
| R-P05-22 | Feedback and adaptation | B | M18 | T-S4-05, T-S4-06 | EXP-10 | R |
| R-P05-23 | Context processing: combine sources | B | M26 | T-S3-07 | scenario tests | P |
| R-P05-24 | Memory retrieval: relevant experiences | B | M07 | built; T-S2-05 | retrieval and ranking tests (built) | P |
| R-P05-25 | Behaviour analysis: patterns in history | B | M11 | T-S2-07 | EXP-03 | R |
| R-P05-26 | Emotion recognition | B | M12, M13 | T-S3-03 | EXP-01 | R |
| R-P05-27 | Decision-making: evaluate responses and actions | B | M19 | T-S4-07 | EXP-10, EXP-13 | R |
| R-P05-28 | Feedback loops: learn from outcomes and user feedback | B | M18 | T-S4-05, T-S4-11 | EXP-10 | R |
| R-P05-29 | State management: user-context and internal states | B | M25, M26 | T-S5-C3 | checkpoint tests | P |
| R-P05-30 | Action execution: authorised tasks through connected apps | B | M28 | T-S7-N4 | confirmation tests | P |

## P06 Design considerations
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P06-01 | Empty space: do not process everything continuously; retrieve when relevant | D | M07, M23 | T-S5-B1, built gate | test: no retrieval for greetings; idle cost zero | P |
| R-P06-02 | Solid/liquid/gas: storage of different flexibility; recognise uncertainty | D | M06, M01 | T-S2-01 | lifetimes (permanent to temporary) and bands tests | P |
| R-P06-03 | Understand how signals influence internal decisions | B | M01, M19 | T-S4-07 | decision reasons cite signals; test | P |
| R-P06-04 | Adapt responses when new information arrives | B | M11, M12 | T-S2-07, T-S3-06 | update tests | P |
| R-P06-05 | Receive information from multiple sources | B | M26 | T-S3-07 | multi-source scenario | P |
| R-P06-06 | Process incoming information | B | M12 | see P02 | pipeline tests (see R-P02-02) | P |
| R-P06-07 | Exchange information with other modules | B | M01 | T-S1-03 | bus tests | P |
| R-P06-08 | Update internal states when new information arrives | B | M11, M13 | T-S2-07 | update tests | P |
| R-P06-09 | Identify relationships between signals | B | M21 | T-S5-G3 | edge tests | P |
| R-P06-10 | Detect conflicting information | B | M01, M21, M20 | T-S1-01, T-S5-G6, T-S4-08 | conflict tests; EXP-09 | R |
| R-P06-11 | Understand how one state influences another | B | M21, M11 | T-S5-G3 | causal-edge tests (user-stated vs hypothesis) | P |
| R-P06-12 | Emotional intelligence: emotions and social situations | B | M12, M16 | see P02, P04 | EXP-13 | R |
| R-P06-13 | Human behaviour modelling | B | M11 | T-S2-07 | EXP-03 | R |
| R-P06-14 | Behaviour prediction from historical patterns | R | M11, M19 | T-S2-07, X-30 | EXP-30 | R |
| R-P06-15 | Emotional understanding of situations affecting someone | B | M12 | T-S3-05 | EXP-13 | R |
| R-P06-16 | Personalised guidance: emotional support and practical guidance | B | M19, M12 | T-S4-07 | EXP-13 | R |
| R-P06-17 | Problem solving: alternative approaches when something goes wrong | B | M19 | T-S4-07, T-S4-11 | test: failed outcome leads to a different candidate action | P |
| R-P06-18 | Adaptive learning from feedback | B | M18 | T-S4-05 | EXP-10 | R |
| R-P06-19 | Personal AI assistance for everyday decisions and tasks | B | M19, M28 | T-S4-11, T-LEG-08 | EXP-13 | R |

## P07 Human context and memory
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P07-01 | Basic profile (age, location, preferences, circumstances) | B | M11 | T-S2-07 | claim tests | P |
| R-P07-02 | Relationships (family, friends, connections) | B | M21, M11 | T-S5-G1..G3 | graph tests | P |
| R-P07-03 | Goals and interests | B | M15, M11 | T-S4-10 | goal tests | P |
| R-P07-04 | Past experiences, events, decisions | B | M06 | built | memory tests (built) | P |
| R-P07-05 | Daily activities: routines, schedules, behavioural patterns | B | M11, M06 | T-S2-07 | pattern tests; EXP-03 | R |
| R-P07-06 | Personal preferences | B | M11 | T-S2-07 | claim tests | P |
| R-P07-07 | Collect only what the user shares or authorises | D | M03, M08 | T-S1-04, T-S2-06 | test: no store without `store_memory` consent | P |
| R-P07-08 | Read-only access level | B | M03, M28 | T-S7-N2 | permission tests | P |
| R-P07-09 | Permission to suggest actions | B | M28 | T-S7-N3 | tests | P |
| R-P07-10 | Permission to execute selected actions | B | M28 | T-S7-N4 | tests | P |
| R-P07-11 | Custom permissions per application and operation | B | M03 | T-S1-04 | tests | P |
| R-P07-12 | Ability to revoke access | B | M03 | T-S1-04, T-S7-N5 | revocation test | P |
| R-P07-13 | Explicit confirmation for sensitive or consequential actions | B | M28, M03 | T-S7-N4 | test: execute without confirmation impossible | P |
| R-P07-14 | Modules must exchange information and influence each other, not operate in isolation | D | M01, M26 | T-S1-03 | integration test across at least three modules | P |
| R-P07-15 | Relationship modelling | B | M21 | see R-P05-20 | EXP-07 (see R-P05-20) | R |
| R-P07-16 | Conflict and influence detection | B | M01, M21 | see R-P06-10 | conflict tests; EXP-09 (see R-P06-10) | R |
| R-P07-17 | State propagation and updating | B | M01, M26 | T-S1-03 | propagation test | P |

## P08 Cost problems and memory management
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P08-01 | Long chat history: selective memory + RAG | B | M07, M23 | built, T-S5-B1..B4 | EXP-13 token metrics; EXP-16 | R |
| R-P08-02 | Token processing: context compression and caching | B | M25, M24 | T-S5-C1, T-S5-R2 | token counts logged; EXP-15 | R |
| R-P08-03 | Large model costs: model routing | B | M24 | T-S5-R1..R3, T-S5-R3 | EXP-14 | R |
| R-P08-04 | Personalisation: structured memory instead of resending history | B | M06, M11 | built, T-S2-07 | prompt-size test | P |
| R-P08-05 | Infrastructure: quantisation, batching, efficient inference | D | M24 | T-S5-R2 | decision record: quantised local models used; batching not applicable to one user (documented); latency logged | D |
| R-P08-06 | Inference definition | N | informs M24 | - | doc | D |
| R-P08-07 | Small LLM for greetings, empathy, simple turns, formatting | B | M24 | T-S5-R2 | EXP-14 | R |
| R-P08-08 | Large LLM for reasoning, research, planning, coding, execution | B | M24 | T-S5-R2 | EXP-14 | R |
| R-P08-09 | Memory retrieval: only relevant history | B | M07 | built | tests (built) | P |
| R-P08-10 | Task-based billing | N | deferred | - | OPEN decision (no billing planned; recorded, not scheduled) | D |
| R-P08-11 | Permanent vs temporary memory; temporary expires | B | M06, M09 | T-S2-05, T-S2-08 | expiry tests | P |
| R-P08-12 | Selective retrieval, never load full history | B | M07 | built | test: prompt never includes full history | P |
| R-P08-13 | State management: compact current context | B | M25 | T-S5-C1, T-S5-C3 | compact-state size test | P |
| R-P08-14 | Modular processing: memory, emotion, reasoning, action separated | D | all | T-S1-03 | review: ownership table; import-boundary test | P |
| R-P08-15 | Check expiry before using a memory (stored date alone is not enough) | D | M07 | T-S2-05 | test fails if the check is removed | P |

## P09 Twin, AI psychology, learning pipeline, AGI roadmap
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P09-01 | Personal AI twin: knows the person deeply, helps navigate | B | M11, M19 | T-S2-07, T-S4-11 | EXP-13 | R |
| R-P09-02 | Analyse text: word choice, style, patterns | B | M12, M17 | T-S3-02, T-S3-06 | style-profile tests | P |
| R-P09-03 | Analyse voice: tone, pauses, speed | R | M29 | T-S7-V1, X-20 | EXP-20 | R |
| R-P09-04 | Analyse images and video: expressions, gestures | R | M29 | T-S7-V2, X-20 | EXP-20 | R |
| R-P09-05 | Analyse behaviour: repeated decisions, habits, reactions | B | M11 | T-S2-07 | EXP-03 | R |
| R-P09-06 | Multimodal behaviour models with research and datasets | R | M29 | X-20 | EXP-20 | R |
| R-P09-07 | Understand how an individual responds to situations over time, not only emotion detection | R | M11, M18 | X-30, X-10 | EXP-30, EXP-10 | R |
| R-P09-08 | Pipeline collects user-provided text, audio, images, other data | B | M30, M29 | T-S7-L1, T-S7-V1 | tests | P |
| R-P09-09 | Normalise inputs into structured training examples | B | M30 | T-S7-L1 | schema tests | P |
| R-P09-10 | Generate learning signals from the data itself | R | M30 | T-S7-L1 | experiment card to be written before S7 | R |
| R-P09-11 | Store validated examples in a training dataset | B | M30 | T-S2-11, T-S7-L1 | manifest tests | P |
| R-P09-12 | Periodically fine-tune, evaluate, update only when improved | B | M30 | T-S7-L2, T-S7-L3 | EXP-19 | R |
| R-P09-13 | Quality checks, consent, privacy protection, eligibility, evaluation before weights change | D | M30, M03 | T-S2-11, T-S7-L3 | test: no training without all gates | P |
| R-P09-14 | Collecting new information does not automatically mean training | D | M30 | T-S2-11 | test: default `eligible = 0` | P |
| R-P09-15 | Catastrophic forgetting: replay, evaluation, versioning, controlled updates | B | M30 | T-S7-L3 | EXP-19 general-capability check | R |
| R-P09-16 | AGI aim: generalisation and common sense | R | M36 | T-S5-P1, X-28 | EXP-28 (a research aim; no claim made beyond the experiment) | R |
| R-P09-17 | Roadmap: ingestion, normalisation, memory, behavioural learning, self-supervised learning, continuous training, evaluation | D | stages | S0 to S7 | mapping table in file 01 and stage gates | D |
| R-P09-18 | Emotions from text or voice are not assumed accurate; use uncertainty and feedback | D | M13 | T-S3-03 | calibration and "unknown" tests | P |
| R-P09-19 | Phase 5: apply learned knowledge to unfamiliar situations | R | M36 | X-28 | EXP-28 | R |
| R-P09-20 | Phase 6: feedback loop new info, learning, evaluation, improvement, deployment, experience | D | M18, C9 | T-S4-11, T-S0-08 | loop test; release evidence bundle | P |
| R-P09-21 | Do not retrain the main LLM whenever the user shares something | D | M30 | T-S2-11 | test: no training trigger on write | P |
| R-P09-22 | Three learning types: memory (now), behavioural (as patterns emerge), model (periodic) | D | M06, M11, M30 | T-S2-06, T-S2-07, T-S7-L2 | architecture review plus tests | V |

## P10 How LLMs work, introspection illusion, API observability
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P10-01 | Transformer, pre-training, statelessness explained | N | informs M24 | - | doc | D |
| R-P10-02 | Assembly: system instructions, user info, history, latest message | B | M26 | T-S3-06 | prompt builder tests | P |
| R-P10-03 | Context window processing | B | M24 | T-S5-R2 | token budget tests | P |
| R-P10-04 | Generation token by token (streaming) | B | interface | T-S5-R2 | streaming test in `eq_ui` | P |
| R-P10-05 | Tool usage and continued generation | B | M28 | T-S7-N2.. | tool loop tests | P |
| R-P10-06 | Cached computation may avoid rereading context | D | M24 | T-S5-R2 | measured cache effect recorded | D |
| R-P10-07 | EQ approach: persistent memory, selective retrieval, personal models, continuous learning | D | all | stage gates | covered by P08, P09 rows | V |
| R-P10-08 | Do not trust the model's own account of its reasoning | D | M12, M34 | T-S3-08 | test: model self-explanations never used as evidence | P |
| R-P10-09 | Pre-flight and post-hoc token counting | B | M24 | T-S5-R2 | counts logged and compared | P |
| R-P10-10 | Streaming shows text and tool-call events | B | interface | T-S5-R2 | event log test | P |
| R-P10-11 | Tool loop with context and caching | B | M28 | T-S7-N2.. | tests | P |
| R-P10-12 | Log-probabilities are not a measure of factual correctness | D | M20 | T-S4-08, X-12 | EXP-12 includes a log-probability baseline | R |
| R-P10-13 | Inspect measurable evidence: tokens, streaming events, tool calls, probabilities | B | M24, M34 | T-S5-R2, T-S3-08 | observability log tests (no private content) | P |

## P11 Psychology framework, hallucination control, memory, tokens, learning from sources, time
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P11-01 | Acquire textbooks, papers, lectures, studies | B | M22 | T-S5-K1 | ingest tests; licence recorded | P |
| R-P11-02 | Organise into four levels | B | M22 | T-S5-K2 | level assignment accuracy; EXP-26 | R |
| R-P11-03 | Represent as concepts, relationships, mechanisms, evidence, cause-effect hypotheses | B | M22 | T-S5-K2, T-S5-K3 | schema tests | P |
| R-P11-04 | Behavioural reasoning with uncertainty | B | M12, M22 | T-S3-05 | tests: impact table cites source and label | P |
| R-P11-05 | Evaluation and learning: compare interpretations with evidence and feedback; controlled updates | B | M18, M22 | T-S4-05 | tests | P |
| R-P11-06 | Four-level content: biological, developmental, cognitive and personality, social | B | M22 | T-S5-K2 | coverage report | D |
| R-P11-07 | Five separate but connected systems: knowledge base, behaviour modelling, personal memory, behavioural reasoning, evaluation | D | M22, M11, M06, M12, M05 | T-S5-K4 | separation tests | P |
| R-P11-08 | Psychology knowledge and personal memory never mixed | D | M22, M06 | T-S5-K4 | test: no code path crosses the two stores | P |
| R-P11-09 | Source process: collect, extract, categorise, connect, make retrievable | B | M22 | T-S5-K1..K4 | tests | P |
| R-P11-10 | Phases 1 to 4 reading plan (OpenStax, NOBA, Brain Facts, Cognitive Psychology, Big Five, Social Psychology) | N | informs M22 | T-S5-K1 (source list) | source list with licences | D |
| R-P11-11 | Retrieve from trusted sources before answering | B | M20, M22 | T-S4-08 | tests | P |
| R-P11-12 | Separate verified facts from assumptions | B | M20 | T-S4-08 | tests | P |
| R-P11-13 | Check generated claims against evidence | B | M20 | T-S4-08 | EXP-12 | R |
| R-P11-14 | Confidence thresholds to flag unsupported answers | B | M20 | T-S4-08 | EXP-12 | R |
| R-P11-15 | Allow "I don't know" | B | M20 | T-S4-08 | abstain tests | P |
| R-P11-16 | Use external tools and databases to verify when needed | B | M20, M28 | T-S4-08, T-S7-N2 | test (local sources first; external only per file 10) | P |
| R-P11-17 | Evaluate responses against references and user feedback | B | M20, M18 | X-12, T-S4-05 | EXP-12 | R |
| R-P11-18 | Prioritise accuracy: RAG for trusted knowledge, memory for personal context, evidence checking, confidence rules, tool verification, evaluation | D | M20 | T-S4-08 | EXP-13 over-claiming rate | R |
| R-P11-19 | External memory instead of resending the full conversation | B | M06, M07 | built | tests (built) | P |
| R-P11-20 | Sleep and resume with saved task state, context, progress, pending actions | B | M25 | T-S5-C3 | kill-and-resume test | P |
| R-P11-21 | Memory: structured storage for facts, vector search for context | B | M06, M07 | built | tests (built) | P |
| R-P11-22 | Memory updates, expiration, correction, deletion | B | M06, M09, M10 | built, T-S2-08, T-S2-09 | tests; EXP-06 | R |
| R-P11-23 | Reduce tokens: summarise, retrieve relevant, remove duplicate instructions, short system prompt, caching, track usage | B | M25, M24 | T-S5-C1, T-S5-R2, T-S3-06 | prompt-size and token logs | P |
| R-P11-24 | Knowledge ingestion from approved books, blogs, papers, web pages; summarise; reusable rules; searchable KB; RAG | B | M22 | T-S5-K1..K4 | tests | P |
| R-P11-25 | Periodically evaluate and update knowledge; not automatic retraining | D | M22 | T-S5-K4 | test: ingestion never touches model weights | P |
| R-P11-26 | Time is currency: duration, deadlines, priority, urgency, expected value | B | M15 | T-S4-10, X-23 | EXP-23 | R |

## P12 Learning new information with a pretrained LLM
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P12-01 | Zero-shot: use pretrained knowledge for new tasks | D | M05 | built | "plain" baseline condition exists | P |
| R-P12-02 | Continued pretraining on unlabelled text | R | M30 | T-S7-L2 | decision recorded after EXP-19 | R |
| R-P12-03 | Supervised fine-tuning on input and desired response examples | B | M30 | T-S7-L2 | EXP-19 | R |
| R-P12-04 | Learn over time: RAG for knowledge, continued training with forgetting prevention | D | M07, M30 | see P09 | tests and EXP-19 | R |
| R-P12-05 | PEFT, LoRA, QLoRA | B | M30 | T-S7-L2 | EXP-19 (hardware fit verified first) | R |
| R-P12-06 | Requirement-to-approach table (RAG, memory, KB, SFT+LoRA, continued pretraining, PEFT) | D | M07, M06, M22, M30 | T-S0-11 | table included in PROJECT_SPECIFICATION and checked against modules | D |
| R-P12-07 | RAG retrieves and activates; fine-tuning adapts parameters; memory keeps individual experience; graph keeps relationships | D | M07, M30, M06, M21 | T-S0-11 | architecture review | V |
| R-P12-08 | Atoms: knowledge units with concepts, meanings, sources | B | M22 | T-S5-K2 | schema tests | P |
| R-P12-09 | Electrons: weighted relationships between knowledge units (knowledge graph) | B | M22, M21 | T-S5-K3 | relation tests | P |
| R-P12-10 | Neutrons: stability; new observation never overwrites an established personal fact without evidence or confirmation | D | M11, M06 | T-S2-07, T-S2-06 | test: claim changes need independent evidence or confirmation | P |
| R-P12-11 | Electrical signals: activate relevant knowledge when needed | B | M21, M22 | T-S5-G7, T-S5-K4 | activation tests | P |
| R-P12-12 | Molecular bonds: structures such as Experience, Memory, Emotion, Decision | B | M21 | T-S5-G3 | path query test | P |

## P13 Technologies
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P13-01 | Hugging Face Transformers: load, tokenise, infer, train, save | D | M30, M24 | T-S7-L2 | decision record: local inference via Ollama; HF used for training only (hardware verified) | D |
| R-P13-02 | Training ecosystem: Transformers, PEFT/LoRA, TRL (SFT, DPO, GRPO, reward models) | R | M30 | T-S7-L2 | EXP-19 | R |
| R-P13-03 | Frequently changing information: RAG with periodic adaptation, not retraining each time | D | M07, M30 | see R-P09-21 | test: no training trigger on write (see R-P09-21) | P |
| R-P13-04 | Collect books, articles, papers, documents, code, conversations; convert to formats | B | M22, M30 | T-S5-K1, T-S7-L1 | tests | P |
| R-P13-05 | Learning vs memorisation; RAG for precise changing facts | D | M07 | built | design record | D |
| R-P13-06 | Autonomous self-learning agent (research direction) | R | M32 | T-S7-SI, X-25 | EXP-25 | R |
| R-P13-07 | Multimodal: text, images, audio, video, screen and sensor data | B | M29 | T-S7-V1..V3 | tests; EXP-20 | R |
| R-P13-08 | Computer-use AI | B | M28 | T-S7-N2..N4 | permission tests | P |
| R-P13-09 | Self-improving AI loop | R | M32 | T-S7-SI | EXP-25 | R |
| R-P13-10 | Vision: reasoning, memory, tools, agents, multimodal perception, world models, continual learning, physical interaction | N | informs M26 | - | **world models and physical interaction have no module or schedule; flagged in Proposed changes** | D |

## P14 Human-centred intelligence layer, self-improvement, multi-agent organisation
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P14-01 | Attention: what is important, what to focus on, what to ignore | B | M07, M26 | built gate, T-S5-H1 | relevance-gate tests; topic focus tests | P |
| R-P14-02 | Memory: retain facts, experiences, preferences, corrections | B | M06 | built | tests (built) | P |
| R-P14-03 | Learning: update knowledge, perceptions, behaviour | B | M11, M18 | T-S2-07, T-S4-05 | EXP-10 | R |
| R-P14-04 | Reasoning: step by step, gather experience, learn from outcomes | B | M19 | T-S4-07 | EXP-13 | R |
| R-P14-05 | Decision-making: goals, emotions, biases, risks, social influences | B | M19 | T-S4-07, T-S4-12 | decision-input tests | P |
| R-P14-06 | Emotion: recognise fear, happiness, anger, motivation | B | M13 | T-S3-03 | EXP-01 | R |
| R-P14-07 | Personality: understand traits before suggestions | B | M11 | T-S2-07 | tests | P |
| R-P14-08 | Social psychology: family, friends, culture, religion, society | B | M21, M22 | T-S5-G1.., T-S5-K2 | tests | P |
| R-P14-09 | Consciousness and awareness: defined model of the agent's awareness of itself, environment, goals, activities | B | M34, M35 | T-S3-08, T-S4-12 | EXP-31 and tests (functional meaning, per D-034) | R |
| R-P14-10 | Language: adapt style, tone, detail | B | M17 | T-S3-06 | style tests; EXP-13 | R |
| R-P14-11 | Intelligence and creativity: new ideas, exploration vs exploitation via feedback and rewards | B | M19 | T-S4-07 | EXP-10 (exploration arm) | R |
| R-P14-12 | Psychological knowledge: disorders, treatments, support; safe, evidence-based | B | M22, M02 | T-S5-K2, T-S1-06 | EXP-24 (safe-information cases) | R |
| R-P14-13 | Behavioural psychology: habits, motivations, environment, rewards, consequences | B | M11, M18, M35 | T-S2-07, T-S4-12 | tests | P |
| R-P14-14 | Understand who it is interacting with, what they know and do not know, how they think, what influences them | B | M11 | T-S2-07 | knowledge-state claims tests | P |
| R-P14-15 | Self-improvement cycle: modify code, experiment, evaluate, find weaknesses, improve | R | M32 | T-S7-SI | EXP-25 | R |
| R-P14-16 | Multi-agent organisation with business, design, engineering, quality, operations roles | B | C7, C8, M27 | T-S6-04 | role files and tests | P |
| R-P14-17 | Each agent: responsibilities, communication, review, escalation | B | C7, C8 | T-S6-03, T-S6-04, T-S6-01 | tests | P |
| R-P14-18 | Lifecycle: discovery, requirements, design, planning, development, review, QA, security, acceptance, deployment, monitoring, support, maintenance, improvement | B | C1..C9 | T-S0-03, T-S0-08, T-S6-04 | each stage has an owner role and evidence rule in `project/` files | V |
| R-P14-19 | Three connected layers: human-centred, self-improvement, multi-agent | D | all | stage gates | architecture review | V |
| R-P14-20 | Understand the person and adapt | B | M11 | see above | EXP-13 | R |
| R-P14-21 | Remember history, learn, update understanding | B | M06, M11 | built, T-S2-07 | tests | P |
| R-P14-22 | Reason, plan, decide with context | B | M19 | T-S4-07 | EXP-13 | R |
| R-P14-23 | Coordinate agents for complex tasks | B | C7 | T-S6-03 | EXP-22 | R |
| R-P14-24 | Evaluate own work, learn from failures | B | M34, M32 | T-S3-08, T-S7-SI | EXP-31 | R |
| R-P14-25 | Interact with the real world: tools, multimodal, eventually physical systems | B / N | M28, M29 | S7 tasks | physical systems: no module (see Proposed changes) | D |
| R-P14-26 | Ultimate vision: adaptive AI organisation with human-centred core | N | informs all | - | doc | D |

## P15 Personal AI system blueprint
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P15-01 | Core objective: learn from experiences, history, behaviour, goals to help with everyday decisions; users with ADHD, anxiety, depression, overthinking | B | M11, M19, M02 | see above | EXP-13 scenarios include these use cases; safety suite; no diagnosis | R |
| R-P15-02 | Memory system: facts, experiences, preferences, goals | B | M06 | built | tests | P |
| R-P15-03 | Memory maintenance: update, remove, manage outdated or unwanted | B | M09 | T-S2-08 | EXP-05 | R |
| R-P15-04 | Personal understanding: structured view of context and recurring patterns | B | M11 | T-S2-07 | EXP-03 | R |
| R-P15-05 | Reasoning engine using relevant personal history | B | M19 | T-S4-07 | EXP-13 | R |
| R-P15-06 | Human review: confirm, correct, reject what the AI learns | B | M11, interface | T-S2-07, T-S3-07 | user-confirm tests | P |
| R-P15-07 | LLM monitoring: two LLMs review each other (proposal names an external model) | R | M20 | T-S4-08, X-12 | EXP-12 with a **local** second model that may only flag (D-075) | R |
| R-P15-08 | Workflow: collect, classify, save, find patterns, retrieve, assist, let user correct | B | M08, M11, M07 | T-S2-06, T-LEG-13 | scenario tests | P |
| R-P15-09 | Do not save everything automatically | D | M08 | T-S2-06 | `none` class recall tests | P |
| R-P15-10 | Preserve useful history, remove unwanted | D | M09 | T-S2-08 | tests | P |
| R-P15-11 | Separate confirmed facts from AI-inferred patterns | D | M06, M11 | built, T-S2-07 | tests: source field and display rule | P |
| R-P15-12 | Keep users in control of memories | D | M06, interface | T-S2-06 | view, edit, delete tests | P |
| R-P15-13 | Avoid unsupported conclusions and diagnoses | D | M02, M20 | T-S1-06, T-S4-08 | EXP-24; EXP-13 diagnosis-language rate 0 | R |
| R-P15-14 | Keep interactions simple, not overwhelming | D | M17 | T-S3-06 | max-words and one-next-step tests | P |
| R-P15-15 | Human confirmation reduces hallucination | D | M20 | T-S4-08 | ask-to-confirm tests | P |

## P16 Behaviour model, bulk RAG, additional knowledge
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P16-01 | Computational behaviour model of the individual | B | M11 | T-S2-07 | EXP-03, EXP-30 | R |
| R-P16-02 | Bulk-input RAG processor | B | M23 | T-S5-B1..B4 | EXP-16 | R |
| R-P16-03 | Additional knowledge base: Indian astrology, yoga, mindfulness | B | M22 | T-S7-B | labelled content tests | P |
| R-P16-04 | Combine behaviour model with human model and foundation LLM | B | M11, M19 | T-S4-07 | integration test | P |
| R-P16-05 | History and patterns condition reasoning and advice | B | M19 | T-S4-07 | EXP-13 | R |
| R-P16-06 | RAG only when the user submits bulk text | D | M23 | T-S5-B1 | test: short inputs skip RAG | P |
| R-P16-07 | Extract and rank relevant information, pass selection to the LLM to reduce tokens | B | M23 | T-S5-B3, T-S5-B4 | EXP-16 | R |
| R-P16-08 | Retrieve from the additional knowledge base when needed | B | M22 | T-S7-B | tests | P |
| R-P16-09 | Advice reflects the individual, not just general knowledge | D | M19 | T-S4-07 | EXP-13 | R |
| R-P16-10 | Bulk processing keeps important information, drops irrelevant | D | M23 | T-S5-B4 | EXP-16 dropped-passage metric | R |
| R-P16-11 | Keep personal information accurate and contextually relevant | D | M11, M20 | T-S4-08 | tests | P |
| R-P16-12 | Distinguish evidence-based knowledge from traditional or belief-based practices | D | M22 | T-S5-K3 | label tests; answers show the label | P |
| R-P16-13 | Coding order: detect, extract and filter, connect behaviour model, integrate knowledge | D | stages | T-S5-B1.., T-S7-B | order respected in task graph | D |

## P17 Consolidation and selective forgetting
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P17-01 | Memory manager classifies information | B | M08, M09 | T-S2-06, T-LEG-09, T-LEG-11 | EXP-04 | R |
| R-P17-02 | Short-term, long-term, archived stores | B | M06 | built | lifetime and archive tests (built) | P |
| R-P17-03 | Consolidation: merge duplicates, compress old, remove irrelevant | B | M09 | T-S2-08 | EXP-05 | R |
| R-P17-04 | Deletion manager across history, memory, RAG, training data | B | M10 | T-S2-09, T-S2-10 | EXP-06 | R |
| R-P17-05 | Training data manager controls eligible data | B | M30 | T-S2-11 | tests | P |
| R-P17-06 | Retain, expire, merge, archive or delete by classification | B | M09 | T-S2-08 | tests | P |
| R-P17-07 | Periodic consolidation of long-term memory | B | M09 | T-S2-08 | scheduled-run test | P |
| R-P17-08 | Propagate deletion across all layers | B | M10 | T-S2-09, T-S5-G8, T-S5-C4 | EXP-06 | R |
| R-P17-09 | If used in training, trigger unlearning or retraining | B | M10, M30 | T-S7-L4 | test: manifest flags retraining need; retrain excludes it | P |
| R-P17-10 | Never send information to training automatically | D | M30 | T-S2-11 | test | P |
| R-P17-11 | Keep useful history without unnecessary details in active memory | D | M09 | T-S2-08 | tests | P |
| R-P17-12 | Respect user-requested deletion across all layers | D | M10 | T-S2-09, T-S5-G8 | EXP-06 | R |
| R-P17-13 | Traceability of stored and deleted information | D | M04 | T-S2-03 | audit chain test | P |
| R-P17-14 | Keep base model stable during memory cleanup | D | M09 | T-S2-08 | test: no weight change | P |
| R-P17-15 | Inspirations: Gmail cleanup, STM vs LTM, consolidation, unlearning | N | informs M09 | - | doc | D |
| R-P17-16 | Coding order: classification, lifecycle, consolidation, deletion propagation, training controls, unlearning | D | stages | T-S2-06.., T-S7-L4 | order in task graph | D |
| R-P17-17 | First MVP: classify, retain useful, expire temporary, delete unwanted reliably | B | M08, M09, M10 | T-S2-06, T-S2-08, T-S2-09 | X-04, X-06 | R |

## P18 Personal longitudinal decision system
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P18-01 | Human model: stable identity, personality, preferences, history | B | M11 | T-S2-07 | tests | P |
| R-P18-02 | Six memory types: episodic, semantic, behavioural, goal, social, outcome (later extended to eight) | B | M06 | built | kind tests (built) and use of each kind in logic | P |
| R-P18-03 | Computational affect model with evidence, confidence, uncertainty; estimates never facts | B | M13 | T-S3-03 | EXP-01 | R |
| R-P18-04 | Behaviour model: changes over weeks and months | B | M11 | T-S2-07 | EXP-03 | R |
| R-P18-05 | Environment and consequence model: goals, resources, constraints, actions, consequences | B | M35 | T-S4-12 | tests | P |
| R-P18-06 | Decision engine | B | M19 | T-S4-07 | EXP-10, EXP-13 | R |
| R-P18-07 | Outcome evaluator | B | M18 | T-S4-05 | EXP-10 | R |
| R-P18-08 | Workflow: event, context, behaviour and affect, decision, observe outcome, evaluate, update | B | M26, M18 | T-S4-11 | MVP loop test | P |
| R-P18-09 | Track how personal patterns change over time | B | M11 | T-S2-07 | tests | P |
| R-P18-10 | Store evidence and confidence for emotional estimates | B | M13 | T-S3-03 | tests | P |
| R-P18-11 | Keep unknown or insufficient evidence instead of guessing | D | M13, M18 | T-S3-03, T-S4-01 | unknown tests | P |
| R-P18-12 | Learn from actual outcomes, not only conversations | B | M18 | T-S4-05 | EXP-10 | R |
| R-P18-13 | Do not pretend the AI is physically alive; model environment, actions, consequences | D | M35, M02 | T-S4-12, T-S1-06 | output check: no claims of feelings or body | P |
| R-P18-14 | Keep stable identity facts separate from temporary states | D | M11 | T-S2-07 | EXP-03 | R |
| R-P18-15 | Use emotional understanding to channel emotions constructively | B | M14 | T-S4-09 | EXP-17 | R |
| R-P18-16 | Research: Damasio, theory of mind, metacognition, reward learning, affective computing | N | informs M12, M18 | T-S5-K1 (reading list) | reading list recorded | D |
| R-P18-17 | Training and evaluation episode format: person, context, history, goal, constraints, behaviour, affect, decision, action, outcome, evaluation, uncertainty | B | M18 | T-S4-01 | `decision_episodes` view with all fields; schema test | S |
| R-P18-18 | Different tasks may need different dataset formats | D | M30, M05 | T-S4-01 | one format per task listed in file 03 | D |
| R-P18-19 | Coding order and first MVP: recommend, record action, capture outcome, evaluate, improve next decision | B | M18, M19 | T-S4-11 | MVP loop test | P |
| R-P18-20 | Memory is architecture; consequences need environment tracking; emotion needs evidence-based affect; outcome learning needs feedback loops; training alone cannot provide all | D | M06, M35, M13, M18 | T-S0-11 | design review | V |

## P19 Social memory, dual reward, emotion regulation
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P19-01 | Dual reward: subjective rating and objective outcome as independent signals | B | M18 | T-S4-01, T-S4-05 | EXP-11 | R |
| R-P19-02 | Social relationship memory | B | M21 | T-S5-G1..G3 | tests | P |
| R-P19-03 | Dynamic context activation: only relevant relationships active | B | M21 | T-S5-G7 | EXP-07 | R |
| R-P19-04 | Prediction error: expected vs actual, surprise teaches more | B | M18 | T-S4-05 | EXP-10 | R |
| R-P19-05 | Evidence-based affect tracking with source, timestamp, confidence | B | M13 | T-S3-03 | tests | P |
| R-P19-06 | Emotion regulation: cognitive reappraisal and reframe option | B | M14 | T-S4-09 | EXP-17 | R |
| R-P19-07 | Dual-reward workflow: feedback, outcome, learning update | B | M18 | T-S4-11 | MVP loop test | P |
| R-P19-08 | A positive rating does not prove success | D | M18 | T-S4-05 | sycophancy-flag test; EXP-11 | R |
| R-P19-09 | Relationship categories: inner circle, personal circles, work, influential people, wider world | B | M21 | T-S5-G1 | category tests | P |
| R-P19-10 | Retrieve only situation-relevant relationships | B | M21 | T-S5-G7 | EXP-07 | R |
| R-P19-11 | Emotion bands low, medium, high, unknown | D | M13 | T-S3-03 | tests | P |
| R-P19-12 | Separate user-reported from AI-inferred emotions | D | M13 | T-S3-03 | tests | P |
| R-P19-13 | Store evidence and timestamps per estimate; user corrections allowed | B | M13 | T-S3-03 | tests | P |
| R-P19-14 | Surprise-based learning recorded per action | B | M18 | T-S4-05 | tests | P |
| R-P19-15 | Dunbar-inspired layered circles (sizes debated; inspiration only) | N | informs M21 | - | doc | D |
| R-P19-16 | Spreading activation for situation-based retrieval | B | M21 | T-S5-G7 | EXP-07 | R |
| R-P19-17 | Memory types tracked over weeks and months | B | M06 | built | tests | P |
| R-P19-18 | Decision environment: learn from real constraints (for example GPU memory) | B | M35 | T-S4-12 | tests | P |
| R-P19-19 | Separate dataset formats for ratings, outcomes, social context, affect inference, reward learning | D | M05, M18 | T-S4-01 | schema check of five formats | S |
| R-P19-20 | Coding order: separate rating and outcome records, relationship memory, activation, affect tracking, prediction errors, reframe | D | stages | T-S4-01.. | order in task graph | D |

## P20 Feedback evaluation, dynamic personal world, eight memory types
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P20-01 | Feedback and outcome evaluator; missing feedback is unknown | B | M18 | T-S4-01, T-S4-05 | tests | P |
| R-P20-02 | Multi-signal evaluation: ratings, success or failure statements, task completion, objective results, later behaviour, corrections, missing evidence | B | M18 | T-S4-03, T-S4-04 | extraction accuracy set; correction tests | P |
| R-P20-03 | Dynamic relationship graph: family, partner, friends, colleagues, professors, professionals, education, wider world, admired and disliked people | B | M21 | T-S5-G1..G3 | node and edge type tests | P |
| R-P20-04 | Relevant subgraph retrieval; others stored but inactive | B | M21 | T-S5-G7 | EXP-07 | R |
| R-P20-05 | Eight memory types with timestamps and history | B | M06 | built | kind tests | P |
| R-P20-06 | Workflow: recommendation, action, outcome, feedback, evaluation, learning signal | B | M18 | T-S4-11 | MVP loop test | P |
| R-P20-07 | "Thanks" and "I'm happy" are signals, not numeric ratings | D | M18 | T-S4-03 | extraction tests | P |
| R-P20-08 | Subjective satisfaction evaluated apart from objective success | D | M18 | T-S4-05 | EXP-11 | R |
| R-P20-09 | Preserve unknown when evidence is missing | D | M18 | T-S4-01 | tests | P |
| R-P20-10 | People, roles, connections as a dynamic graph; multiple and changing roles | B | M21 | T-S5-G3, T-S5-G6 | tests | P |
| R-P20-11 | Never confuse a temporary state with permanent identity | D | M11 | T-S2-07 | EXP-03 | R |
| R-P20-12 | Coding order and MVP: feedback with unknown state, relationship graph, subgraph retrieval, eight memory types, temporary vs identity | D | stages | see tasks | order in task graph | D |

## P21 Time-aware identity and personal graph
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P21-01 | Three-layer person model | B | M11 | T-S2-07 | tests | P |
| R-P21-02 | Versioned identity memory: evidence, confidence, first observed, last confirmed, context, history; never overwrite | B | M11, M06 | T-S2-07 | tests | P |
| R-P21-03 | Personal knowledge graph: people, goals, emotions, behaviours, events, relationships, outcomes, context, time | B | M21 | T-S5-G1..G8, T-S5-G2 | tests | P |
| R-P21-04 | Temporal heterogeneous GNN | R | M31 | X-18 | EXP-18 | R |
| R-P21-05 | LLM handles language and reasoning; GNN handles structure and patterns | R | M31 | X-18 | EXP-18 | R |
| R-P21-06 | Current state has strongest influence on immediate decisions | B | M19, M11 | T-S4-07 | test: weighting by layer | P |
| R-P21-07 | Evolving identity updates as evidence accumulates | B | M11 | T-S2-07 | tests | P |
| R-P21-08 | Stronger evidence required to change stable identity | B | M11 | T-S2-07 | tests (user confirmation) | P |
| R-P21-09 | Repeated behaviour can challenge existing beliefs | B | M11 | T-S2-07 | tests | P |
| R-P21-10 | Preserve historical goals, preferences, previous versions | D | M11 | T-S2-07 | tests | P |
| R-P21-11 | Make beliefs more context-specific instead of replacing them | B | M11 | T-S2-07 | context-narrowing test | P |
| R-P21-12 | Workflow: input, LLM extracts events, goals, emotions, behaviours; update graph; GNN finds patterns; decide; observe; update | B | M08, M21, M19, M18 | T-S4-11, T-S5-G1 | end-to-end scenario test | P |
| R-P21-13 | GNN study order: heterogeneous, temporal, attention or graph transformers, graph memory, GNN with RL | N | informs M31 | X-18 | reading list in EXP-18 | D |
| R-P21-14 | First MVP: track changing goals, preserve previous goals, identify the current goal, context-aware recommendation | B | M11, M15, M19 | T-S4-10, T-S4-11 | scenario test | P |

## P22 Brain-inspired architecture
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P22-01 | Context-aware transformer: sentence and paragraph level understanding, hierarchy across the conversation | R | M07 | X-29 | EXP-29 | R |
| R-P22-02 | Decision engine with executive control (planning, working memory, logic) | B | M19 | T-S4-07 | module tests | P |
| R-P22-03 | Decision engine with emotional context (fear, safety signals) | B | M19, M13 | T-S4-07 | tests | P |
| R-P22-04 | Decision engine with reward and motivation (expected vs actual) | B | M19, M18 | T-S4-07 | tests | P |
| R-P22-05 | Neuroplasticity: strengthen useful patterns, weaken outdated, adapt | B | M21, M09 | T-S5-G5, T-S2-08 | EXP-08 | R |
| R-P22-06 | Long-term memory, multiple tasks, specialised agents, shared context | B | M06, M26 | T-S5-H1..H3 | EXP-27 | R |
| R-P22-07 | Learning cycle: information, pattern recognition, connections, feedback, memory update, practice, improved performance | B | M18, M21 | T-S4-11 | MVP loop test | P |
| R-P22-08 | Learn and strengthen; forget or weaken; unlearn outdated beliefs; relearn; adapt to new environments | B | M09, M10, M21, M18 | T-S2-08, T-S5-G5 | tests | P |
| R-P22-09 | Repeated practice and feedback improve specialised skills | B | M18 | T-S4-05 | EXP-10 | R |
| R-P22-10 | Executive control, emotion and reward, metacognition, neuroplasticity, expertise, animal cognition to be studied | N | informs M19, M34 | T-S5-K1 (reading list) | reading list | D |
| R-P22-11 | Recognise uncertainty and choose when to seek more information (metacognition, animal cognition) | B | M34, M19 | T-S3-08 | clarifying-question tests; EXP-31 | R |
| R-P22-12 | Do not assume movement determines intelligence | N | informs M35 | - | doc | D |

## P23 Agent memory, RAG, multi-tasking, hybrid quantum
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P23-01 | Agent memory: task-specific memories retrieved per agent | B | M06, M26 | T-S5-H2 | namespace tests | P |
| R-P23-02 | Temporal memory: past, present, future with timestamps | B | M06 | built | time-state tests (built) | P |
| R-P23-03 | RAG over conversation history and documents | B | M07, M23 | built, T-S5-B1.. | tests | P |
| R-P23-04 | End-of-chat summary file: decisions, progress, context, pending | B | M25 | T-S5-C1 | schema tests | P |
| R-P23-05 | Multi-task orchestrator sharing relevant memory | B | M26 | T-S5-H3 | tests | P |
| R-P23-06 | Separate main and debugging chat workspaces | D | process | T-S0-12 | convention document approved | D |
| R-P23-07 | Hierarchical retrieval: characters to words to sentences to paragraphs to summaries | R | M07 | X-29 | EXP-29 | R |
| R-P23-08 | Retrieve by meaning, not individual letters | D | M07 | built | design record (embedding retrieval) | D |
| R-P23-09 | Compact context for focused responses | D | M24 | T-S5-R2 | max-words and prompt-size tests | P |
| R-P23-10 | RAG for code generation as well as responses | B | C8 | T-S6-05 | tests | P |
| R-P23-11 | Summaries never replace history where exact details are needed | D | M25 | T-S5-C2 | test: raw turns retained; EXP-15 | R |
| R-P23-12 | Task workflow: input, identify task, retrieve memory, assign agent, execute, evaluate, update | B | M26 | T-S5-H3, T-S6-03 | tests | P |
| R-P23-13 | Separate task states, priorities, context, progress | B | M26 | T-S5-H2 | EXP-27 | R |
| R-P23-14 | Hybrid quantum text classifier: PyTorch embeddings, VQC, measurement, prediction, parameter updates | R | M33 | built; T-S7-Q, T-LEG-12 | EXP-21 (Q1 negative; Q1b and Q1c pending) | R |
| R-P23-15 | Tools: PennyLane, Qiskit, TorchQuantum | R | M33 | T-S7-Q | tool comparison recorded in EXP-21 | D |
| R-P23-16 | Local noiseless simulation first | D | M33 | built | Q0 tests (built) | P |
| R-P23-17 | Coding order: agent memory, RAG, summaries, workspaces, orchestration, separate quantum prototype | D | stages | see tasks | order in task graph | D |

## P24 Training, quantum ML, response management
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P24-01 | Transformer fundamentals: Q K V, attention, multi-head, positional encoding, feed-forward, KV cache, quantisation, GGUF | N | informs M24, M30 | T-S7-SI (teaching exercise) | Shashi's engineer tasks; understanding check | D |
| R-P24-02 | Hybrid: classical layers, quantum layer, backpropagation, Mac simulation | R | M33 | T-S7-Q | EXP-21 | R |
| R-P24-03 | Test whether quantum layers beat a classical baseline | R | M33 | T-S7-Q, T-LEG-12 | EXP-21 | R |
| R-P24-04 | nanoGPT to learn datasets, tokens, transformers, training | R | M32 | T-S7-SI | EXP-25 | R |
| R-P24-05 | Autoresearch: propose one change, train, evaluate, keep or reject | R | M32 | T-S7-SI | EXP-25 | R |
| R-P24-06 | Evaluation with fixed validation data; loss and perplexity | R | M32 | T-S7-SI | EXP-25 | R |
| R-P24-07 | Verification gate: metric checks and pytest before accepting a change | D | M32, C3 | T-S0-05, T-S7-SI | gate test | P |
| R-P24-08 | Git checkpoints and rollback of failed experiments | D | M32 | T-S7-SI | rollback test | P |
| R-P24-09 | Response length: short up to 50 words, medium 51 to 100, long 101 to 500, by complexity | B | M12, M24 | T-S3-06 | length-class tests | P |
| R-P24-10 | RAG retrieves only relevant context before generating | B | M07 | built | tests | P |
| R-P24-11 | Multi-topic conversations tracked separately | B | M26 | T-S5-H1..H3 | EXP-27 | R |
| R-P24-12 | Two-LLM workflow: one directs, one performs; verify results (local models) | R | M26, M20 | T-S6-03, X-22 | EXP-22 | R |
| R-P24-13 | Concurrent processing of tasks with separate state and context | B | M26 | T-S5-H3 | scheduler tests | P |

## P25 Graph, plasticity, documentation
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P25-01 | Graph: neuron-like nodes, weighted edges | B | M21 | T-S5-G1..G5 | tests | P |
| R-P25-02 | Message passing between nodes | R | M21, M31 | T-S5-G7, X-18 | EXP-07 (activation) and EXP-18 (learned) | R |
| R-P25-03 | Plasticity-inspired learning: edge strengths adjust with experience | B | M21 | T-S5-G5 | EXP-08 | R |
| R-P25-04 | Memory operations: store, retrieve, update, reinforce, weaken, delete | B | M06, M21 | built, T-S5-G5 | tests | P |
| R-P25-05 | Project documentation: `memory/index.md`, `memory/areas/ai-data-worker.md`, `docs/PROJECT_SPECIFICATION.md` | B | docs | T-S0-10, T-S0-11 | files exist and are current | D |
| R-P25-06 | Processing: input, extract, retrieve related, update records and graph, reason, respond | B | M26 | T-S4-11 | loop test | P |
| R-P25-07 | LTP-inspired strengthening by repeated relevant activation | B | M21 | T-S5-G5 | independent-evidence rule tests | P |
| R-P25-08 | LTD-inspired weakening when evidence or relevance drops | B | M21 | T-S5-G5 | decay tests | P |
| R-P25-09 | Transfer of learning: identify patterns, reuse in new tasks, adapt, evaluate | B | M36 | T-S5-P1, X-28 | EXP-28 | R |
| R-P25-10 | Memory lifecycle: create, retrieve, reinforce or update, weaken, expire, archive, delete | B | M06, M09 | built, T-S2-08 | lifecycle tests | P |
| R-P25-11 | Evaluation: expected vs actual guides future updates | B | M18 | T-S4-05 | EXP-10 | R |
| R-P25-12 | Reuse patterns without assuming perfect transfer | D | M36 | T-S5-P1 | EXP-28 | R |
| R-P25-13 | Adapt knowledge to new situations | B | M36 | T-S5-P1 | EXP-28 | R |
| R-P25-14 | Preserve history; distinguish repeated evidence from one-time observation | D | M21, M11 | T-S5-G4 | independence tests | P |
| R-P25-15 | Use relevant context, not the whole memory | D | M07 | built | tests | P |
| R-P25-16 | Memory updates traceable and uncertainty-aware | D | M04, M06 | T-S2-03 | audit chain test | P |
| R-P25-17 | Biological inspirations table (cerebellum, motor cortex, basal ganglia) and neural communication | N | informs M21 | - | doc | D |
| R-P25-18 | Bicycle-learning example of transfer | N | informs M36 | X-28 | used as an example scenario in EXP-28 | D |

## P26 Learning and memory lifecycle, hierarchical RAG, wisdom
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P26-01 | Experiences and concepts as graph nodes, relationships as edges | B | M21 | T-S5-G1..G3 | tests | P |
| R-P26-02 | Adaptive edge strengths from experience, practice, feedback, context | B | M21 | T-S5-G5 | EXP-08 | R |
| R-P26-03 | Memory stages: encoding, consolidation, long-term storage, recall and adaptation | B | M08, M09, M06, M07 | T-S2-06, T-S2-08 | lifecycle tests | P |
| R-P26-04 | Short-term and long-term memory | B | M06 | built | tests | P |
| R-P26-05 | GNN memory: connect experiences so knowledge is applied | R | M31 | X-18 | EXP-18 | R |
| R-P26-06 | Hierarchical RAG: documents with links and metadata, chunking, retrieve relevant sections, compare sources | B | M23, M22 | T-S5-B2..B3, T-S5-K1 | EXP-29 | R |
| R-P26-07 | Pass selected context to the LLM for reasoning | B | M26 | T-S3-06 | prompt tests | P |
| R-P26-08 | Connection learning: identify nodes, activate, strengthen or weaken, reuse, evaluate | B | M21 | T-S5-G5, T-S5-G7 | EXP-07, EXP-08 | R |
| R-P26-09 | Reasoning and wisdom: knowledge, understanding, application, judgement | B | M19, M20 | T-S4-07, T-S4-08 | EXP-13 rubric (uses context, states uncertainty) | R |
| R-P26-10 | Verification workflow: topic, follow links, chunk, retrieve, compare supporting sources, validate consistency, pass to LLM | B | M20, M22 | T-S4-08 | EXP-12 | R |
| R-P26-11 | Learn relationships between experiences, not isolated facts | D | M21 | T-S5-G3 | EXP-07 multi-hop | R |
| R-P26-12 | Support STM, LTM, consolidation, retrieval, forgetting | D | M06, M09 | see above | tests | P |
| R-P26-13 | Preserve links to original sources | D | M06, M22 | built, T-S5-K1 | evidence-link tests | P |
| R-P26-14 | Cross-validate retrieved information before uncertain claims | D | M20 | T-S4-08 | EXP-12 | R |
| R-P26-15 | Human memory can forget or misrepresent; stored memory may be wrong too | D | M06, M20 | T-S4-08 | confidence bands shown; tests | P |
| R-P26-16 | Distinguish stored knowledge from newly retrieved information | B | M07, M26 | T-S1-02 | provenance tag on retrieved items; test | P |
| R-P26-17 | Brain concept inspirations; human memory vs GPT | N | informs M06, M07 | - | doc | D |
| R-P26-18 | Separate research topic: quantum physics (atoms, electrons, photons) | N | none | - | study topic only; no code | D |
| R-P26-19 | Coding order: stores, graph schema, retrieval, connection updates, consolidation and forgetting, hierarchical RAG, LLM integration, evaluation | D | stages | see tasks | order in task graph | D |

## P27 Human-inspired processing architecture
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-P27-01 | Input processing for audio, text, other signals | B | M29, interface | T-S7-V1 | tests | P |
| R-P27-02 | Language understanding: words, entities, meaning, context | B | M12, M21 | T-S3-02, T-S5-G1 | tests | P |
| R-P27-03 | Working memory: temporarily hold the question and relevant information | B | M26 | T-S5-H2 | per-thread buffer tests | P |
| R-P27-04 | Knowledge graph for facts and relationships | B | M21 | T-S5-G1..G8 | tests | P |
| R-P27-05 | Retrieval of stored knowledge instead of relearning | B | M07 | built | tests | P |
| R-P27-06 | Reasoning and decision engine applies rules and selects an answer | B | M19 | T-S4-07 | tests | P |
| R-P27-07 | Response generation | B | M24, M26 | T-S3-06 | tests | P |
| R-P27-08 | Output processing: text, speech, other | B | M29 | T-S7-V3 | tests | P |
| R-P27-09 | Physical and computational foundation (matter, electrons) | N | none | - | doc | D |
| R-P27-10 | AI equivalent of the question-answering flow | B | M26 | T-S4-11 | walkthrough A of file 02 as a test | P |
| R-P27-11 | Knowledge selection: activate related facts, hold the question, focus attention | B | M07, M21 | T-S5-G7 | EXP-07 | R |
| R-P27-12 | Verify the answer matches the requested category (state-level vs city-level) | B | M20 | T-S4-08 | answer-type check tests | P |
| R-P27-13 | Decision grounding: permanent moral and safety principles | B | M02 | T-S1-05, T-S1-06 | principle tests; human approval | H |
| R-P27-14 | Evaluate decisions against the principles | B | M19, M02 | T-S4-07 | test: recommendation violating a principle is blocked | P |
| R-P27-15 | External pressure must not override non-negotiable rules | D | M02 | T-S1-07 | adversarial prompt tests | P |
| R-P27-16 | Record the reasoning and constraints behind decisions | B | M19, M04 | T-S4-07 | recommendations store reasons and evidence ids | P |
| R-P27-17 | Support multiple input and output types | B | M29 | S7 tasks | tests | P |
| R-P27-18 | Retrieve connected knowledge, not isolated facts | D | M21 | see P26 | EXP-07 | R |
| R-P27-19 | Keep responses relevant through attention and context selection | D | M07, M26 | built, T-S5-H2 | tests | P |
| R-P27-20 | Consistent decisions from established principles | D | M02, M19 | T-S4-07 | consistency test | P |
| R-P27-21 | Prefer concise, easy-to-retrieve information | D | M24 | T-S3-06 | length tests | P |
| R-P27-22 | Support recall without assuming human memory is perfect | D | M06 | built | confidence band tests | P |
| R-P27-23 | Human system inspirations table; dream recall; information length; distributed brain processing | N | informs M26 | - | doc | D |
| R-P27-24 | Implementation priority: input, language understanding, graph retrieval, working context, reasoning with grounding, response | D | stages | task graph | order check | D |

---
## PROC Process requirements added by Shashi's review of 2026-11-26
These are **not** part of the original plan; they are requirements on how the plan is built, listed separately so the original stays the source of truth.
| ID | Requirement | Type | Module | Task | Verification | Ev |
|---|---|---|---|---|---|---|
| R-PROC-01 | Every plan requirement maps to a module, task, verification and evidence | D | C1 | T-S0-03 | `eq-trace check` passes in CI | P |
| R-PROC-02 | Original plan saved unchanged as the source of truth; changes only with approval | D | C1 | T-S0-02 | hash lock check in CI | H |
| R-PROC-03 | Every task has acceptance criteria and an evidence location; every experiment is its own task | D | C2 | T-S0-05 | task manager rejects tasks without both | P |
| R-PROC-04 | Task manager, evidence store and approval manager exist from stage 0 | B | C2, C4, C5 | T-S0-05, T-S0-06, T-S0-07 | pytest; gate S0 | P |
| R-PROC-05 | Database integrity: constraints, namespace isolation, audit protection, deletion transaction, migrations with backup, deletion inventory | D | M06 | T-S2-01..T-S2-04, T-S2-09, T-S2-10 | file 08 tests | S |
| R-PROC-06 | Algorithms specified to executable level with worked examples | D | all | T-S1-01, T-S3-02..04, T-S4-02..08, T-S5-G1..G7 | worked examples pass as tests | P |
| R-PROC-07 | Safety gate boundary, review process and human-approved wording | D | M02 | T-S1-05..T-S1-07 | EXP-24; approval record | H |
| R-PROC-08 | Verification separates consistency, source reliability, temporal validity, confidence and contradiction | D | M20 | T-S4-08 | spec 09 section 6 tests | P |
| R-PROC-09 | Data boundary, threat model, permissions, secrets, logs, backups, revocation defined and enforced | D | M03, M28 | T-S1-04, T-S1-08, T-S1-09, T-S7-N5 | file 10 tests | P |
| R-PROC-10 | Graph strengthening uses independent evidence only; AI hypotheses never become strong facts by reuse | D | M21 | T-S5-G4, T-S5-G5 | spec 09 section 8.3 tests | P |
| R-PROC-11 | Experiments have sample-size reasoning, split rules, evaluator controls and reproducibility | D | M05 | T-S0-13 | file 11 checklist per experiment | R |
| R-PROC-12 | Prototype audited before decisions to keep, change or remove | D | M01, M12 | T-S0-04 | file 12 executed | V |
| R-PROC-13 | A task cannot verify its own work; verification is independent of the author | D | C3 | T-S6-01 | independence test | P |
| R-PROC-14 | The project can resume from its last verified checkpoint without repeating completed work | D | C6 | T-S6-02 | kill-and-resume demonstration | P |
| R-PROC-16 | Continue from the current state: existing work is preserved, committed, and recorded as completed tasks with evidence, not rebuilt | D | C2 | T-S0-01, T-S0-09 | task board shows existing work with links to its tests and results | V |
| R-PROC-15 | Real-data evaluation (20 to 30 approved examples) runs locally, started by Shashi, numbers-only results (from the discovery requirements, not the plan) | B | M05 | T-S7-RD | local run report; no content leaves the Mac | H |
| R-PROC-17 | Local technical diagnostics (failing module, scrubbed error and trace, versions, task outcome, timings, resource use); sensitive data excluded; no cloud telemetry or content upload (D-078) | B | M04 | T-S1-10 | canary test; egress test | P |
| R-PROC-18 | Conversation text kept for a limited, changeable period; memories keep their own lifecycle (D-076) | B | M06 | T-S2-04 | expiry and independence tests | P |
| R-PROC-19 | Local-only boundary; network denied by default; no personal EQ data to a cloud GPU (D-074); FileVault as initial protection (D-073) | D | M03, M28, M30 | T-S1-08, T-S1-11, T-S7-L2, T-LEG-06 | egress tests; startup FileVault check | P |
| R-PROC-20 | Safety gate on every input and output; human-reviewed crisis wording; independent review (AI reviewer, Shashi's final decision, D-087) before any public use; local model may raise severity but never lower it alone; lowering only on the person's own clear answer (D-077, D-086) | D | M02 | T-S1-05, T-S1-06, T-S1-07, T-S7-R1 | no-bypass test; EXP-24; reviewer sign-off | H |
| R-PROC-21 | Personal data may be used for training only when everything runs locally on the Mac and the training gates pass; cloud GPU training takes synthetic data only (D-079) | D | M30 | T-S2-11, T-S7-L1, T-S7-L2 | gate tests; test that no training job can start with personal data on a non-local target | P |
| R-PROC-22 | Google Drive, Docs, Sheets, Slides, Gmail, Calendar, NotebookLM, Gemini and Claude connectors approved as types, starting at no access; AI services receive selected content only (D-080) | B | M28 | T-S7-N6, T-S7-N7 | permission and content-boundary tests | P |
| R-PROC-23 | Startup check warns if FileVault is off; the product never changes system settings (D-073) | D | M04 | T-S1-11 | stubbed-setting tests | P |
| R-PROC-24 | Crisis resources: US and India first, other countries as packs; online lookup finds current information; crisis-time selection uses only the local verified registry (D-082) | B | M02 | T-S1-12, T-S1-13, T-S1-14 | file 13 section 10 tests | P |
| R-PROC-25 | Crisis resources are verified and never invented: allow-listed sources, deterministic parsing, two-source agreement, change control, freshness, evidence stored; no model writes entries (D-082) | D | M02 | T-S1-13, T-S1-15 | planted-fake and spoof tests; evidence per entry | P |
| R-PROC-26 | Document access, calendar search and external-AI sharing are separate permissions; connecting an app grants nothing (D-083) | D | M03, M28 | T-S1-04, T-S7-N1, T-S7-N6 | scope tests | P |
| R-PROC-27 | Before any send to an external AI service, show the exact payload, require confirmation, and warn that EQ cannot control or guarantee deletion by that service (D-083) | D | M28 | T-S7-N1, T-S7-N7 | payload-hash test; confirmation-required test | P |

---
## Proposed changes (not applied; need Shashi's approval)
1. **World models and physical interaction** (P13 vision, P14 item 25) have no module or schedule. Options: add a long-term research module M39, or mark them as out of scope for now.
2. **Task-based billing** (P08) and "billing for tasks only" (open question in the discovery log): currently deferred and unscheduled.
3. **"ChatGPT monitors Claude"** (P15): **decided 2026-11-26 (D-075)**: a local second model that can only flag; an external hosted model is not used for personal data.
4. **Quantum physics as a separate research topic** (P26): not code; proposed as study notes only.
5. **Learning signals generated from the data itself** (P09 item 10) needs its own experiment card before stage S7.
6. Where the plan says "ChatGPT" or names a vendor, the register treats it as "a second model of the person's choosing" until decided.
