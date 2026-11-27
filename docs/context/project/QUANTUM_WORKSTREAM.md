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

### 10.1 Bell-pair learning task run (2026-11-01)

Script `experiments/quantum/q0_bell_tasks.py`, output `experiments/quantum/q0_bell_tasks.json`. Two circuits, same measurements.

| | Hadamards only (no entangling gate) | Hadamard + CNOT |
|---|---|---|
| Outcome probabilities (00, 01, 10, 11) | 0.25 each | 0.5, 0, 0, 0.5 |
| Each qubit alone, `<Z>` | 0 | 0 |
| `<Z0 Z1>` (do they agree?) | 0 (equals the product of the singles) | +1 (singles multiply to 0, so they are linked) |
| `<X0 X1>` | +1 | +1 |
| CHSH S | 1.414 | 2.828 |

[VERIFIED] by the run. Note that `<X0 X1>` is +1 in both: one correlator cannot show entanglement. Only the combination in CHSH (or the `<ZZ>` check together with `<XX>`) does.

## 11. Q1 baselines B1 to B5 on action dataset v1 (2026-11-01)

Scripts: `experiments/quantum/q1_baselines.py` (B1 to B4), `q1_llama.py` (B5). Results: `q1_baselines.json`, `q1_llama_llama3.1_8b.json`. Test split (255 examples, unseen wordings), synthetic only. Trained models: mean of 5 seeds. Reduced input for B2/B3 = 8 features (6 PCA of the message embedding, cosine to the closest stored memory, has-memory flag).

| Model | Params | Test macro-F1 | Delete recall |
|---|---|---|---|
| Majority class | - | 0.117 | - |
| B1 keyword rules | - | 0.697 | 1.00 |
| B2 logistic, 8 features | 36 | 0.745 ± 0.005 | 0.85 |
| B3 MLP small, 8 features | 56 | 0.833 ± 0.034 | 0.92 |
| B3 MLP large, 8 features | 420 | 0.942 ± 0.015 | 0.90 |
| B4 logistic, full embedding | 9,228 | 0.939 | 1.00 |
| B5 Llama 3.1 8B zero-shot | - | 0.825 | 1.00 |
| B5 Llama 3.1 8B 12-shot | - | 0.864 | 1.00 |

Caveats: B1 rules were written after reading the templates (flatters B1). The 12 few-shot examples are drawn from train. Llama's weak spot is add (recall 0.47 zero-shot, 0.61 few-shot): it often calls an add an update, even with an empty store or an unrelated stored memory. Dataset v1 is templated; B3-large and B4 may be near its ceiling, so a harder v2 is needed before any claim about a circuit. Open: the success criterion in section 3 (beat B2 and B3) should name which B3 (56 parameters, matched to the circuit, is the fair one).

## 12. Q1 circuit experiment: pre-registered design and criterion (written 2026-11-01, BEFORE any circuit result)

**Data.** Primary: action dataset v2 (unseen fact types and wordings in test). Secondary: v1. Synthetic only.
**Input.** The same 8 standardised features as B2/B3 (6 PCA components of the message embedding, cosine to the closest stored memory, has-memory flag). PCA and scaling are fitted on train only.
**Circuit (fixed now).** 8 qubits, simulated, noiseless (`default.qubit`, backprop). Angle encoding: feature i is the angle of an RY gate on qubit i. Then 2 layers, each: RY and RZ with trainable angles on every qubit, then a CNOT ring (0-1, 1-2, ..., 7-0). Readout: the expectation of Pauli-Z on every qubit (8 numbers) into a linear layer to 4 classes. Trainable parameters: 32 (circuit) + 36 (readout) = 68.
**Training (same for all trained models, not tuned on test).** Adam, learning rate 0.03, 600 full-batch epochs, cross-entropy, no early stopping, the last epoch is reported. Seeds 0 to 4. Test set touched once per seed at the end.
**Comparators.** B2 (36 parameters), B3 small (56 parameters, the one named in the plan), and as a parameter-parity check B3 with 5 hidden units (69 parameters). Reported for context, not part of the criterion: B3 large, B4, B5.
**Ablations.** (a) no entangling gates (the CNOT ring removed); (b) untrained circuit: circuit angles frozen at their random start, only the readout trained; (c) 1 layer.
**Criterion for "useful result" (all must hold on v2):**
1. Circuit mean test macro-F1 is higher than B2 and than B3 small, and the lower end of its 95% interval (t-interval over 5 seeds) is above the upper end of each of theirs.
2. The no-entanglement ablation scores lower than the circuit by at least 0.03 macro-F1, with non-overlapping 95% intervals.
3. Circuit delete recall is not more than 0.05 below B3 small's.
If 1 holds but 2 does not, the gain is not from entanglement and is recorded as such. If 1 does not hold, the result is recorded as negative. Passing this says nothing about production use: that needs the gap to B4 and B5 as well.
**Known limits.** Simulation only (no noise, no hardware). 8 features is a strong information bottleneck for every small model. One dataset family. A circuit passing on v2 would still need v3 or real-data confirmation (local, by Shashi).

