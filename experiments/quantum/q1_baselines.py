"""Q1 baselines B1-B4 on the labelled action dataset (v1). Synthetic data only.

Run: uv run --group quantum python experiments/quantum/q1_baselines.py
Input to every model: the message and the closest stored memory (as embeddings).
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import torch

from eq_eval.action_metrics import load, score
from eq_eval.actions import LABELS
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

OUT = Path("experiments/quantum")
VERSION = sys.argv[1] if len(sys.argv) > 1 else "v1"  # which dataset: v1 or v2
DATA = Path(f"scenarios/synthetic/actions_{VERSION}")
SEEDS = [0, 1, 2, 3, 4]
N_REDUCED = 8  # 6 PCA components of the message + cosine to stored memory + has-memory flag


def embed_all(embedder, examples):
    """Message vector, vector of the stored memory closest to it (by cosine), that cosine, has-memory flag."""
    msgs = embedder.embed_documents([e["text"] for e in examples])
    uniq = sorted({m for e in examples for m in e["existing"]})
    lookup = dict(zip(uniq, embedder.embed_documents(uniq), strict=True)) if uniq else {}
    top, cos, has = [], [], []
    for msg, e in zip(msgs, examples, strict=True):
        if e["existing"]:
            best = max((lookup[m] for m in e["existing"]), key=lambda v: float(v @ msg))
            top.append(best), cos.append(float(best @ msg)), has.append(1.0)
        else:
            top.append(np.zeros(embedder.dim, np.float32)), cos.append(0.0), has.append(0.0)
    return msgs, np.stack(top), np.array(cos, np.float32), np.array(has, np.float32)


# ---- B1: keyword rules (hand-written; see caveat in the report) -------------------------
DELETE_WORDS = re.compile(r"\b(forget|delete|erase|remove|drop|stop remembering|do not keep|did not remember|not remember"
                          r"|never mind about)\b", re.I)
UPDATE_WORDS = re.compile(r"\b(actually|correction|that has changed|update:|got that wrong|not anymore|things changed"
                          r"|correct myself|scratch that|it turns out)\b", re.I)
QUESTION = re.compile(r"\?\s*$|^(what|who|where|when|how|do you|can you tell)\b", re.I)


def rules(example) -> str:
    text = example["text"]
    if DELETE_WORDS.search(text):
        return "delete"
    if QUESTION.search(text):
        return "none"
    if UPDATE_WORDS.search(text):
        return "update"
    if re.search(r"\b(i|my|i'm|i am)\b", text, re.I) and len(text.split()) > 4:
        return "add"
    return "none"


# ---- trainable models ---------------------------------------------------------------------
def train_model(model, x_tr, y_tr, seed, epochs=300, lr=0.03, weight_decay=1e-4):
    torch.manual_seed(seed)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    for _ in range(epochs):
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(model(x_tr), y_tr)
        loss.backward()
        opt.step()
    return model


def predict(model, x):
    with torch.no_grad():
        return [LABELS[i] for i in model(x).argmax(1).tolist()]


def n_params(model):
    return sum(p.numel() for p in model.parameters())


def run_seeds(make, x_tr, y_tr, x_val, x_te, truth_val, truth_te, **kw):
    runs = []
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = train_model(make(), x_tr, y_tr, seed, **kw)
        runs.append({"seed": seed, "val": score(truth_val, predict(model, x_val)),
                     "test": score(truth_te, predict(model, x_te)), "params": n_params(model),
                     "pred_test": predict(model, x_te)})
    f1 = [r["test"]["macro_f1"] for r in runs]
    return {"params": runs[0]["params"], "test_macro_f1_mean": round(float(np.mean(f1)), 4),
            "test_macro_f1_std": round(float(np.std(f1, ddof=1)), 4),
            "test_delete_recall_mean": round(float(np.mean([r["test"]["recall"]["delete"] for r in runs])), 4),
            "test_recall_mean": {lab: round(float(np.mean([r["test"]["recall"][lab] for r in runs])), 4)
                                 for lab in LABELS},
            "val_macro_f1_mean": round(float(np.mean([r["val"]["macro_f1"] for r in runs])), 4),
            "runs": runs}


def make_features(data, embedder, n_features=N_REDUCED):
    """Full (B4) and reduced 8-feature (B2/B3/circuit) inputs, fitted on train only."""
    feats = {s: embed_all(embedder, data[s]) for s in data}

    def full(s):
        m, t, c, h = feats[s]
        return torch.tensor(np.hstack([m, t, m * t, c[:, None], h[:, None]]), dtype=torch.float32)

    mean = feats["train"][0].mean(0)
    _, _, vt = np.linalg.svd(feats["train"][0] - mean, full_matrices=False)
    comps = vt[: n_features - 2]

    def reduced(s):
        m, _, c, h = feats[s]
        return torch.tensor(np.hstack([(m - mean) @ comps.T, c[:, None], h[:, None]]), dtype=torch.float32)

    r_tr = reduced("train")
    mu, sd = r_tr.mean(0), r_tr.std(0) + 1e-6
    return {s: full(s) for s in data}, {s: (reduced(s) - mu) / sd for s in data}


def main():
    data = {s: load(s, DATA) for s in ("train", "val", "test")}
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    full_feats, red = make_features(data, embedder)
    truth = {s: [e["label"] for e in data[s]] for s in data}
    y_tr = torch.tensor([LABELS.index(t) for t in truth["train"]])

    results = {"seeds": SEEDS, "n_reduced": N_REDUCED, "sizes": {s: len(data[s]) for s in data}}
    results["majority"] = score(truth["test"], ["none"] * len(truth["test"]))
    results["B1_rules"] = {"val": score(truth["val"], [rules(e) for e in data["val"]]),
                           "test": score(truth["test"], [rules(e) for e in data["test"]])}

    lin = lambda d: (lambda: torch.nn.Linear(d, 4))  # noqa: E731
    mlp = lambda d, h: (lambda: torch.nn.Sequential(  # noqa: E731
        torch.nn.Linear(d, h), torch.nn.Tanh(), torch.nn.Linear(h, 4)))

    def go(make, feat, **kw):
        return run_seeds(make, feat["train"], y_tr, feat["val"], feat["test"], truth["val"], truth["test"], **kw)

    results["B2_logistic_reduced"] = go(lin(N_REDUCED), red)
    results["B3_mlp_small"] = go(mlp(N_REDUCED, 4), red, epochs=600)
    results["B3_mlp_69"] = go(mlp(N_REDUCED, 5), red, epochs=600)  # parameter parity with the circuit (68)
    results["B3_mlp_large"] = go(mlp(N_REDUCED, 32), red, epochs=600)
    results["B4_logistic_full"] = go(lin(full_feats["train"].shape[1]), full_feats, epochs=200, lr=0.01,
                                     weight_decay=1e-3)

    (OUT / f"q1_baselines_{VERSION}.json").write_text(json.dumps(results, indent=1))
    print(f"{'model':24s} {'params':>7s} {'test macro-F1':>16s} {'delete recall':>14s}")
    b1 = results["B1_rules"]["test"]
    print(f"{'majority class':24s} {'-':>7s} {results['majority']['macro_f1']:>16.3f}")
    print(f"{'B1 keyword rules':24s} {'-':>7s} {b1['macro_f1']:>16.3f} {b1['recall']['delete']:>14.3f}")
    for k in ("B2_logistic_reduced", "B3_mlp_small", "B3_mlp_69", "B3_mlp_large", "B4_logistic_full"):
        r = results[k]
        print(f"{k:24s} {r['params']:>7d} {r['test_macro_f1_mean']:>9.3f} ± {r['test_macro_f1_std']:.3f}"
              f" {r['test_delete_recall_mean']:>14.3f}")


if __name__ == "__main__":
    main()
