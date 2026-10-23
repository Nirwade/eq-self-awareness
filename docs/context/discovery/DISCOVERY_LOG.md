# Discovery log

Working record of the discovery phase (started 2026-10-23). It separates what Shashi has confirmed from what is assumed, and lists contradictions and gaps. There is no roadmap or order of work here; none is created until discovery is complete and Shashi confirms the summary.

## Confirmed by Shashi (his own words, 2026-10-23)

| # | Fact | Source |
|---|---|---|
| C-1 | The project is believed to be new: Shashi knows of no earlier publication of this idea | Group 1, Q1 |
| C-2 | Goal: turn it into a research paper | Group 1, Q1 |
| C-3 | Goal: build an open-source platform that ordinary people can use, run and investigate | Group 1, Q1 |
| C-4 | The platform should show users how well it performs compared with other public AI products (named: DeepSeek, "hermes-agent", "open worker") | Group 1, Q1 |
| C-5 | First deliverable: research results and a demo for others; a polished version to show an interviewer, a professor or an investor; focus on experiments, evaluation and measurable results to write about | Group 1, Q2 |
| C-6 | The design must carry real users' data from the start, and the first real user is Shashi; public use comes later | Group 1, Q3 |
| C-7 | Success: the main features work from start to finish; tested on 20 to 30 real examples with the share of correct results measured; Shashi uses it himself for a month and judges whether it is useful; he can demonstrate it and explain how it works, the technical decisions and the limitations | Group 1, Q4 |
| C-8 | Shashi's experience: Python, SQL, ML models, LLM integrations, test automation, Git; has built ML pipelines, LLM-based RAG systems and automated tests; still building skill in complete AI applications; prefers practical step-by-step tasks that teach by building | Group 1, Q5 |

## Confirmed by Shashi, group 2 answers (2026-10-23; verbatim in `docs/context/inbox/2026-10-23_part5_discovery_answers.md`)

| # | Fact | Source |
|---|---|---|
| C-9 | DeepSeek, "hermes-agent" and "open worker" were only examples of well-known public AI products. They are NOT baselines. Baselines must be systems similar to ours, and which ones to pick is still to be decided. | Group 2, Q3 |
| C-10 | The core claim to test: a "self-aware EQ AI model" (new algorithms, new logical functions, new features) gives clearly better results than the same LLM without it. The planned design is an ablation: the same LLM alone, against the same LLM plus our EQ layer. | Problem statement |
| C-11 | The idea of the product: an AI that understands the user's emotions, ideas, challenges and goals deeply, and combines that with the logic and maths current models already do. Example given: if the problem statement is understood deeply, delivering the product becomes easier, more accurate and more efficient. | Problem statement |
| C-12 | The metric that proves improvement is NOT decided. Shashi says it needs discussion between him (client), and the lead engineer. | Problem statement |
| C-13 | Four behaviours must be tested (examples; "there are many more"): remembering a fact from an earlier conversation; correcting a remembered fact when told it is wrong; forgetting on request and no longer using it; using earlier conversations to give more relevant advice. | Group 2 |
| C-14 | Testing should be done by separate validation and testing agents so that every update can be checked without manual input. | Group 2 |
| C-15 | Public code, private data: the personal-data part is private and not usable by the public at all. | Group 2 |
| C-16 | Time: at least 2 to 3 hours every day; Shashi also wants to learn what an AI engineer does and upgrade his skills. | Group 2 |
| C-17 | Deadline: in roughly one month he needs to start working on the demo, and it is important. | Group 2 |
| C-18 | Money and computing: no paid-API budget stated; looking for a free GPU; plans to apply for sponsorship if results are good. | Group 2 |
| C-19 | If time runs short, the paper comes first. | Group 2 |
| C-20 | The literature-first approach is already part of the project (research before dataset, D-026). Shashi expects the lead engineer to have read every file and remember the important things. | Group 2 |

## Confirmed by Shashi, replies to the requirements summary (2026-10-23; verbatim in `docs/context/inbox/2026-10-23_part7_confirmation_answers.md`)

