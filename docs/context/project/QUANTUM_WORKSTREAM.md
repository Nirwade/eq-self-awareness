# Quantum workstream: design and plan (draft 1)

Date: 2026-10-30. Status: DRAFT for Shashi's review. Decision record: D-066 in `docs/context/claude/DECISION_LOG.md`. Nothing here is built.

## 1. Principle

Quantum circuits are tested the same way as any other component: a classical baseline on the same data, an ablation, a pre-written success criterion, and a recorded result whether it wins or loses. Prior literature is context, not our result. We measure.

What "quantum" means here: circuits **simulated on the Mac** (PennyLane, 2 to 4 qubits, noiseless first). Simulation gives no speed advantage, and cost doubles with each added qubit, so any benefit would have to come from the model's structure, not from speed.

## 2. Two parallel tracks and where they meet

| EQ track (foundation) | Quantum track | Shared piece |
|---|---|---|
| E1 Lifecycle: `start_time`, past/present/future, expiry filter (D-063) | Q0 Environment and fundamentals | Experiment record format |
| E2 Idempotency phase 1, delete reason list (D-064, D-065) | | |
| E3 Write path v0 (extract add / update / delete / none) | Q1 Action classification | **Labelled action dataset** |
| E4 Harder retrieval benchmark (paraphrase, many distractors) | Q2 Similarity scoring | **Retrieval benchmark** |
| E5 Evidence links with relation labels in scenarios | Q3 Relationship modelling | **Relation dataset** |
| E6 Reproducible experiment runner (seeds, versions, hardware logged) | Q4 Reproducible quantum runs | Runner |

The three shared pieces are built once and used by both tracks. That is how the tracks help each other: the write path needs the labelled action dataset anyway, and the classical baselines for Q1 to Q3 are also candidate EQ components.

## 3. Quantum tasks

### Q0 Environment and fundamentals (about 5 sessions)

- Add PennyLane and PyTorch as an **optional dependency group** (`quantum`), so the main package stays light. Cost check: both free. Versions pinned.
- Learning tasks, owned by Shashi with the lead reviewing: build a Bell pair; show the two measurements correlate while one qubit alone is 50/50; build a 2-qubit circuit with and without an entangling gate and compare.
- Acceptance: Bell-state correlation test passes; gradient of a small circuit matches a numerical estimate; same seed gives the same result twice.

### Q1 Memory action classification (first experiment)

- **Task:** classify a user message as Add, Update, Delete, or Do nothing.
- **Data:** generated messages with ground truth, many phrasings per class ("actually it's X now", "drop that", "never mind about Y"). Train, validation and test are split by **phrasing template**, not by scenario, so the test measures unseen wording. Synthetic only. Real messages stay on the Mac under the privacy rule.
- **Quantum model:** embedding, reduced to n features (n = 2 to 4 times the number of encoded values), angle-encoded into a circuit with entangling layers, measured, then a classical output layer.
- **Baselines (all on the same data):**
  - B1 keyword rules.
  - B2 logistic regression on the same n reduced features.
  - B3 small neural network with the same number of trainable parameters as the circuit.
  - B4 logistic regression on the full embedding (an upper reference for the small models).
  - B5 Llama as a zero- and few-shot classifier (the likely production competitor).
- **Ablations:** circuit with the entangling gates removed; untrained (random) circuit; fewer layers; more qubits.
- **Metrics:** macro-F1, recall per class (Delete recall matters most, since a missed delete breaks a privacy promise), confusion matrix, parameter count, training time, time per prediction. Mean and 95% interval over at least 5 seeds.
- **Proposed success criterion (to agree before any run):** quantum macro-F1 beats B2 and B3 on the held-out phrasings, with the 95% intervals not overlapping, **and** the no-entanglement ablation scores lower by a margin we set in advance. If not met, record the result as negative. Separately, report how far it is from B4 and B5, because that decides whether it could ever be used.

### Q2 Memory similarity scoring

- **Task:** does a circuit-based similarity (a quantum kernel: how much two encoded states overlap) rank related memories better than cosine?
- **Data:** the retrieval benchmark from E4. The current 84 probes are already 100%, so they cannot show a difference (ceiling effect). We need a harder set first.
- **Baselines:** cosine on the full 768 dimensions (current); cosine on the same reduced n features; a classical RBF kernel on the reduced features; a learned linear projection.
- **Metrics:** recall@1, recall@5, MRR; cost per comparison (a stage-2 re-rank of 100 candidates per query must stay practical).
- **Proposed success criterion:** beats cosine and the RBF kernel **on the same reduced features** by a pre-set margin, with the cost reported. Winning only against reduced-feature cosine and not full cosine means "not useful in production" and is recorded as such.

### Q3 Relationship modelling

This one needs a precise task first. "Entanglement represents relationships" is an idea, not yet a test.

