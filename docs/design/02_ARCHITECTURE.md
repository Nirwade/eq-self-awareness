# Level 2: Architecture

## 2.1 Two planes
- **Product plane**: EQ itself (modules M01 to M33). Runs for a user. Holds personal data. Stays local.
- **Control plane**: the project execution system (task manager, evidence store, approval manager, agents). Builds and checks the product. Holds only project data (tasks, tests, decisions). Never reads the private-data folder.
They share the repository and nothing else. Control-plane code lives under `project_runtime/` (new); product code stays under `src/`.

## 2.2 Module catalogue

Status key: B built, P prototype or partial, N not built. "Package" is where it will live.

| ID | Module | One line | Status | Package |
|---|---|---|---|---|
| M01 | Core | Typed signals, links, module interface, bus, clock, uncertainty | P | `eq_core` |
| M02 | Safety gate | Checks every input and output | N | `eq_safety` |
| M03 | Consent and permissions | Who allowed what, revocable | N | `eq_consent` |
| M04 | Audit and privacy guard | Append-only log; private data stays out of git | B | `eq_memory`, tests |
| M05 | Evaluation harness | Scenarios, conditions, scoring, baselines | B | `eq_eval` |
| M06 | Memory store | Records, versions, evidence, expiry, deletion | B | `eq_memory` |
| M07 | Retrieval and ranking | Relevance gate then bounded boost (ACT-R) | B | `eq_memory` |
| M08 | Write path | Message to add / update / delete / none | P | `eq_memory.write` |
| M09 | Consolidation and forgetting | Merge duplicates, fade, archive | N | `eq_memory.consolidate` |
| M10 | Deletion propagation | Delete reaches summaries, graph, training list | P | `eq_memory.delete` |
| M11 | Person model | Stable, evolving, current-state claims with evidence | N | `eq_person` |
| M12 | Self-awareness | Observe, Recognize, Analyze, Evaluate, Adjust | P | `eq_self` |
| M13 | Affect model | Emotion estimates with evidence, band, source | N | `eq_affect` |
| M14 | Self-regulation | Pause and reframe support | N | `eq_regulate` |
| M15 | Motivation | Goals, progress, persistence, time-as-currency | N | `eq_goals` |
| M16 | Empathy | Other people's perspective, as the user reports it | N | `eq_social` |
| M17 | Social skills | Style adaptation, drafting for relationships | N | `eq_social` |
| M18 | Outcome and dual reward | Rating vs result, prediction error, learning signal | N | `eq_outcome` |
| M19 | Decision engine | Recommend an action from all of the above | N | `eq_decide` |
| M20 | Verification layer | Check claims against evidence; say "I don't know" | N | `eq_verify` |
| M21 | Personal knowledge graph | People, goals, events, emotions, behaviours and links | N | `eq_graph` |
| M22 | Psychology knowledge base | Concepts from books and papers, kept apart from personal memory | P | `eq_knowledge` |
| M23 | Bulk-input RAG | Handle long pasted text cheaply | N | `eq_rag` |
| M24 | Model router | Small model for easy turns, large for hard ones | N | `eq_layer.router` |
| M25 | Conversation state | Summaries, checkpoints, sleep and resume | N | `eq_state` |
| M26 | Brain (orchestrator) | Picks topic, task and modules; keeps tasks separate | N | `eq_orch` |
| M27 | Product agents | Specialist agents for tasks | N | `eq_orch.agents` |
| M28 | Connectors | Apps, files, desktop, through a permission broker | N | `eq_connect` |
| M29 | Multimodal perception | Voice, images, video, screen | N | `eq_senses` |
| M30 | Training pipeline | Eligible data, SFT, LoRA, replay, evaluation, versioning | N | `eq_train` |
| M31 | Temporal GNN | Learned patterns over the graph over time | N | `eq_graph.gnn` |
| M32 | Self-improvement loop | Propose one change, test, keep or roll back | N | `eq_research` |
| M33 | Quantum experiments | Isolated prototypes | B (experiment) | `eq_quantum` |

