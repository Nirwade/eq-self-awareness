# EQ plan to code: traceability matrix (2026-11-25)

Source: the long "EQ plan" Shashi pasted on 2026-11-25. Every section is mapped to a target module and compared with what exists in `src/` today (checked by reading the code and grepping it). Status: **BUILT** (code and tests exist), **PARTIAL**, **NOT BUILT**, **NOT CODE** (explanation, analogy or research reading; nothing to implement, but it informs the design).

Rules for turning the plan into code: each row below becomes one task with acceptance criteria and evidence; analogies (atoms, electrons, neurons) are design names, not features; "never do X" lines become tests that must fail if the rule is broken.

## A. Foundations and analogies

| # | Plan section | Target | Status |
|---|---|---|---|
| A1 | Electron physics, atoms, human body | none | NOT CODE |
| A2 | Atoms/molecules/cells/tissues/organs/brain as code layers; neuron = module (dendrite in, cell body logic, axon out, synapse interface) | `eq_core`: `Signal` (atom), `Link` (molecule), `Module` interface (cell: `receive`, `process`, `emit`), `Bus` (synapse), `Brain` coordinator | NOT BUILT |
| A3 | Charges, attraction, repulsion, ionic bonds, conservation | `Signal.polarity`, `Link.weight` (+/-), conflict detector, invariant checks that state changes conserve consistency | NOT BUILT |
| A4 | Signal strength, voltage, current, wavefunction | `Signal.strength` (confidence/importance/activation), activation difference between modules, probability distribution over emotional states | PARTIAL (confidence bands exist in `eq_memory`) |

## B. Self-awareness pipeline (five modules, then one pipeline)

| # | Plan item | Target | Status |
|---|---|---|---|
| B1 | Observe | `eq_self/observe.py` | NOT BUILT |
| B2 | Recognize internal state | `eq_self/recognize.py` | NOT BUILT |
| B3 | Analyze cause | `eq_self/analyze.py` | NOT BUILT |
| B4 | Evaluate impact | `eq_self/evaluate.py` | NOT BUILT |
| B5 | Adjust future responses | `eq_self/adjust.py` | NOT BUILT |
| B6 | Connect into one pipeline, each module tested alone first | `eq_self/pipeline.py` | NOT BUILT |
| B7 | Other EQ areas (self-regulation, motivation, empathy, social skills, SEL) | `eq_self/*` later | NOT BUILT |
| B8 | State propagation, relationship modelling, conflict/influence detection | `eq_core` | NOT BUILT |

## C. Memory

| # | Plan item | Target | Status |
|---|---|---|---|
| C1 | Records, evidence links, versions, audit, namespaces | `eq_memory` | BUILT (24+ tests) |
| C2 | Permanent vs temporary, expiry, check expiry on retrieval | `eq_memory.lifecycle`, `service.expired_memory_ids` | BUILT; confirm retrieval path rejects expired records (test) |
| C3 | Past / present / future with timestamps | `TimeState`, `start_time` | BUILT |
| C4 | Never overwrite; versioned claims; first seen, last confirmed, context | `VersionRow`, evidence | PARTIAL (no context/exception fields) |
| C5 | AI guesses never become user facts; confirm inference | `confirm_ai_inference` | BUILT |
| C6 | Selective retrieval (vector, relevance gate, ranking) | `eq_memory.retrieval`, `ranking`, `vector_index` | BUILT |
| C7 | Classify info: important, temporary, duplicate, irrelevant | write path classifier (add/update/delete/none) | PARTIAL (best candidate 0.864 macro-F1 on synthetic; not integrated, D-072) |
| C8 | Consolidation engine (merge duplicates, compress, archive) | `eq_memory/consolidate.py` | NOT BUILT (idempotency and archive exist) |
| C9 | Deletion across history, memory, RAG, training data | `DeleteReason`, index crash recovery | PARTIAL (store and index done; no summary or training-list propagation) |
| C10 | Training data manager (nothing trains automatically) | `eq_train/manifest.py` | NOT BUILT |
| C11 | Eight memory types (episodic, semantic, behavioral, goal, social, outcome, identity, temporal) | `eq_memory.model.Kind` | PARTIAL (see Kind enum; outcome field exists) |
| C12 | Three-layer person model (stable, evolving, current state); temporary never becomes identity | `eq_person` | NOT BUILT |
| C13 | Human review: confirm, correct, reject | UI + service | PARTIAL (service methods; UI in `eq_ui`) |
| C14 | "Don't bring up" flag, fading with floor | `set_flags`, ranking | BUILT |

## D. Emotion, outcomes, social