## 13. Q1 circuit result on action dataset v2 (2026-11-02): NEGATIVE under the pre-registered criterion

Run: `uv run --group quantum python experiments/quantum/q1_circuit.py v2 600`. Output: `experiments/quantum/q1_circuit_v2.json`. Design exactly as section 12; 5 seeds; test macro-F1 mean with 95% interval.

| Model | Trainable params | Test macro-F1 | Delete recall |
|---|---|---|---|
| Circuit (2 layers, CNOT ring) | 68 | 0.517 [0.472, 0.561] | 0.81 |
| Circuit, no entangling gates | 68 | 0.564 [0.562, 0.565] | 0.91 |
| Circuit, 1 layer | 52 | 0.286 [0.211, 0.361] | 0.34 |
| Circuit, untrained (readout only) | 36 | 0.224 [0.176, 0.272] | 0.13 |
| B2 logistic, 8 features | 36 | 0.563 [0.562, 0.565] | 0.90 |
| B3 MLP, 8 features | 56 | 0.579 [0.564, 0.593] | 0.98 |
| B3 MLP, 8 features | 69 | 0.588 [0.538, 0.638] | 0.90 |
| B4 logistic, full embedding (context only) | 9,228 | 0.795 | 1.00 |
| B5 Llama 3.1 8B zero-shot (context only) | - | 0.668 | 0.95 |
| B5 Llama 3.1 8B 12-shot (context only) | - | 0.772 | 1.00 |

Criteria: (1) beats B2 and B3 with separated intervals: **failed** (below both). (2) ablation lower by 0.03: **failed** (the ablation without entanglement scored higher, 0.564 vs 0.517). (3) delete recall within 0.05 of B3: **failed** (0.81 vs 0.98).

Diagnostic (one seed, train and validation only, not test): train macro-F1 0.625 at 600 epochs and 0.643 at 1,500; validation 0.539 and 0.536. A longer budget does not change the picture, so the result is not just under-training at this budget. It does not rule out a better design (different encoding, readout, learning rate, data re-uploading), which would be a new pre-registered experiment.

Reading: on this task, with these 8 features, this circuit is no better than a linear model and the entangling gates did not help (they slightly hurt, and made seeds vary more). Add recall is near 0.1 for every 8-feature model except the large MLP: the 8-feature bottleneck, not the model family, looks like the main limit (the full-embedding model reaches 0.795). Not yet run: the secondary dataset v1 (about 50 minutes); amplitude encoding variant; more qubits.

## 14. D-069 audit and what these results are (2026-11-04)

**Audit of the v2 label rules** (sampled and counted from the data). Rule 1 (replace-style is an update): 70 examples, labels consistent, defensible. Rule 2 (forget-talk is none): 55 examples, defensible. **Rule 3 (elliptical change with no related stored memory is none) is the weak one:** "Can you make my landlord Tomas?" with nothing stored is labelled none, but D-068 says an uncued statement with no related memory is an add. A reasonable assistant would store it. 56 test and 28 per-wrapper-pair examples (the `no_target` tag) depend on this. Until you decide, results report an "excluding disputed" score alongside the full one. Options: (a) relabel those as add (consistent with D-068), (b) drop them as ambiguous, (c) keep none (the assistant should ask a clarifying question; needs a fifth label). Recommendation: (a). A second contested reading: Llama calls "Forget the old one: my manager is Omar" a delete (0 of 14), a defensible alternative reading of rule 1.