## 2.3 The messages (how information moves)
Modules never call each other for data they own. They pass named messages on the bus (M01), or call a small interface (memory). Every message has: `id`, `kind`, `source`, `timestamp` (from the injectable clock), `evidence` (list of ids), `confidence` (band or unknown).

| Message | Fields (besides the common ones) | Sent by, to |
|---|---|---|
| `UserTurn` | `text`, `modality`, `conv_id`, `day` | interface to M02 |
| `SafetyVerdict` | `allow`, `flags[]`, `required_notice` | M02 to M26 |
| `Observation` | `text`, `context`, `cues[]`, `memories[]` | M12.observe to M12.recognize |
| `StateEstimate` | `probs{}`, `label`, `band`, `source`, `evidence[]` | M12.recognize to analyze, evaluate, M13 |
| `CauseHypotheses` | list of `{cause, confidence, evidence[]}` | analyze to evaluate |
| `Impact` | `reasoning_risks[]`, `behaviour_risks[]`, `is_pattern`, `note` | evaluate to adjust, M11 |
| `ResponsePlan` | `tone`, `max_words`, `check_in_first`, `hedge`, `ask_to_confirm`, `rules[]` | M12.adjust to M19, M24 |
| `RetrievalRequest` / `RetrievalResult` | query, filters, profile / items with score breakdown | any to M07, M21 |
| `MemoryWrite` | `op` (add/update/delete), `key`, `text`, `kind`, `source`, `turn_id`, `evidence[]` | M08 to M06 |
| `PersonClaimUpdate` | `layer`, `key`, `value`, `polarity`, `evidence[]` | M12, M18 to M11 |
| `Recommendation` | `action_type`, `text`, `expected_value`, `reasons[]`, `uncertainty` | M19 to interface and M18 |
| `OutcomeRecord` | `rec_id`, `taken`, `result`, `rating`, `source` | interface to M18 |
| `LearningSignal` | `rec_id`, `expected`, `actual`, `delta` | M18 to M19, M11, M21 |
| `GraphUpdate` | list of node/edge changes with reasons | M08, M18 to M21 |
| `ConsentCheck` / `ConsentResult` | `scope`, `action` / `allowed`, `needs_confirm` | any to M03 |
| `Checkpoint` | `conv_id`, `step`, `state` | M26 to M25 |

The message names are Python dataclasses in `eq_core.messages` (task T-S1-2). A message that fails validation is rejected, not guessed at.

