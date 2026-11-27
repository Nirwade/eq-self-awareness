"""Q1 quantum circuit vs baselines, following the design pre-registered in
docs/context/project/QUANTUM_WORKSTREAM.md section 12. Simulated, noiseless, synthetic data only.

Run: uv run --group quantum python experiments/quantum/q1_circuit.py [v1|v2] [epochs]
"""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pennylane as qml
import torch
from q1_baselines import N_REDUCED, OUT, SEEDS, make_features, score, train_model

from eq_eval.action_metrics import load
from eq_eval.actions import LABELS
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

VERSION = sys.argv[1] if len(sys.argv) > 1 else "v2"
EPOCHS = int(sys.argv[2]) if len(sys.argv) > 2 else 600
N_QUBITS = N_REDUCED
T95 = {5: 2.776}  # two-sided t value, 4 degrees of freedom
dev = qml.device("default.qubit", wires=N_QUBITS)


def make_circuit(layers: int, entangle: bool):
    @qml.qnode(dev, interface="torch", diff_method="backprop")
    def circuit(x, w):
        for i in range(N_QUBITS):
            qml.RY(x[:, i], wires=i)  # angle encoding: one feature per qubit
        for layer in range(layers):
            for i in range(N_QUBITS):
                qml.RY(w[layer, i, 0], wires=i)
                qml.RZ(w[layer, i, 1], wires=i)
            if entangle:
                for i in range(N_QUBITS):
                    qml.CNOT(wires=[i, (i + 1) % N_QUBITS])
        return [qml.expval(qml.PauliZ(i)) for i in range(N_QUBITS)]

    return circuit


class QuantumClassifier(torch.nn.Module):
    def __init__(self, layers=2, entangle=True, train_circuit=True):
        super().__init__()
        self.circuit = make_circuit(layers, entangle)
        w = torch.rand(layers, N_QUBITS, 2) * 2 * math.pi
        self.w = torch.nn.Parameter(w, requires_grad=train_circuit)
        self.readout = torch.nn.Linear(N_QUBITS, 4)

    def forward(self, x):
        z = torch.stack(self.circuit(x, self.w), dim=1).float()
        return self.readout(z)


def trainable(model):
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def interval(values):
    mean, sd = float(np.mean(values)), float(np.std(values, ddof=1))
    half = T95[len(values)] * sd / math.sqrt(len(values))
    return {"mean": round(mean, 4), "low": round(mean - half, 4), "high": round(mean + half, 4)}


def evaluate(make, red, truth, y_tr):
    runs, started = [], time.perf_counter()
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = make()
        train_model(model, red["train"], y_tr, seed, epochs=EPOCHS, lr=0.03)
        with torch.no_grad():
            pred = {s: [LABELS[i] for i in model(red[s]).argmax(1).tolist()] for s in ("val", "test")}
        runs.append({"seed": seed, "val": score(truth["val"], pred["val"]), "test": score(truth["test"], pred["test"]),
                     "trainable": trainable(model)})
        print(f"    seed {seed}: test macro-F1 {runs[-1]['test']['macro_f1']:.3f}", flush=True)
    f1 = [r["test"]["macro_f1"] for r in runs]
    return {"trainable": runs[0]["trainable"], "test_macro_f1": interval(f1),
            "val_macro_f1_mean": round(float(np.mean([r["val"]["macro_f1"] for r in runs])), 4),
            "test_delete_recall_mean": round(float(np.mean([r["test"]["recall"]["delete"] for r in runs])), 4),
            "test_recall_mean": {lab: round(float(np.mean([r["test"]["recall"][lab] for r in runs])), 4) for lab in LABELS},
            "seconds": round(time.perf_counter() - started, 1), "runs": runs}


def main():
    folder = Path(f"scenarios/synthetic/actions_{VERSION}")
    data = {s: load(s, folder) for s in ("train", "val", "test")}
    _, red = make_features(data, FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")))
    truth = {s: [e["label"] for e in data[s]] for s in data}
    y_tr = torch.tensor([LABELS.index(t) for t in truth["train"]])

    variants = {
        "circuit": lambda: QuantumClassifier(2, True),
        "no_entanglement": lambda: QuantumClassifier(2, False),
        "untrained_circuit": lambda: QuantumClassifier(2, True, train_circuit=False),
        "one_layer": lambda: QuantumClassifier(1, True),
    }
    results = {"dataset": VERSION, "epochs": EPOCHS, "seeds": SEEDS}
    for name, make in variants.items():
        print(f"  {name}", flush=True)
        results[name] = evaluate(make, red, truth, y_tr)
        r = results[name]
        print(f"  -> {name}: {r['test_macro_f1']}  params {r['trainable']}  {r['seconds']}s", flush=True)

    (OUT / f"q1_circuit_{VERSION}.json").write_text(json.dumps(results, indent=1))  # save before scoring
    base = json.loads((OUT / f"q1_baselines_{VERSION}.json").read_text())
    ci = {k: interval([r["test"]["macro_f1"] for r in base[k]["runs"]])
          for k in ("B2_logistic_reduced", "B3_mlp_small", "B3_mlp_69")}
    results["baseline_intervals"] = ci
    c, ab = results["circuit"], results["no_entanglement"]
    crit = {
        "1_beats_B2_and_B3_small_with_separated_intervals": all(
            c["test_macro_f1"]["low"] > ci[k]["high"] for k in ("B2_logistic_reduced", "B3_mlp_small")),
        "2_entanglement_ablation_lower_by_0.03_separated": (
            c["test_macro_f1"]["mean"] - ab["test_macro_f1"]["mean"] >= 0.03
            and c["test_macro_f1"]["low"] > ab["test_macro_f1"]["high"]),
        "3_delete_recall_within_0.05_of_B3_small": (
            c["test_delete_recall_mean"] >= base["B3_mlp_small"]["test_delete_recall_mean"] - 0.05),
    }
    results["criteria"] = crit
    (OUT / f"q1_circuit_{VERSION}.json").write_text(json.dumps(results, indent=1))
    print("\nCriteria:", json.dumps(crit, indent=1))


if __name__ == "__main__":
    main()