**Scope of every result so far.** These results measure one component: classifying a message into add, update, delete or none, given the closest stored memory, on synthetic templated text. They do not measure the complete EQ layer: memory storage and retrieval working together end to end, emotional understanding, uncertainty, self-monitoring, outcome learning, or behaviour over a long conversation. The earlier 27/27 memory result used a perfect writer. A write path that works (this component plus the lifecycle code that exists) is the missing link between those two results, not the finished system.

## 15. Next quantum experiments (Q1b): pre-registered design (written 2026-11-04, BEFORE any run)

Data: action dataset v2 (primary). Same training protocol as section 12 (Adam, lr 0.03, 600 full-batch epochs, last epoch reported, seeds 0 to 4, test touched once per seed). Same 95% interval rule. Synthetic only, simulated, noiseless.

| Experiment | Input | Circuit | Params | Comparators (same input) |
|---|---|---|---|---|
| Q1-v1 (secondary, running) | the 8 features on v1 | section 12 circuit | 68 | B2, B3 56 and 69 on v1 |
| Q1b-A amplitude encoding | 32 features (30 PCA of the message embedding, cosine, has-memory flag), standardised; amplitude-embedded in 5 qubits (normalised, the vector length is lost) | 3 layers of RY, RZ plus CNOT ring; readout: Pauli-Z of 5 qubits to linear | 30 + 24 = 54 | B2 on 32 features (132 params); B3 with 2 hidden units (78) and 1 hidden unit (41) |
| Q1b-B different readout | as Q1b-A | as Q1b-A; readout: Pauli-Z and Pauli-X of 5 qubits (10 numbers) to linear | 30 + 44 = 74 | as Q1b-A |
| Q1b-C more qubits | 10 features (8 PCA, cosine, has-memory), angle encoding on 10 qubits | 2 layers as section 12; readout Pauli-Z of 10 qubits to linear | 40 + 44 = 84 | B2 on 10 features; B3 with 5 hidden units (79) |

Ablations for each circuit: no entangling gates; untrained circuit (readout only).
Criterion (per experiment, all required, on v2): (1) circuit mean test macro-F1 above B2 and above the larger B3, with its 95% lower bound above their upper bounds; (2) the no-entanglement ablation lower by at least 0.03 with separated intervals; (3) delete recall within 0.05 of the larger B3. Failing 2 while passing 1 = "gain not from entanglement". Context rows, not part of the criterion: B4 (full embedding), Llama 3.1 8B zero- and 12-shot, and the hybrid write path (section 16 when written).
Known limits: amplitude encoding discards vector length; 32 features still drop most of the 768-number embedding; simulation cost grows 2x per qubit (Q1b-C is the slow one); several experiments on one dataset family raise the chance of a lucky pass, so a single pass is not conclusive without a second dataset (v3 or real data, run locally by Shashi).

### 15.1 Amendment (2026-11-04, before any Q1b result): primary dataset is v2.1
D-071 relabelled the disputed examples as add (dataset v2.1). Q1b-A, B and C, and a repeat of the section 12 circuit, now run on v2.1; design, criteria and parameter counts are unchanged. The v2 circuit result (section 13) remains on record unchanged. The v1 run (secondary) is unaffected.

## 16. Q1 circuit on the easy dataset v1 (secondary), 2026-11-04

Same circuit and protocol as section 12. The run crashed at the final criteria step (the v1 baseline file lacked the 69-parameter comparator); the four variant results below were taken from the run log, the per-seed file was not saved, and the script now saves before scoring. Delete recall for the circuit was not captured.

| Model | Params | Test macro-F1 (95% interval) |
|---|---|---|
| Circuit | 68 | 0.757 [0.705, 0.809] |
| Circuit, no entangling gates | 68 | 0.810 [0.810, 0.810] |
| Circuit, 1 layer | 52 | 0.538 [0.452, 0.623] |
| Circuit, untrained | 36 | 0.419 [0.354, 0.484] |
| B2 logistic | 36 | 0.742 |
| B3 MLP | 56 | 0.834 |
| B3 MLP | 69 | 0.854 |

