# Requirements summary, draft 3 (working baseline for planning)

Date: 2026-10-23. Status: DRAFT 3. Shashi has not typed "confirmed", but his working agreement v2 (`inbox/part9`) moves the project to planning and execution and answers the blocking questions, so this is the working baseline. Section 9 shows what is still open. This is a summary of what has been said and decided, not a plan: no roadmap, no order of work. Nothing below counts as agreed until Shashi confirms it. Sources: the four parts and the later messages in `docs/context/inbox/`, `DISCOVERY_LOG.md`, and decisions D-001 to D-062.

## 1. The project in one paragraph

A "self-aware EQ AI": a layer that sits on top of a language model and gives it memory of one person, evidence-based emotional understanding, awareness of its own confidence and limits, and learning from the outcomes of its advice. The claim to test is that the same language model, with this layer, gives clearly better results than the same model without it. It starts with one real user (Shashi) and is designed so it can later serve others.

## 2. Outputs and priority

Three outputs: a research paper, an open-source platform others can run and investigate, and a polished demo for an interviewer, professor or investor. If time runs short, the paper comes first. First deliverable: research results and a demo, centred on experiments, evaluation and measurable results.

## 3. What the system must do (requirements stated so far)

| Area | Requirement | Where it comes from |
|---|---|---|
| Remember | Recall a fact from an earlier conversation | Group 2 answers (C-13) |
| Correct | Update what it remembered when told it is wrong; keep the earlier version | C-13; D-042, D-048 |
| Forget | When asked to forget, stop using it; deletion reaches every layer, including training data | C-13; D-031 |
| Personalised advice | Use earlier conversations to give more relevant advice | C-13 |
| Person model | Three layers (stable, evolving, current state); never overwrite history; each belief linked to its evidence with confidence, first and last seen, context, exceptions | D-042, D-044 |
| Memory rules | Recall never raises confidence; the AI never stores its own guesses as the user's memories; "don't bring this up" flag; fading with a floor for identity, goals, key relationships | D-048, D-052 |
| Emotional understanding | Estimate emotions from evidence, never pretend to feel; keep "you told me" apart from "I think"; use plain bands, not false precision | D-039, D-043 |
| Self-awareness | Functional: track its own confidence, uncertainty, mistakes and limits, and be aware that other people exist with their own states. Not a fixed prompt. | D-034, confirmed again by Shashi in his reply on 2026-10-23 |
| Learning from outcomes | Record recommendation, action, outcome, feedback, evaluation; no feedback means unknown, never success or failure; separate "how you felt about the answer" from "what actually happened" | D-036, D-041 |
| Other people | Model the user's relationship, not a full profile of the other person; use now is not remember forever; sensitive items restricted | D-043 |
| Knowledge of beliefs | Know what people's decisions depend on (astrology, yoga, mindfulness, numerology and more), each with an evidence label; the list of what to include is still to be made | D-033 |
| Safety | Not a therapist, no diagnosis shown, no prescribing, points to human help in serious distress; crisis handling to be designed before any public use | D-045 |
| Training | Build the EQ layer without fine-tuning first; then small local adapters on the Mac if justified; cloud training only with explicitly approved personal data. Personal data used for training is never exposed publicly (not in git, not in any release). Earlier text (D-031): not used by default. The separate-memory design means memories can be corrected or deleted without retraining. | D-031, parts 7 to 9 |

## 4. How success will be judged (stated so far)

- The main features work end to end.
- Tested on 20 to 30 real examples, with the share of correct results measured.
- Shashi uses it himself for a month and judges whether it is useful.
- He can demonstrate it and explain how it works, the technical decisions and the limits.
- The core experiment is an ablation: the same language model alone against the same model plus the EQ layer. Separate test agents run the checks without manual input.
- Language model: a free Llama model running locally through Ollama (confirmed). Baselines: plain model, full chat history, simple retrieval, an open-source memory system, final choice after reading recent papers (confirmed). The system is built first and then tested.
- NOT yet decided: the metrics, and the exact wording of the paper's claim.

## 5. Constraints

2 to 3 hours a day, with the wish to learn what an AI engineer does. Demo work to start in about a month. Free tools and free GPU only for now. Personal data stays private and out of the open-source code. Working mode (agreement v2, 2026-10-23): technical lead and engineer working in parallel, Claude executes and maintains, Shashi learns by doing; real personal data never leaves the Mac, including from Claude.

## 6. Existing work (facts only; assessment comes after this summary is confirmed)

Built by the assistant before the working mode changed: document ingest and extraction (MVP-0), memory record store (MVP-1), vector retrieval (MVP-2), strength, fading and ranking (MVP-3). 126 tests pass. MVP-3 is staged and not committed. Research: psychology deep dives 1, 2 and 14, and 62 recorded decisions. No survey of existing AI memory or emotion-aware systems, and no baseline list, exists yet.

## 7. Ideas noted but not decided

Personal graph and graph neural networks, spreading activation, bulk-input retrieval, agent multitasking, connected apps with permissions, small default model, reframe button, clone AI, multi-agent company structure, two models checking each other, health assistant, annotating documents in chat, sentence-level transformers. Full list with source: `docs/context/inbox/INTAKE_REPORT.md`, section 2.

## 8. Assumptions to confirm

1. The thing to build is a layer on top of an existing language model, not a new model trained from scratch.
2. "Self-aware" in the paper means measurable functional awareness (confidence, limits, other people's perspectives), not consciousness.
3. (Resolved) The trial runs locally only: no cloud provider sees personal text.

## 9. Open questions (after agreement v2)

1. The paper's claim in one sentence, and the metrics (first task for Shashi in sprint 1).
2. What "approved personal data" means for cloud training: who approves, and per item or per dataset. Until answered, no personal data goes to the cloud.
3. How forgetting works for anything ever trained into weights (needed only if training on personal data happens).
4. Baselines and related work: found by a literature check scheduled in the plan; Shashi picks one.
5. Small questions still open: "time is currency", "zero-shot models", who "dan" is, billing for tasks only, "memory pound", cross-model checking, bulk-input retrieval scope, "Goal C", multi-agent structure purpose.

## 10. Contradictions found, and their status

- Fixed identity forever (early note) against a versioned identity (D-042): D-042 stands; the stable layer still holds name and core values.
- Consciousness as a fixed prompt against D-034: Shashi's reply confirms D-034 (awareness of self and of others).
- Remedies, medication and cure against D-045: resolved: knowledge only, inside D-045 (part 7).
- Several summaries in the pasted history are older than later decisions (for example "two decisions remain" on emotional labels and archiving, since decided as D-049 and D-050; "five decisions remain" on formulas, since decided as D-052). The decision log is current.
