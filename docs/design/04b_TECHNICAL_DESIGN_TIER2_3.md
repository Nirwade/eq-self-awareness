# Level 3b (continued): Tier 2 and 3 modules, and the control plane

Same card. Tier 3 items are **gated**: each starts only after the experiment named in its card says the simpler approach is not enough.

---
## M14 Self-regulation (pause and reframe)
**Plain words.** Help the person step back from a reaction, only when they want it.
**Why.** The plan names cognitive reappraisal and a reframe button.
**Inside.** A fixed four-step script run by the model with a template: (1) name the feeling, (2) separate facts from interpretation, (3) offer two other readings, (4) pick one small next step. Triggered by the person (button) or offered when state band is high and a pattern exists. An impulse guard can suggest a pause before sending an angry message (needs M28, opt-in). All outputs go through M02 and M20.
**Technology.** Prompt templates plus checks. *Alternative:* a fine-tuned model: premature.
**Verify.** EXP-17 (blind rubric against a plain answer).

## M15 Motivation (goals, progress, time as currency)
**Plain words.** Keep track of goals and what actually moves them forward.
**Inside.** A goal is an evolving-layer claim plus a graph node. Progress comes only from linked outcomes (M18), never from the person's mood. Persistence = share of recent weeks with a linked outcome. **Priority score** = `value x urgency / effort`, with `urgency = 1 / (days to deadline + 1)` and a cost-of-delay term for items with a deadline (start formula; units: value 1 to 5 by the person, effort in hours).
**Technology.** Plain arithmetic. *Alternative:* learned ranking: not enough data.
**Verify.** EXP-23 (agreement with the person's own ranking).

## M16 Empathy (other people's perspective)
**Plain words.** Help the person see another person's possible view, using only what the person has told us.
**Inside.** Perspective hypotheses are labelled "from your account". No profile of the other person is built (D-043); facts about others are restricted memories used only in the relevant situation. The prompt gives the model the person's own statements and asks for two or three possible readings with uncertainty.
**Verify.** Rubric items inside EXP-13; privacy tests that restricted memories do not surface in unrelated chats.

## M17 Social skills
**Plain words.** Adapt tone and length to the person and the relationship; help draft messages.
**Inside.** A style profile (length, formality, directness, humour) updated by moving average from ratings and edits. For drafts, tone comes from the relationship role in the graph (manager, friend, partner). Drafts are shown for approval; sending needs M03 permission and confirmation.
**Verify.** EXP-13 rubric; tests that nothing is sent without confirmation.

---
## M21 Personal knowledge graph (full design)
**Plain words.** A map of the people, goals, events, feelings and habits in the person's life, and how they connect, so related memories come up together.
**Why.** Flat search finds similar text. It cannot answer "what did my manager say about the deadline that stressed me?", which needs links.

1. **What becomes a node.** Types: person, organization, place, goal, event, emotion, behavior, topic, belief. A node is created when an **accepted** memory (add or update from M08) mentions an entity of one of these types. Emotion nodes only for user-reported states or estimates at band medium or above. Behavior nodes only after M11 promotes a pattern. Rejected or `none` messages create nothing.
2. **What becomes an edge.** `knows` (with role: manager, partner), `supports` / `hinders` (to a goal), `caused_by`, `co_occurs`, `followed_by` (time order), `part_of`, `mentioned_with`, `feels_about`.
3. **How edges are created and updated.** After a memory is accepted: extract entities with the local model (spans must exist in the text); match each to a node by normalised label or alias, else embedding similarity >= 0.9 and same type, else create a new node; create edges: `knows` and `feels_about` from the person's own words; `mentioned_with` (weak) for co-occurrence in one memory; `caused_by` only when the person said "because" (user-stated) or as an AI hypothesis with a low weight cap and a "hypothesis" flag; `followed_by` from order within a day. Repeating evidence on a **new day** reinforces; same-day repeats count once. Every change writes an `edge_events` row.
4. **Conflicting relationships.** Never overwrite. A new edge that contradicts an active one (same endpoints and type, opposite polarity, or same slot with a different value) is handled: if the person confirms the change, the old edge gets `valid_to` and the new one starts; if unconfirmed, both become `conflicted`, weights are halved, and retrieval returns both with a flag so the assistant asks. Temporary states do not rewrite identity edges.
5. **Connection weights.** `w = clamp(w_source x (1 - exp(-n/tau)) x 0.5^(days since reinforced / H))`, with `w_source` = 0.7 user-stated, 0.5 observed, 0.3 AI-inferred; `n` = distinct evidence days; `tau = 3`; half-life `H` by type (30 days `mentioned_with`, 365 `knows`; identity-protected edges have a floor of 0.2). Reinforce on a good outcome: `w <- w + 0.1 x (1 - w)`. Weaken on contradiction: `w <- 0.5 x w`. All start values.
6. **How retrieval activates the graph.** Seed nodes from the query (entity match, plus the top 3 by embedding similarity). Spread activation for 2 hops: `a_next(j) = sum_i a(i) x w_ij x 0.6`, drop values under 0.05, cap fan-out at 20 per node (so a hub does not flood everything). Memories linked to activated nodes become extra candidates for M07's gate and ranking; the graph adds a **bounded** boost (at most 30%, same rule as D-062), so relevance stays in charge.
7. **How we test it.** EXP-07 compares graph retrieval with flat retrieval; EXP-08 compares weight rules; EXP-09 tests conflict handling.
8. **Deletion.** A node or edge is removed only if no active memory still supports it; otherwise only that evidence link goes (M10 sweep checks).
9. **Privacy.** Nodes for other people are minimal and restricted; nothing is inferred about them beyond the person's words.
10. **Scale and technology.** Tables in SQLite; adjacency loaded into plain dictionaries per query (a personal graph is thousands of nodes). *Alternatives:* Neo4j or Kuzu (extra service or dependency), NetworkX as storage (no persistence), vector-only (loses structure). Trigger to revisit: more than 1 million edges or retrieval slower than 50 ms.
**Talks to.** M08, M07, M11, M18, M10.

## M22 Psychology knowledge base
**Plain words.** What psychology says, from books and papers, kept strictly apart from what we know about the person.
**Inside.** Reuse the built pipeline (ingest, extract, content hash, licence). Then: chunk (about 300 tokens, paragraph boundaries); the local model proposes concepts and relations as JSON (spans verified); sort into four levels (biological, developmental, cognitive, social); each concept carries `evidence_label` (research, textbook, traditional belief) so astrology or yoga never look like research. Embed for retrieval. Order of sources follows the research roadmap (OpenStax Psychology 2e, NOBA first; licences checked per source).
**Technology.** SQLite `knowledge.db`, nomic embeddings. *Alternative:* one shared store with personal memory: rejected, the plan says never mix them.
**Verify.** EXP-26 (concept extraction precision on a hand-labelled sample).

## M23 Bulk-input RAG
**Plain words.** When someone pastes a long text, pick out only the relevant parts before the model sees it.
**Inside.** Detect bulk when input exceeds 800 tokens (start) or 3+ paragraphs. Chunk at paragraph boundaries (200 to 300 tokens, 40 overlap). Embed, rank by similarity to the person's request, rerank with the cross-encoder (in `data/models`), keep the top chunks within a 1,500-token budget (start). Originals are kept; short inputs skip RAG.
**Technology.** Reuse nomic and the reranker. *Alternatives:* map-reduce summaries (lose detail), long-context model (cost).
**Verify.** EXP-16.

## M24 Model router
**Plain words.** Use the small model for easy turns and the larger one only when needed.
**Inside.** Rules v1: small (Llama 3.2 3B) for greetings, short emotional turns and formatting; large (Llama 3.1 8B) for planning, long context, multi-step reasoning. Features: token count, intent class, retrieval confidence, earlier failures. **Escalate** when the small model's answer fails a check (length, verification). Safety never depends on the router.
**Technology.** Rules, then maybe a small learned router. *Alternatives:* always-large (cost), learned routers that need labelled preference data we do not have.
**Verify.** EXP-14.

## M25 Conversation state (summaries, checkpoints, sleep and resume)
**Plain words.** Keep a compact record of each conversation and the ability to stop and continue.
**Inside.** End-of-chat summary as JSON `{decisions, progress, context, pending}`; every item must cite source turn ids; summaries never replace raw turns. Checkpoints are saved before long tasks: orchestrator state, current step, pending actions. Resume loads the latest checkpoint; steps have idempotency keys so nothing repeats. A summary becomes `stale` when a quoted memory is deleted.
**Technology.** SQLite JSON. *Alternative:* a framework's checkpointer (ties us to that framework).
**Verify.** EXP-15 (fact retention) and a kill-and-resume test.

## M26 Brain (orchestrator) and topic threads
**Plain words.** Decides which modules run for each message and keeps different topics from mixing.
**Inside.** Each message is assigned to a **topic thread** by embedding similarity to open thread centroids (>= 0.6 start), else a new thread. Each thread has its own summary, recent turns and task state. One local model means threads run one at a time; a queue gives each a turn. Module order is a fixed table (file 02 walkthrough A).
**Technology.** Own small state machine. *Alternatives:* LangGraph, CrewAI, AutoGen: evaluate later; we need our own evidence and consent rules and a tiny, testable core.
**Verify.** Tests that context from thread A never appears in thread B (EXP-27).

## M27 Product agents
Gated behind M28. Specialist agents (research, scheduling, drafting) run through M26 and the permission broker. No design beyond that until M28 exists.

## M28 Connectors and computer interaction
**Plain words.** Let the assistant use apps and files, only as far as the person allows.
**Inside.** A **permission broker**: request, consent check (M03), level (read, suggest, execute), confirmation for anything sensitive or irreversible, execute, log (arguments hashed). Order: read-only (calendar, files) first, then suggest, then execute selected actions; desktop control last. Approved connector types and the rules for external AI services: file 10 section 2b (D-080). Tool interface: MCP (a common protocol, already used in this environment).
**Technology.** MCP clients plus the broker. *Alternatives:* hand-written API wrappers per app (more code, less reuse).
**Verify.** Tests: default deny; revoked grant fails immediately; execute without confirmation is impossible.

## M29 Multimodal perception
**Plain words.** Understand voice, images and screens, not only text.
**Inside.** Stage 1: speech-to-text locally (whisper.cpp or faster-whisper: verify install on this Mac), then the normal text pipeline. Stage 2: images through a local vision-language model (verify what Ollama offers). Voice tone and facial expression for emotion only with consent and after text-only is measured; never treated as certain.
**Verify.** EXP-20.

## M30 Training pipeline
**Plain words.** Teach a model new habits from approved data, carefully.
**Inside.** Three kinds of learning: memory (no weights), behavioural profile (no weights), model learning (weights, periodic). Model learning: build a dataset only from `training_manifest` rows with `eligible = 1`; mix in a replay set to limit forgetting; train a LoRA adapter (PEFT / TRL on a GPU, or MLX-LM on the Mac: verify); evaluate on fixed held-out sets **and** the general-capability check; accept only if it improves and nothing regresses; version and keep the previous adapter for rollback. Unlearning: if a deleted item was used, retrain the adapter without it (the simplest method we can trust). **Where it runs (D-074, D-079):** personal data is used only for training that runs entirely on the Mac, after the consent and approval gates; a cloud GPU may be used only with synthetic data.
**Technology.** LoRA (small adapters, base model frozen). *Alternatives:* full fine-tuning (cost), continued pretraining (needs far more text), prompting plus RAG (the baseline it must beat).
**Verify.** EXP-19.

## M31 Temporal graph neural network
**Plain words.** A learned model over the graph that could spot patterns across time.
**Inside.** Build a heterogeneous graph with timestamps from the tables; tasks: predict which links will strengthen, classify behaviour patterns. Train on synthetic personas first; a real person's graph is small, so overfitting is the main risk.
**Technology.** PyTorch Geometric (heterogeneous and temporal support; verify install on the Mac) versus DGL. Baseline: spreading activation (M21).
**Verify.** EXP-18. Expect rejection at personal scale; the experiment decides.

## M32 Self-improvement loop
**Plain words.** An agent proposes one change, tests it, and keeps it only if results improve and tests pass.
**Inside.** One change per round; fixed training budget; fixed validation data; metrics (loss, perplexity for the toy model; task scores for EQ); `pytest` as a gate; git commit to keep or revert to roll back; every round logged as evidence. Starts on a tiny language model (nanoGPT) as a teaching exercise.
**Verify.** EXP-25.

## M33 Quantum experiments
Isolated in `eq_quantum`, never imported by the product. Q1 (circuit classifier for write-path decisions) is a recorded negative result. Q1b and Q1c are scored against the criterion set before running. Nothing quantum enters the product unless an experiment beats the classical baseline under the pre-set rule (EXP-21).

---
# Control plane (the project execution system)

## C1 Blueprint files
`project/project.yaml`, `requirements.yaml`, `architecture.yaml`, `task_graph.yaml`, `completion_criteria.yaml`. Source of truth for what must be built; generated first from these design files, then edited by humans. Format: YAML validated by a schema.

## C2 Task manager
Append-only `tasks.jsonl` (file 03, 3.9). A small Python state machine enforces: states (not_started, ready, in_progress, awaiting_verification, awaiting_approval, completed, failed, blocked, cancelled); a task is `ready` only when all dependencies are `completed`; `completed` requires evidence and a linked check for every acceptance criterion; three failed attempts escalate. *Alternatives:* GitHub Issues or Jira (external, not enforceable offline), LangGraph (framework tied to LLM calls). The task file is plain text in git, so it is reviewable and resumable.

## C3 Verification gate
Runs the task's checks (tests, lint, metric script, pre-set criterion) and writes results into `project/evidence/<task>/`. The checker is separate from the author (a different agent or a script).

## C4 Evidence store
Files plus an index: test output, metric JSON, diffs, review notes, decision-log links. Large artifacts stay out of git (hash only).

## C5 Approval manager
Tasks marked `approval_required` stop at `awaiting_approval`; an entry in `approvals.jsonl` releases them. Safety wording, anything touching real personal data, and any release need approval.

## C6 Recovery
Resume from the last verified checkpoint: read `tasks.jsonl`, find the latest task states, skip completed work, re-run only unfinished steps (idempotent).

## C7 Orchestrator and C8 agents
The orchestrator assigns ready tasks to agent roles (specification, design, developer, testing, review, documentation, deployment, project manager), enforces dependencies and retries, and never does specialist work. Agents read and write shared state; they do not pass results as chat text. Built last (stage S6) on top of C2 to C6.

## C9 CI and releases
CI on every change: ruff, pytest, private-path guard, schema validation of `project/` files. A "release" is a tagged commit plus the evidence bundle for the tasks it contains. No production deployment concept is needed for a local research system; the pipeline stops at a verified tag. Anything user-facing that handles real data needs an explicit approval.