Criterion 1 fails (below B3 56 and not separated from B2); criterion 2 fails (the no-entanglement version is better). Same negative pattern as v2: on this task the entangling gates did not help, and the circuit does not beat a small classical MLP on equal inputs. The circuit is repeated on v2.1 (primary) in the background.

## 17. Q1c: do better inputs help the circuit? Pre-registered design (written 2026-11-04, BEFORE any run)

Motivation: the add-versus-update distinction is the weak point of every model (about 0.45 on uncued adds for B4 and Llama). Two small local models give direct signals for it: a cross-encoder reranker (is the stored memory about the same thing?) and an NLI model (does the message contradict, repeat or sit apart from it?). Downloads approved by Shashi 2026-11-04: `Xenova/ms-marco-MiniLM-L-6-v2` (about 80 MB) and `cross-encoder/nli-deberta-v3-xsmall` int8 ONNX (about 87 MB), both Apache-2.0, stored in `data/models`, run locally. Code: `src/eq_eval/pair_signals.py`, `experiments/write_path/signals_v1.py`.

Signals-only add versus update (done, before this design; test accuracy, majority class 0.571): cosine only 0.755, plus reranker 0.760, plus NLI 0.806, all 0.811. Validation did not improve (0.685 to 0.676), so the signals help less than hoped. Unseen fact types make the validation and test sets small and noisy (14 types between them).

Q1c question: with the signals as inputs, does the circuit do better than small classical models on the same inputs?
- Dataset: v2.1 (primary). Seeds 0 to 4. Same protocol as section 12.
- Input, 8 standardised features (train-fitted): 2 PCA components of the message embedding, cosine to the best memory, has-memory flag, reranker score, NLI contradiction, entailment and neutral (best memory = highest reranker score).
- Circuit: exactly the section 12 circuit (8 qubits, angle encoding, 2 layers, CNOT ring, Z readout, 68 parameters).
- Comparators on the same 8 features: B2 (36), B3 with 4 hidden units (56) and 5 hidden units (69). Context: B4, B4 plus signals, Llama, the hybrid write path.
- Ablations: no entangling gates; untrained circuit.
- Criterion identical to section 12 (three parts, on v2.1). A pass also needs the circuit to beat its own section 12 score (inputs matter), and is not evidence for production use.

## 18. Results on the primary dataset v2.1 (2026-11-04)

Section 12 circuit repeated on v2.1 (`q1_circuit_v2_1.json`): circuit 0.499 [0.454, 0.544] (delete recall 0.78); no entangling gates 0.537 [0.516, 0.557]; 1 layer 0.312; untrained 0.251. Comparators: B2 0.541; B3 56 parameters 0.564 [0.503, 0.625]; B3 69 parameters 0.613. All three criteria fail. Same pattern as v2 and v1: no advantage, entanglement did not help.

Q1b-A, amplitude encoding of 32 features in 5 qubits (`q1b_A_v2_1.json`):

| Model | Params | Test macro-F1 | Delete recall |
|---|---|---|---|
| Circuit (amplitude, 3 layers) | 54 | 0.378 [0.333, 0.423] | 0.45 |
| Circuit, no entangling gates | 54 | 0.261 | 0.13 |
| Circuit, untrained | 24 | 0.245 | 0.23 |
| B2 logistic, 32 features | 132 | **0.771** | 0.95 |
| B3 MLP, 2 hidden units | 78 | 0.674 | 0.65 |
| B3 MLP, 1 hidden unit | 41 | 0.496 | 0.66 |

Criterion 1 fails and criterion 3 fails; criterion 2 passes (entangling gates matter for amplitude encoding, where without them the circuit cannot mix information across qubits), but a circuit that is far below the classical models passes it for a trivial reason, so the experiment is a negative result. Observation: a plain logistic regression on 32 features reaches 0.771 against 0.54 for the same model on 8 features. The input bottleneck matters much more than the model family. Q1b-B (Z and X readout) and Q1b-C (10 qubits) are still running; two earlier files from the pre-relabel run on v2 are kept in `experiments/quantum/pre_relabel_v2/` and are not part of the criteria.