Built in T-S1-02. Because `kind` and `source` are common names (the message name and the sending module), four fields in the table are carried under other names: `MemoryWrite.memory_kind` and `memory_source`, `StateEstimate.state_source`, `OutcomeRecord.outcome_source`. A delete `MemoryWrite` carries no text. Each retrieved item says where it came from: `existing_memory` (stored before this turn), `newly_stored` (written this turn, naming the write in `written_by`) or `newly_retrieved` (fetched from outside memory). The memories an `Observation` carries are retrieved items too, with the same origins; `check_newly_stored(message, writes, turn)` lets the module that builds a result or observation confirm that a `newly_stored` item names a real write made for this turn (`MemoryWrite.turn_id` is the id of the `UserTurn`), that no write id is repeated, and that the item's id and text match the write's key and text. Printing a message or part shows only its name (and a message's id and sender), never its content, so a log line cannot leak private text (file 10 section 5). Rules from file 09 are checked too: `Cue` carries experiencer and status; `StateEstimate` carries `mixed` and a note, and its label is the leading state; at most three causes, each with evidence, never `high`; `Recommendation.uncertainty` is a sentence and its band is `confidence`.

## 2.4 End-to-end walkthroughs

### A. "I'm so stressed, my boss moved the deadline again"
1. **Interface** sends `UserTurn` to **M02**. Safety checks for crisis wording; none found; `allow`.
2. **M26 Brain** opens a turn, classifies the topic ("work stress"), asks **M07** for memories ("boss", "deadline", "stress") and, later, **M21** for the relevant sub-graph.
3. **M12.Observe** extracts cues ("stressed", "again" = repetition), notes context (time, topic) and passes the retrieved memories along.
4. **M12.Recognize** (with **M13**) turns cues into a probability spread: stress 0.55, anxiety 0.10, unknown 0.35; band medium; source user-reported because of "I'm".
5. **M12.Analyze** proposes causes: work (deadline, boss) with evidence from this message and a memory "boss changed scope last month". Confidence medium.
6. **M12.Evaluate** asks **M11** whether "stress" has appeared on 3+ separate days. It has not: this is treated as a passing state, not identity. Notes the risk: narrow focus.
7. **M12.Adjust** builds a `ResponsePlan`: warm, short (50 words), offer one next step, no diagnosis, say "it sounds like".
8. **M19 Decision** may add a recommendation (for example "write the three things due first"), with an expected value from past outcomes (if any) and an uncertainty.
9. **M24 Router** picks the small model (simple, emotional); **M07** context is trimmed; the prompt is assembled from the plan.
10. **M20 Verification** checks any factual claim in the draft against retrieved evidence; unsupported claims are removed or hedged.
11. **M02 (output)** checks the reply. It goes out.
12. **M08 Write path** decides what to store: a temporary episodic memory (expires in days), an affect estimate (user-reported), a link in **M21** (boss -> deadline -> stress). **M18** opens a `Recommendation` record awaiting an outcome.

### B. "Forget the locker code"
1. **M02** allows. **M08** classifies the message as `delete`, with the target found by **M07** (closest memory above a similarity threshold, confirmed by key).
2. **M06** marks the record deleted, removes the text, writes an audit row with a fixed reason (`user_requested`).
3. **M10** propagates: the vector index entry is removed; **M21** node and edges are detached; **M25** summaries that quote it are marked "stale" and regenerated; the **M30** training manifest marks any example from it `deleted` (and flags a retraining need if it was already used).
4. The reply confirms what was deleted without repeating the code. A later "what's my locker code?" must fail honestly (EXP-06 checks every layer).

### C. Two days later: "I did the three things; it went fine"
1. **M08** sees an outcome-like message. **M18** matches it to the open recommendation, records `taken=yes`, `result=success` (source: user statement), and no numeric rating (rating stays unknown).
2. **M18** computes the `LearningSignal`: expected value 0.6, actual 1.0, delta +0.4. An unexpected success, so the update is larger (bounded).
3. **M19** raises the action value for "prioritise top three" in the "deadline stress" context. **M21** strengthens edges on the path that supported the recommendation. **M11** may add a behaviour claim only if the pattern repeats.

## 2.5 Where data lives
| Data | Store | Reason |
|---|---|---|
| Memories, versions, evidence, audit, uses, idempotency | `memory.db` (SQLite, exists) | Already tested; one file per user namespace |
| Vector index | TurboVec files behind an interface (exact search by default) | Already decided (D-061; assessment says default to exact) |
| Turns, affect estimates, person claims, recommendations, outcomes, graph, consent, summaries, checkpoints | New tables in the same SQLite file (file 03) | One transaction can delete across layers |
| Psychology knowledge | Separate SQLite file `knowledge.db` | Must never mix with personal memory |
| Raw documents | `data/raw/` content-addressed (exists) | Provenance |
| Project tasks, evidence, approvals | `project/tasks.jsonl` and `project/evidence/` in git | Control plane; no personal data |
| Models | `data/models/` (ignored by git) | Large |
| Diagnostics (failures, timings, versions; no content) | `diagnostics.db` (SQLite, own file) | Local only; 30-day retention; no telemetry (file 10 section 9) |

SQLite is enough at personal scale (thousands to low millions of rows). A move to Postgres or a graph database is a decision triggered by a measured problem, not assumed.
