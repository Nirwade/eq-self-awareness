"""Train C2 on v2.1 train only, check it reproduces the recorded v2.1 test score, then freeze weights and data.

Run: uv run --group quantum python experiments/write_path/exp04_fresh/freeze_c2.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["experiments/quantum", "experiments/write_path", str(HERE)]
from c2 import predict
from q1_baselines import make_features, train_model

from eq_eval.action_metrics import load, score
from eq_eval.actions import LABELS
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

FOLDER = Path("scenarios/synthetic/actions_v2_1")
FILES = ["card.md", "c2.py", "generate_v3.py", "freeze_c2.py", "run.py", "dataset_v3.jsonl", "c2_model.npz"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit(x, y):
    torch.manual_seed(0)
    return train_model(torch.nn.Linear(x.shape[1], 4), x, y, 0, epochs=200, lr=0.01, weight_decay=1e-3)


def main():
    if (HERE / "frozen.json").exists():
        raise SystemExit("already frozen")
    data = {s: load(s, FOLDER) for s in ("train", "val", "test")}
    sig = dict(np.load("experiments/write_path/signals_v2_1.npz"))
    mu, sd = sig["train"].mean(0), sig["train"].std(0) + 1e-6
    full, _ = make_features(data, FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")))
    y = torch.tensor([LABELS.index(e["label"]) for e in data["train"]])
    z = torch.tensor((sig["train"] - mu) / sd, dtype=torch.float32)
    b4, bs = fit(full["train"], y), fit(torch.cat([full["train"], z], 1), y)
    model = {"b4_w": b4.weight.detach().numpy(), "b4_b": b4.bias.detach().numpy(),
             "bs_w": bs.weight.detach().numpy(), "bs_b": bs.bias.detach().numpy(), "mu": mu, "sd": sd}
    np.savez(HERE / "c2_model.npz", **model)
    truth = [e["label"] for e in data["test"]]
    check = {k: score(truth, v) for k, v in predict(model, full["test"].numpy(), sig["test"]).items()}
    for name, r in check.items():
        print(f"v2.1 test {name}: macro-F1 {r['macro_f1']} delete recall {r['recall']['delete']}")
    manifest = {"files": {f: sha(HERE / f) for f in FILES},
                "train_data": {s: sha(FOLDER / f"{s}.jsonl") for s in ("train",)},
                "embedding_model": DEFAULT_MODEL,
                "v2_1_test_reproduction": {k: {"macro_f1": r["macro_f1"], "delete_recall": r["recall"]["delete"]}
                                           for k, r in check.items()}}
    (HERE / "frozen.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