| # | Plan item | Target | Status |
|---|---|---|---|
| D1 | Evidence-based affect: low/medium/high/unknown, source, timestamp, user vs AI inferred | `eq_affect` | PARTIAL (`EmotionalLabel` field only) |
| D2 | Dual reward: subjective rating vs objective outcome; missing = unknown | `eq_outcome` | NOT BUILT |
| D3 | Prediction error (expected vs actual) | `eq_outcome.surprise` | NOT BUILT |
| D4 | Relationship graph, circles, relevant-subgraph activation, spreading activation | `eq_graph` | NOT BUILT |
| D5 | Reframe feature (cognitive reappraisal) | `eq_regulate` | NOT BUILT |
| D6 | Decision engine, outcome evaluator, first MVP: recommend, record, capture outcome, evaluate | `eq_decide` | NOT BUILT |

## E. Retrieval, cost, models

| # | Plan item | Target | Status |
|---|---|---|---|
| E1 | Bulk-input detection and RAG filter | `eq_rag/bulk.py` | NOT BUILT |
| E2 | Hierarchical RAG, source links, cross-source check | `eq_rag` | NOT BUILT (flat retrieval only) |
| E3 | Evidence check layer: "I don't know", confidence thresholds, claim vs evidence | `eq_verify` | NOT BUILT |
| E4 | Model routing small/large, response length 50/100/500 words | `eq_layer/router.py` | NOT BUILT |
| E5 | Token counting, context compression, caching | `eq_layer` (some token logging in `llm.py`) | PARTIAL |
| E6 | Conversation summariser, sleep/resume checkpoints | `eq_state` | NOT BUILT |
| E7 | Multi-topic and concurrent tasks, multi-task orchestrator | `eq_orch` | NOT BUILT |
| E8 | Time-as-currency scoring | `eq_decide.time_value` | NOT BUILT |

## F. Knowledge and learning

| # | Plan item | Target | Status |
|---|---|---|---|
| F1 | Psychology knowledge base (four levels), kept apart from personal memory | `eq_knowledge` + `ai_data_worker` ingest | PARTIAL (ingest/extract built; one PDF) |
| F2 | Knowledge graph with weighted edges, plasticity (LTP/LTD), message passing | `eq_graph` | NOT BUILT |
| F3 | Temporal heterogeneous GNN | `eq_graph.gnn` | NOT BUILT (research order given) |
| F4 | Self-supervised data pipeline, quality/consent gates, replay data | `eq_train` | NOT BUILT |
| F5 | SFT, LoRA, QLoRA, evaluation before accepting a model | `eq_train` | NOT BUILT (decision D5: no fine-tuning until M3/M4) |
| F6 | Three learning types: memory, behavioural profile, model | `eq_memory`, `eq_person`, `eq_train` | PARTIAL |
| F7 | Autoresearch loop with verification gate and git rollback | `eq_research` | NOT BUILT |

## G. Experiments, integrations, safety

| # | Plan item | Target | Status |
|---|---|---|---|
| G1 | Hybrid quantum classifier | `eq_quantum`, `experiments/quantum` | BUILT as experiment; negative result |
| G2 | Evaluation harness, ablation, baselines | `eq_eval` | BUILT (synthetic) |
| G3 | Connected apps with per-action permissions, revoke, confirmation | `eq_connect` | NOT BUILT |
| G4 | Multimodal input (voice, image, video), file and desktop use | `eq_senses` | NOT BUILT |
| G5 | Safety: no diagnosis, crisis handling, non-negotiable rules | `eq_safety` | NOT BUILT |
| G6 | Belief-practice knowledge (astrology, yoga) labelled as belief, not evidence | `eq_knowledge` | NOT BUILT |
| G7 | Multi-agent organisation and project lifecycle | project execution system | NOT BUILT |
| G8 | Privacy: private data local, deny rule, git guard | `.claude/settings.json`, tests | BUILT |

## What this shows
- Built: the memory core (C1 to C6, C14), evaluation, privacy, one experiment.
- Biggest gaps: shared core abstractions (A2), the self-awareness pipeline (B), outcomes and affect (D), graph (D4, F2), verification layer (E3), safety (G5).
- Roughly 60 requirement groups; about 12 built, 10 partial, the rest not built. Some of the plan is explanation or research reading and has no code.

## Proposed order (to confirm)
1. Close the write path (C7) and add integration tests (C2 expiry on retrieval).
2. `eq_core` shared interfaces (A2 to A4), small and tested.
3. Self-awareness modules B1 to B5, one at a time, then B6.
4. Outcome and affect records (D1 to D3), then decision MVP (D6).
5. Graph and relationships (D4), then consolidation and deletion propagation (C8, C9).
6. Verification and safety (E3, G5) before anything is user-facing.
7. Routing, summaries, resume, orchestration (E).
8. Training pipeline and GNN last (F), after M3/M4 results.