- **Task:** given two memories, label the relation: same subject updated, supports, contradicts, or unrelated. This is what corrections and the evidence links need.
- **Model:** one register per memory; entangling gates between the registers; measure.
- **Why the ablation is informative:** without entangling gates, each qubit's output depends only on its own input. Any interaction between the two memories must then come from the classical layer after measurement. With entanglement the circuit itself can mix them. Whether that helps is what we measure.
- **Baselines:** cosine threshold; classifier on the concatenated and the difference features; Llama labelling the pair.
- **Metrics:** macro-F1, contradiction recall, confusion matrix.
- **Proposed success criterion:** beats the concatenation classifier at the same parameter count, with the no-entanglement circuit scoring lower.

### Q4 Reproducibility

Every quantum run records: seed, library versions, circuit definition, qubit count, dataset version, code commit, hardware, training time, metrics. Reruns must match within a stated tolerance, checked on two clean reruns.

### Noise (later)

After the noiseless results, repeat the best circuit with a simple noise model to see how much of the result survives. Qiskit or TorchQuantum are evaluated only if a specific experiment needs something PennyLane lacks.

## 4. Dependencies

- Q0 depends on nothing and can start now.
- Q1 depends on the labelled action dataset (shared with E3) and the runner (E6).
- Q2 depends on the harder retrieval benchmark (E4).
- Q3 depends on relation-labelled scenarios (E5) and on Q1 infrastructure.
- E3 (write path) does not wait for Q1. If a quantum model does not meet its criterion, the classical or Llama extractor ships.

## 5. Proposed timeline (needs your approval; shared 2 to 3 hours a day)

| Window | EQ track | Quantum track |
|---|---|---|
| 11-02 to 11-06 | E1 lifecycle, E2 idempotency phase 1 and delete reasons, tests | Q0 environment and Bell-state tasks |
| 11-09 to 11-13 | E3 write path v0, action dataset, E6 runner | Q1 baselines B1 to B5 on the dataset |
| 11-16 to 11-20 | M3 paper evaluation v1 | Q1 quantum model and ablations |
| 11-23 to 11-27 | M4 real-data evaluation (local); demo work starts | Q1 write-up and go/no-go |
| 11-30 onward | M5 features | Q2 then Q3 |

Two parallel tracks share one person-time budget, so each moves slower than it would alone. If the paper dates slip, the rule in risk R3 applies: M5 features and Q2 to Q3 move before the paper does.

## 6. Autoresearch gate (not before)

The automated loop may start only when all of these are true:

1. The components it will modify are stable: lifecycle invariants green, write path measured, no failing tests.
2. Experiments are reproducible: two clean reruns of the same configuration match within tolerance.
3. A fixed benchmark exists that the agent cannot edit, plus a held-out set it never sees.
4. Each experiment has a checkpoint, a saved configuration and a rollback.
5. Acceptance criteria are written before the run (metric, margin, resource limit).
6. The agent works in a separate branch or folder and cannot change the stable version. Promoting a change needs Shashi's approval.

Loop: propose one controlled change, apply it, run, score against the fixed benchmark, keep it only if the criteria are met, otherwise revert. Every attempt, kept or reverted, is logged.

## 7. Risks

| ID | Risk | Response |
|---|---|---|
| Q-R1 | Two tracks split limited time | Shared datasets; the paper track wins any conflict |
| Q-R2 | Reducing 768 dimensions to a few features loses most information, so quantum and classical both look weak | Compare on identical reduced features and also report full-feature models; keep reduction method fixed |
| Q-R3 | Small data, many seeds, hyperparameter search inflates results | Fix the search budget in advance; report intervals; hold out test phrasings |
| Q-R4 | Circuit training stalls (flat gradients) | Log gradient size; start with 2 to 4 qubits and shallow circuits; try several initialisations |
| Q-R5 | Quantum branch tempts changes to production code | Prototypes live in a separate package and are never imported by the main system |
| Q-R6 | A positive result hides that Llama does the task better | Always report B5 beside the quantum result |

## 8. Review of Shashi's quantum notes (2026-10-30)

Notes saved verbatim in `docs/context/inbox/2026-10-30_quantum_notes.md`. The vocabulary and the 6-step workflow are sound. Points to correct or check:

