"""Train the request classifier (D-112): logistic regression in numpy on the message embedding and two context
numbers (closeness to the nearest stored memory, shared real word). Ordinary messages weigh more than requests in
the loss only through the class weights below; the threshold is chosen on the check wordings, never on test data.

Run: uv run python experiments/write_path/request_v1/train.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.writepath import request_features

HERE = Path(__file__).resolve().parent


def main() -> None:
    data = [json.loads(line) for line in (HERE / "data.jsonl").read_text(encoding="utf-8").splitlines()]
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    x = np.stack([request_features(embedder, r["text"], r["memories"]) for r in data])
    y = np.array([r["label"] == "request" for r in data], dtype=np.float32)
    train = np.array([r["split"] == "train" for r in data])
    xt, yt = x[train], y[train]
    mean, sd = xt.mean(0), xt.std(0) + 1e-6
    z, zc = (xt - mean) / sd, (x[~train] - mean) / sd
    share = np.where(yt == 1, 0.5 / yt.sum(), 0.5 / (len(yt) - yt.sum()))  # both kinds count equally
    w, b = np.zeros(z.shape[1], dtype=np.float32), 0.0
    for _ in range(600):
        p = 1 / (1 + np.exp(-(z @ w + b)))
        err = (p - yt) * share
        w -= 0.05 * (z.T @ err + 0.01 * w)
        b -= 0.05 * float(err.sum())
    scores = 1 / (1 + np.exp(-(zc @ w + b)))
    truth = y[~train] == 1
    table = []
    for threshold in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        called = scores >= threshold
        table.append({"threshold": threshold, "requests_spotted": round(float(called[truth].mean()), 3),
                      "ordinary_wrongly_called": round(float(called[~truth].mean()), 3)})
        print(table[-1])
    # this signal only adds to the wording and the local model, so it is kept quiet: the lowest threshold that
    # wrongly calls at most 2% of ordinary check messages, fixed here before any test data exists
    quiet = next((t for t in table if t["ordinary_wrongly_called"] <= 0.02), table[-1])
    np.savez(HERE / "model.npz", w=w, b=np.float32(b), mean=mean, sd=sd, threshold=np.float32(quiet["threshold"]))
    (HERE / "report.json").write_text(json.dumps({"chosen": quiet, "table": table}, indent=1) + "\n", encoding="utf-8")
    print("chosen", quiet)


if __name__ == "__main__":
    main()
