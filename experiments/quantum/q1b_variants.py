"""Q1b: amplitude encoding (A), a different readout (B), more qubits (C). Design pre-registered in
docs/context/project/QUANTUM_WORKSTREAM.md section 15. Simulated, noiseless, synthetic data only.

Run: uv run --group quantum python experiments/quantum/q1b_variants.py A|B|C [v2]
"""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pennylane as qml
import torch
from q1_baselines import OUT, SEEDS, make_features, score, train_model

from eq_eval.action_metrics import load
from eq_eval.actions import LABELS
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

EXPERIMENT = sys.argv[1]
VERSION = sys.argv[2] if len(sys.argv) > 2 else "v2"
EPOCHS = 600
T95 = 2.776
# experiment -> (input features, qubits, encoding, readout, layers, comparator hidden sizes)
CONFIG = {
    "A": dict(n_features=32, qubits=5, encoding="amplitude", readout="z", layers=3, hidden=(1, 2)),
    "B": dict(n_features=32, qubits=5, encoding="amplitude", readout="zx", layers=3, hidden=(1, 2)),
    "C": dict(n_features=10, qubits=10, encoding="angle", readout="z", layers=2, hidden=(5,)),
}[EXPERIMENT]
Q = CONFIG["qubits"]
dev = qml.device("default.qubit", wires=Q)


def make_circuit(layers, entangle, readout):
    @qml.qnode(dev, interface="torch", diff_method="backprop")
    def circuit(x, w):
        if CONFIG["encoding"] == "amplitude":
            qml.AmplitudeEmbedding(x, wires=range(Q), normalize=True)
        else:
            for i in range(Q):
                qml.RY(x[:, i], wires=i)
        for layer in range(layers):
            for i in range(Q):
                qml.RY(w[layer, i, 0], wires=i)
                qml.RZ(w[layer, i, 1], wires=i)
            if entangle:
                for i in range(Q):
                    qml.CNOT(wires=[i, (i + 1) % Q])
        out = [qml.expval(qml.PauliZ(i)) for i in range(Q)]
        if readout == "zx":
            out += [qml.expval(qml.PauliX(i)) for i in range(Q)]
        return out

    return circuit


class QuantumClassifier(torch.nn.Module):
    def __init__(self, entangle=True, train_circuit=True):
        super().__init__()
        self.circuit = make_circuit(CONFIG["layers"], entangle, CONFIG["readout"])
        self.w = torch.nn.Parameter(torch.rand(CONFIG["layers"], Q, 2) * 2 * math.pi, requires_grad=train_circuit)
        self.readout = torch.nn.Linear(Q * (2 if CONFIG["readout"] == "zx" else 1), 4)

    def forward(self, x):
        return self.readout(torch.stack(self.circuit(x, self.w), dim=1).float())


def trainable(model):
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def interval(values):
    mean, sd = float(np.mean(values)), float(np.std(values, ddof=1))
    half = T95 * sd / math.sqrt(len(values))
    return {"mean": round(mean, 4), "low": round(mean - half, 4), "high": round(mean + half, 4)}


def evaluate(make, red, truth, y_tr, lr=0.03):
    runs, started = [], time.perf_counter()
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = make()
        train_model(model, red["train"], y_tr, seed, epochs=EPOCHS, lr=lr)
        with torch.no_grad():
            test = score(truth["test"], [LABELS[i] for i in model(red["test"]).argmax(1).tolist()])
        runs.append({"seed": seed, "test": test, "trainable": trainable(model)})
        print(f"    seed {seed}: test macro-F1 {test['macro_f1']:.3f}", flush=True)
    return {"trainable": runs[0]["trainable"], "test_macro_f1": interval([r["test"]["macro_f1"] for r in runs]),
            "test_delete_recall_mean": round(float(np.mean([r["test"]["recall"]["delete"] for r in runs])), 4),
            "test_recall_mean": {k: round(float(np.mean([r["test"]["recall"][k] for r in runs])), 4) for k in LABELS},
            "seconds": round(time.perf_counter() - started, 1), "runs": runs}


def main():
    folder = Path(f"scenarios/synthetic/actions_{VERSION}")
    data = {s: load(s, folder) for s in ("train", "val", "test")}
    _, red = make_features(data, FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")), CONFIG["n_features"])
    truth = {s: [e["label"] for e in data[s]] for s in data}
    y_tr = torch.tensor([LABELS.index(t) for t in truth["train"]])
    n = CONFIG["n_features"]
    results = {"experiment": EXPERIMENT, "dataset": VERSION, "config": CONFIG, "epochs": EPOCHS, "seeds": SEEDS}

    comparators = {"B2_logistic": lambda: torch.nn.Linear(n, 4)}
    for h in CONFIG["hidden"]:
        comparators[f"B3_mlp_h{h}"] = lambda h=h: torch.nn.Sequential(
            torch.nn.Linear(n, h), torch.nn.Tanh(), torch.nn.Linear(h, 4))
    for name, make in comparators.items():
        results[name] = evaluate(make, red, truth, y_tr)
        print(f"  -> {name}: {results[name]['test_macro_f1']} params {results[name]['trainable']}", flush=True)
    for name, make in {"circuit": lambda: QuantumClassifier(True),
                       "no_entanglement": lambda: QuantumClassifier(False),
                       "untrained_circuit": lambda: QuantumClassifier(True, train_circuit=False)}.items():
        results[name] = evaluate(make, red, truth, y_tr)
        r = results[name]
        print(f"  -> {name}: {r['test_macro_f1']} params {r['trainable']} {r['seconds']}s", flush=True)

    big = max((k for k in results if k.startswith("B3_")), key=lambda k: results[k]["trainable"])
    c, ab, b2, b3 = results["circuit"], results["no_entanglement"], results["B2_logistic"], results[big]
    results["criteria"] = {
        "1_beats_B2_and_larger_B3_separated": all(c["test_macro_f1"]["low"] > x["test_macro_f1"]["high"] for x in (b2, b3)),
        "2_entanglement_ablation_lower_by_0.03_separated": (
            c["test_macro_f1"]["mean"] - ab["test_macro_f1"]["mean"] >= 0.03
            and c["test_macro_f1"]["low"] > ab["test_macro_f1"]["high"]),
        "3_delete_recall_within_0.05_of_larger_B3": c["test_delete_recall_mean"] >= b3["test_delete_recall_mean"] - 0.05,
        "larger_B3": big,
    }
    (OUT / f"q1b_{EXPERIMENT}_{VERSION}.json").write_text(json.dumps(results, indent=1))
    print(json.dumps(results["criteria"], indent=1))


if __name__ == "__main__":
    main()
