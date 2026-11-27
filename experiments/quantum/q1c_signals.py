"""Q1c: the section 12 circuit and its classical comparators, with reranker and NLI signals as inputs.
Design pre-registered in docs/context/project/QUANTUM_WORKSTREAM.md section 17.

Run (after experiments/write_path/signals_v1.py has cached the signals):
  uv run --group quantum python experiments/quantum/q1c_signals.py [v2_1]
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch

DATASET = sys.argv[1] if len(sys.argv) > 1 else "v2_1"
sys.argv = ["q1_circuit", DATASET, "600"]  # q1_circuit reads its dataset and epochs from argv
sys.path.insert(0, "experiments/quantum")
import q1_circuit as qc  # noqa: E402
from q1_baselines import OUT, embed_all, run_seeds  # noqa: E402

from eq_eval.action_metrics import load  # noqa: E402
from eq_eval.actions import LABELS  # noqa: E402
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402

FOLDER = Path(f"scenarios/synthetic/actions_{DATASET}")
SIGNALS = Path(f"experiments/write_path/signals_{DATASET}.npz")


def main():
    data = {s: load(s, FOLDER) for s in ("train", "val", "test")}
    sig = dict(np.load(SIGNALS))  # columns: cos, rerank, nli_contra, nli_entail, nli_neutral, has
    emb = embed_all(FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")), data["train"])[0]
    mean = emb.mean(0)
    comps = np.linalg.svd(emb - mean, full_matrices=False)[2][:2]
    raw = {}
    for s in data:
        m = embed_all(FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")), data[s])[0]
        raw[s] = np.hstack([(m - mean) @ comps.T, sig[s][:, [0, 5, 1, 2, 3, 4]]]).astype(np.float32)
    mu, sd = raw["train"].mean(0), raw["train"].std(0) + 1e-6
    red = {s: torch.tensor((raw[s] - mu) / sd) for s in data}
    truth = {s: [e["label"] for e in data[s]] for s in data}
    y_tr = torch.tensor([LABELS.index(t) for t in truth["train"]])

    results = {"dataset": DATASET, "input": "2 PCA + cos + has + rerank + nli(3)"}
    lin = lambda: torch.nn.Linear(8, 4)  # noqa: E731
    mlp = lambda h: (lambda: torch.nn.Sequential(torch.nn.Linear(8, h), torch.nn.Tanh(), torch.nn.Linear(h, 4)))  # noqa: E731
    for name, make, ep in (("B2_logistic", lin, 300), ("B3_mlp_56", mlp(4), 600), ("B3_mlp_69", mlp(5), 600)):
        r = run_seeds(make, red["train"], y_tr, red["val"], red["test"], truth["val"], truth["test"], epochs=ep)
        results[name] = {"trainable": r["params"], "test_macro_f1": qc.interval([x["test"]["macro_f1"] for x in r["runs"]]),
                         "test_delete_recall_mean": r["test_delete_recall_mean"], "test_recall_mean": r["test_recall_mean"]}
        print(f"  -> {name}: {results[name]['test_macro_f1']}", flush=True)
    for name, make in {"circuit": lambda: qc.QuantumClassifier(2, True),
                       "no_entanglement": lambda: qc.QuantumClassifier(2, False),
                       "untrained_circuit": lambda: qc.QuantumClassifier(2, True, train_circuit=False)}.items():
        results[name] = qc.evaluate(make, red, truth, y_tr)
        print(f"  -> {name}: {results[name]['test_macro_f1']}", flush=True)
    c, ab, b2, b3 = results["circuit"], results["no_entanglement"], results["B2_logistic"], results["B3_mlp_56"]
    results["criteria"] = {
        "1_beats_B2_and_B3_56_separated": all(c["test_macro_f1"]["low"] > x["test_macro_f1"]["high"] for x in (b2, b3)),
        "2_entanglement_ablation_lower_by_0.03_separated": (
            c["test_macro_f1"]["mean"] - ab["test_macro_f1"]["mean"] >= 0.03
            and c["test_macro_f1"]["low"] > ab["test_macro_f1"]["high"]),
        "3_delete_recall_within_0.05_of_B3_56": c["test_delete_recall_mean"] >= b3["test_delete_recall_mean"] - 0.05,
    }
    (OUT / f"q1c_signals_{DATASET}.json").write_text(json.dumps(results, indent=1))
    print(json.dumps(results["criteria"], indent=1))


if __name__ == "__main__":
    main()