| # | Fact | Source |
|---|---|---|
| C-21 | The system is built first; only then is it tested to see whether it genuinely improves advice and learning, instead of assuming it does | Part 7 |
| C-22 | Language model: a free Llama model running locally (through Ollama) | Part 7 |
| C-23 | Trial privacy: personal text stays on Shashi's own machine; no cloud providers during the trial | Part 7 |
| C-24 | Personal data WILL be used for training so the model learns from it, but it is never exposed publicly (not in git or any release) | Part 7 |
| C-25 | Self-awareness is functional, not consciousness: knows what it knows and does not know; tracks confidence separately from how easily a memory comes to mind; recognises its mistakes; knows its limits and when human help is right; considers other people's perspectives without treating guesses as facts; learns from advice, action, feedback and outcome | Part 7 |
| C-26 | Experiment: the same language model in two conditions, baseline without the EQ layer against the system with memory, evidence tracking, uncertainty, emotional understanding and outcome learning; measure better-supported recommendations, more reliable correction of mistakes, better handling of uncertainty | Part 7 |
| C-27 | Candidate baselines: the plain model, full chat history, simple memory retrieval, an open-source memory system. The final comparison is chosen after reading recent related papers. | Part 7 |
| C-28 | Health: knowledge only, inside the D-045 safety rules | Part 7 |
| C-29 | Metrics are still to be chosen | Part 7 |

## Confirmed by Shashi, replies on training and privacy (2026-10-23; verbatim in `docs/context/inbox/2026-10-23_part8_training_and_privacy_answers.md`)

| # | Fact | Source |
|---|---|---|
| C-30 | Start with an existing Llama model; build the EQ layer around it; no new model from scratch | Part 8 |
| C-31 | Fine-tuning an existing model will be done; Shashi's own recommendation is to start without it, build and test the EQ layer first, and consider training later if needed | Part 8 |
| C-32 | Three versions to compare: Llama alone; Llama plus training and no layer; Llama plus the EQ layer. Purpose: identify what causes any improvement | Part 8 |
| C-33 | Personal memories live in a separate local database, not trained into Llama, so they can be corrected, updated or deleted | Part 8 |
| C-34 | Evaluation will use a small, carefully selected set of real examples (approved local data), because synthetic data alone may not show real behaviour; real conversations and memories stay on the Mac | Part 8 |
| C-35 | Aim: keep everything free (local Llama through Ollama, free open-source tools); Shashi asks whether running, storing memories and evaluating can all be done without paid services | Part 8 |

## Confirmed by Shashi, working agreement v2 (2026-10-23; verbatim in `docs/context/inbox/2026-10-23_part9_working_agreement_v2.md`)

| # | Fact | Source |
|---|---|---|
| C-36 | Roles: Claude is senior AI engineer and technical lead (10+ years); Shashi is an AI engineer (5+ years) under that guidance. A real client project: clear requirements, responsibilities, milestones, dashboards, testing, progress tracking. | Part 9 |
| C-37 | Claude works in parallel with Shashi, executes tasks independently where appropriate, runs experiments, analyses results, maintains the project, and guides the technical decisions so Shashi builds practical skills. This replaces the earlier "teach, do not hand over" mentor mode. | Part 9 |
| C-38 | Claude may read, create, edit, move and delete files in the project folder. Before destructive or irreversible changes it explains the impact and gets approval. | Part 9 |
| C-39 | Real personal data stays on the Mac; it is never sent to cloud providers, and that includes this assistant. Use synthetic data for early development; do not rely on it alone to evaluate real-world performance; run real-data experiments locally. | Part 9 |
| C-40 | Training: start with Llama locally through Ollama; build the EQ layer without fine-tuning first; try small local adapters on the Mac; consider cloud training only with approved personal data. | Part 9 |
| C-41 | Goal: a working, measurable project in a realistic time, learning by doing; Claude takes ownership of technical execution, challenges weak assumptions and keeps focus on delivering a tested system rather than endless research or planning. | Part 9 |

## Contradictions raised by part 8: now resolved by part 9

- Real personal data: resolved by C-39. Real data never leaves the Mac, including from the assistant. (The copyright idea is a separate matter and does not change this.)
- Training location: resolved by C-40: local first; cloud training only for personal data Shashi has explicitly approved. What "approved" means in practice (who approves, what is approved, per item or per dataset) is a small open item.