1. **Correlation is not unique to entanglement.** Classical systems can be correlated too (two gloves in two boxes). What is special is that entangled states can break a Bell-type limit that no independent-property explanation can meet. Q0 should include a CHSH test: the classical limit is 2, an ideal entangled pair gives about 2.83. That is a concrete check that our simulated entanglement is real.
2. **"Superposition computes everything at once" is misleading.** A measurement returns one result. Any advantage comes from interference between amplitudes, not from trying all answers. The same fact that n qubits hold 2^n amplitudes is why classical simulation gets expensive.
3. **Measurement in simulation is exact, not sampled.** A simulator returns exact expectation values; real hardware needs many repeated shots and returns noisy estimates. Our noiseless results will be cleaner than hardware would give.
4. **Gradients:** backpropagation through the circuit works only on a simulator. Hardware needs parameter-shift rules (several runs per parameter).
5. **QuantFormer and quantum-gpt, checked 2026-10-30.** [VERIFIED from the repository page and search results, not from full papers] quantum-gpt (lorenzomaiuri-dev, MIT licence) is a small project based on nanoGPT that swaps the linear layers inside self-attention for variational circuits (4 qubits per head by default, switchable with a flag). Its results section says "Coming Soon", so it reports no results. QuantFormer (Lunia and Ahmed, PMLR vol. 318, 2026) is a vision transformer for hyperspectral images with a small circuit as a token encoder, not an NLP attention head, and its authors say they do not claim quantum advantage over the strongest classical baselines. Quantum multi-head attention for text is a different paper (arXiv 2501.15630). Neither source supports a claim that quantum circuits beat classical layers for our tasks.
6. **"Little RAM" is true, speed is the issue.** 12 qubits is 4096 amplitudes, tiny. Cost is time per circuit per sample inside the training loop, which grows with batch size and circuit depth.
7. **MPS (the Mac GPU) probably will not run the circuit.** [NEEDS TEST] MPS accelerates the classical PyTorch layers. The circuit simulator needs complex numbers, and MPS support for those is limited, so the circuit likely runs on the CPU. For tiny models, MPS can even be slower than the CPU. Q0 measures this.
8. **Install list:** `pennylane-sf` is a plugin for the Strawberry Fields photonic simulator and is not needed. Install `pennylane` (and optionally `pennylane-lightning` for speed). The project uses Python 3.12 and `uv`, so this goes in an optional dependency group.
9. **GGUF "quantization" is unrelated to quantum.** It means storing model weights in fewer bits. Notes are right that Ollama runs no quantum computation; worth keeping the two words apart in the paper.
10. **The notes skip data encoding, which is the main design choice.** Angle encoding (one feature per qubit) loses most of a 768-number embedding. Amplitude encoding can hold 2^n numbers in n qubits (768 numbers in 10 qubits) but needs a costlier state-preparation step. Q1 starts with angle encoding and an identical reduction for the classical baselines, then tries amplitude encoding as a variant.
11. **A classical model can also model relations** (through interaction terms or a neural network). That is why baseline B3 must be non-linear, so an "entanglement wins" result is not just "any non-linearity wins".
12. **Real quantum hardware (Qiskit cloud) sends circuit inputs to a provider.** Under the privacy rule this allows synthetic data only, and needs your approval first.

## 9. Answers to the review questions (Shashi, 2026-10-30)

- Sources for the notes: confirmed above; neither shows a measured advantage.
- Encoding: angle encoding first, amplitude encoding later as a variant [DECISION]. Angle encoding is the sensible starting point, not "the absolute best"; Q1 will measure it against the baselines.
- Hardware: local simulation only (PennyLane `default.qubit`, noiseless) [DECISION]. Real hardware stays off the plan.
- Gradient method: on `default.qubit` with the PyTorch interface, gradients come from backpropagation through the simulator. The parameter-shift rule is for hardware (or when backprop is unavailable), so the notes' statement applies only to hardware.

## 10. Q0 results (2026-10-30)

Environment: `uv sync --group quantum` (PennyLane 0.45.1, PyTorch 2.15.0, Python 3.12, Apple arm64). Recorded in `experiments/quantum/q0_environment.json`. Package `src/eq_quantum/`, tests `tests/test_quantum_q0.py` (skipped when the group is not installed).

| Check | Result |
|---|---|
| Bell pair: measurements always agree, each qubit alone is 50/50 | [VERIFIED] |
| CHSH: entangled pair 2.828 (above the classical limit of 2); product state 1.414 (below it) | [VERIFIED] |
| With no entangling gate, one qubit's output ignores the other qubit (the basis of the Q3 ablation); with CNOT it depends on it | [VERIFIED] |
| Gradient through the circuit equals the calculus answer and a finite-difference estimate | [VERIFIED] |
| Same inputs give identical results twice | [VERIFIED] (noiseless, exact) |
| Speed: 4 qubits, 2 layers, batch of 64, forward and backward | about 5 ms with the CNOT ring, about 2.5 ms without, on the CPU |
| Mac GPU (MPS) for the circuit | [VERIFIED it does not work]: MPS has no float64, and with float32 PennyLane's simulator mixes CPU and MPS tensors and errors. MPS still helps the classical PyTorch layers |

Consequences: circuits run on the CPU, which is fast enough for 2 to 4 qubits and the small datasets planned. Q0's remaining learning tasks (Shashi) and the repeat of these checks on a second clean run are still open, so Q0 is not closed.
