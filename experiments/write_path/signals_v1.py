"""Pair signals (reranker, NLI) for every example, and how well they separate add from update.

Run: uv run --group quantum python experiments/write_path/signals_v1.py [v2_1]
Features per example, from the stored memory the reranker scores highest:
  cosine to the best memory, rerank score, NLI (contradiction, entailment, neutral), has-memory flag.
Trained on train, threshold/regularisation fixed in advance (no test tuning). Synthetic data only.
"""

import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, "experiments/quantum")
from q1_baselines import embed_all  # noqa: E402

from eq_eval.action_metrics import load, score  # noqa: E402
from eq_eval.pair_signals import Nli, Reranker  # noqa: E402
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402

DATASET = sys.argv[1] if len(sys.argv) > 1 else "v2_1"
FOLDER = Path(f"scenarios/synthetic/actions_{DATASET}")
CACHE = Path(f"experiments/write_path/signals_{DATASET}.npz")
NAMES = ["cos", "rerank", "nli_contra", "nli_entail", "nli_neutral", "has"]


def signals(examples, embedder, reranker, nli):
    """(n, 6) array. Best memory = highest rerank score; has=0 rows are zeros except rerank=-12 (far below any match)."""
    msgs = embedder.embed_documents([e["text"] for e in examples])
    uniq = sorted({m for e in examples for m in e["existing"]})
    vec = dict(zip(uniq, embedder.embed_documents(uniq), strict=True)) if uniq else {}
    rows, premises, hypotheses, where = [], [], [], []
    for i, e in enumerate(examples):
        if not e["existing"]:
            rows.append([0.0, -12.0, 0.0, 0.0, 1.0, 0.0])
            continue
        scores = reranker.scores(e["text"], e["existing"])
        best = int(np.argmax(scores))
        memory = e["existing"][best]
        rows.append([float(vec[memory] @ msgs[i]), scores[best], 0, 0, 0, 1.0])
        premises.append(memory), hypotheses.append(e["text"]), where.append(i)
    probs = nli.probabilities(premises, hypotheses)
    for i, p in zip(where, probs, strict=True):
        rows[i][2:5] = p.tolist()
    return np.array(rows, dtype=np.float32)


def fit_binary(x, y, epochs=400, wd=1e-2):
    torch.manual_seed(0)
    model = torch.nn.Linear(x.shape[1], 1)
    opt = torch.optim.Adam(model.parameters(), lr=0.05, weight_decay=wd)
    for _ in range(epochs):
        opt.zero_grad()
        torch.nn.functional.binary_cross_entropy_with_logits(model(x).squeeze(1), y).backward()
        opt.step()
    return model


def main():
    data = {s: load(s, FOLDER) for s in ("train", "val", "test")}
    if CACHE.exists():
        sig = dict(np.load(CACHE))
    else:
        embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
        reranker, nli = Reranker(), Nli()
        sig = {s: signals(data[s], embedder, reranker, nli) for s in data}
        np.savez(CACHE, **sig)
    # add vs update only: the decision the models get wrong most
    subsets = {s: [i for i, e in enumerate(data[s]) if e["label"] in ("add", "update")] for s in data}
    y = {s: torch.tensor([float(data[s][i]["label"] == "update") for i in subsets[s]]) for s in data}
    mu, sd = sig["train"].mean(0), sig["train"].std(0) + 1e-6
    sets = {"cosine only": ["cos", "has"], "+ reranker": ["cos", "rerank", "has"],
            "+ NLI": ["cos", "nli_contra", "nli_entail", "nli_neutral", "has"],
            "reranker + NLI (all)": NAMES}
    results = {}
    print(f"{'add vs update, signals only':32s} {'val acc':>8s} {'test acc':>9s}   (chance = majority class)")
    for name, cols in sets.items():
        idx = [NAMES.index(c) for c in cols]
        x = {s: torch.tensor(((sig[s] - mu) / sd)[subsets[s]][:, idx], dtype=torch.float32) for s in data}
        model = fit_binary(x["train"], y["train"])
        acc = {}
        for s in ("val", "test"):
            with torch.no_grad():
                acc[s] = float(((model(x[s]).squeeze(1) > 0).float() == y[s]).float().mean())
        results[name] = acc
        print(f"{name:32s} {acc['val']:>8.3f} {acc['test']:>9.3f}")
    base = {s: float(max(y[s].mean(), 1 - y[s].mean())) for s in ("val", "test")}
    print(f"{'majority class':32s} {base['val']:>8.3f} {base['test']:>9.3f}")
    results["majority"] = base
    Path(f"experiments/write_path/signals_v1_{DATASET}.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