## Contradictions raised by part 8 (history, now resolved above)

- Real personal data: item 6 says it never goes to a cloud provider; item 5 says it is fine if it is processed by a cloud service (such as the assistant used in development) because the project will be copyrighted. Copyright protects authorship; it does not control who sees the data, and it does not cover other people's private information inside conversations (D-043). One rule is needed.
- Training location: item 9 says a free cloud GPU may be used with personal data ("google as well"), which breaks the local-only rule in C-23. One rule is needed.

## Pending change to a decision (not yet recorded in the decision log)

D-031 says personal data is not used for model training by default and only explicitly selected items may enter a training set. Shashi now says personal data will be used for training, kept private. This is compatible with D-031 only if he selects what is used; it also brings the deletion and unlearning problem D-031 describes, and it means trained weights made from personal data can never be published. To be confirmed (see REQUIREMENTS_SUMMARY, questions).

## Corrections to my earlier assumptions

- A-2 ("compare with DeepSeek, hermes-agent, open worker") was my misreading. Resolved by C-9.
- G-1 (public code against private data) is answered by C-15; the exact rule is still to be written down.
- G-3 (what hermes-agent and open worker are) is closed: they are examples only.
- I asked "have you searched for related work?" as if the repository had nothing. What the repository does contain, checked by search: a psychology research roadmap with three finished deep dives (impressions, memory over time, learning and forgetting), which cite Generative Agents (Park and colleagues, 2023), MemGPT (Packer and colleagues, 2023) and a 2024 memory survey. What it does **not** contain: a survey of existing AI systems that give a language model personal memory or emotional awareness, a list of candidate baselines, or a statement of how the novelty claim differs from them. Whether Shashi has done that search outside the repository is the one thing I should ask, not whether he has started research.

## Confirmed earlier in the decision log (still standing unless Shashi says otherwise)

D-001 to D-062: purpose (D-025), order of research before dataset (D-026), first user and public later (D-027), memory rules (D-031, D-044, D-048 to D-051), person model (D-036 to D-043), safety boundary (D-045), and the build decisions D-054 to D-062. Full text in `docs/context/claude/DECISION_LOG.md`.

## Assumptions (not yet confirmed)

| # | Assumption | Why it matters |
|---|---|---|
| A-1 | "New and unique" is a belief, not a checked fact. Related published work exists (personal memory for LLM agents, generative agents, user modelling, affective computing). The novel part may be a specific combination. | A paper needs a precise, defensible claim |
| A-2 | "Compare with DeepSeek, hermes-agent, open worker" assumes a fair comparison exists between a memory and person-model layer and whole models or agents | A comparison needs the same tasks and the same measure for every system |
| A-3 | Three audiences (paper, open-source platform, polished demo) can be served by one first deliverable | They need different things; priority is unknown |
| A-4 | Real personal data of Shashi will be used for the one-month trial | What data, and where it may be sent, is not yet stated |

## Contradictions and gaps found

| # | Item |
|---|---|
| G-1 | "Open-source platform for the public" against "real personal data from the start": the code can be public, the data never. How the data stays out of the repository needs a stated rule. |
| G-2 | Success is defined by 20 to 30 examples plus a month of use, but "better than other AI products" is a different, larger claim. Whether the paper claims superiority or something narrower is open. |
| G-3 | "hermes-agent" and "open worker" are not identified. |
| G-4 | Time available, deadlines, budget and compute are unknown. |
| G-5 | The earlier eleven open questions (see `docs/context/inbox/INTAKE_REPORT.md`, section 4) are still unanswered; they will be asked in the group where they fit. |

## Questions asked, and answers

| Group | Topic | Status |
|---|---|---|
| 1 | Goal, first deliverable, users, success, Shashi's level | Answered 2026-10-23 |
| 2 | Paper claim, comparison, time, budget and compute, priority, real data | Answered 2026-10-23, except: exact paper claim wording, metric, real-data scope and cloud use (still open) |
| 3 | Existing work: what Shashi considers done, which documents are authoritative | Not yet asked |
| 4 | Constraints on safety, privacy and publishing | Not yet asked |
