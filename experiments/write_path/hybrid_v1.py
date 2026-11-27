"""Write-path candidates compared on the SAME test examples (dataset v2.1, synthetic only):
  B4              logistic on full embedding features (message, closest memory, product, cosine, flag)
  B4 + signals    the same plus reranker score and NLI probabilities of the best memory
  Llama           zero-shot / 12-shot (saved predictions)
  Llama + arbiter Llama keeps delete/none; for add/update a signals-only logistic decides (threshold from val)

Run: uv run --group quantum python experiments/write_path/hybrid_v1.py [v2_1]
Needs signals_v1.py (cached signals), q1_llama.py val and test predictions.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, "experiments/quantum")
sys.path.insert(0, "experiments/write_path")
from q1_baselines import OUT, make_features, train_model  # noqa: E402
from signals_v1 import fit_binary  # noqa: E402

from eq_eval.action_metrics import load, score  # noqa: E402
from eq_eval.actions import LABELS  # noqa: E402
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402

DATASET = sys.argv[1] if len(sys.argv) > 1 else "v2_1"
FOLDER = Path(f"scenarios/synthetic/actions_{DATASET}")


def group(e):
    t = set(e["tags"])
    if "elliptical" in t:
        return "elliptical-" + ("no_target" if "no_target" in t else "update")
    for k in ("replace_style", "forget_talk", "other_person", "question", "generic", "named", "needs_context"):
        if k in t:
            return k
    return ("uncued-" if "uncued" in t else "cued-") + e["label"]


def by_group(test, predicted):
    tally = defaultdict(lambda: [0, 0])
    for e, p in zip(test, predicted, strict=True):
        g = group(e)
        tally[g][1] += 1
        tally[g][0] += p == e["label"]
    return {g: round(c / n, 2) for g, (c, n) in sorted(tally.items())}


def logistic_4class(x_tr, y_tr, x_te, seed=0):
    torch.manual_seed(seed)
    model = train_model(torch.nn.Linear(x_tr.shape[1], 4), x_tr, y_tr, seed, epochs=200, lr=0.01, weight_decay=1e-3)
    with torch.no_grad():
        return [LABELS[i] for i in model(x_te).argmax(1).tolist()]


def main():
    data = {s: load(s, FOLDER) for s in ("train", "val", "test")}
    truth = {s: [e["label"] for e in data[s]] for s in data}
    sig = dict(np.load(f"experiments/write_path/signals_{DATASET}.npz"))
    mu, sd = sig["train"].mean(0), sig["train"].std(0) + 1e-6
    z = {s: torch.tensor((sig[s] - mu) / sd, dtype=torch.float32) for s in data}
    full, _ = make_features(data, FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")))
    y_tr = torch.tensor([LABELS.index(t) for t in truth["train"]])

    preds = {"B4 full embedding": logistic_4class(full["train"], y_tr, full["test"]),
             "B4 + signals": logistic_4class(torch.cat([full["train"], z["train"]], 1), y_tr,
                                             torch.cat([full["test"], z["test"]], 1))}
    # arbiter: add (0) vs update (1) from signals only, trained on train add/update examples
    sub = {s: [i for i, e in enumerate(data[s]) if e["label"] in ("add", "update")] for s in data}
    yb = {s: torch.tensor([float(data[s][i]["label"] == "update") for i in sub[s]]) for s in data}
    arb = fit_binary(z["train"][sub["train"]], yb["train"])
    with torch.no_grad():
        logit = {s: arb(z[s]).squeeze(1).numpy() for s in ("val", "test")}
    llama = {s: json.loads((OUT / f"q1_llama_llama3.1_8b_{DATASET}{'' if s == 'test' else '_val'}.json").read_text())
             for s in ("val", "test")}
    for mode in ("zero_shot", "few_shot_12"):
        def apply(split, t):
            return [("update" if logit[split][i] > t else "add") if lab in ("add", "update") else lab
                    for i, lab in enumerate(llama[split][mode]["predictions"])]
        grid = {t: score(truth["val"], apply("val", t))["macro_f1"] for t in np.arange(-3, 3.01, 0.25)}
        best = max(grid, key=grid.get)
        preds[f"Llama {mode} (alone)"] = llama["test"][mode]["predictions"]
        preds[f"Llama {mode} + arbiter"] = apply("test", best)

    # delete safeguards, three combinations fixed in advance and chosen on VALIDATION
    p4 = {"val": logistic_4class(full["train"], y_tr, full["val"])}
    ps = {"val": logistic_4class(torch.cat([full["train"], z["train"]], 1), y_tr, torch.cat([full["val"], z["val"]], 1))}
    p4["test"], ps["test"] = preds["B4 full embedding"], preds["B4 + signals"]
    fs = {s: llama[s]["few_shot_12"]["predictions"] for s in ("val", "test")}

    def combo(kind, split):
        out = []
        for a, b, c in zip(p4[split], ps[split], fs[split], strict=True):
            if kind == "C2" and a == "delete" or kind == "C3" and "delete" in (a, c):
                out.append("delete")
            else:
                out.append(b)
        return out

    chosen = max(("C1", "C2", "C3"), key=lambda k: score(truth["val"], ps["val"] if k == "C1" else combo(k, "val"))["macro_f1"])
    for k, label in (("C1", "B4 + signals"), ("C2", "C2 delete if B4 says delete, else B4+signals"),
                     ("C3", "C3 delete if B4 or Llama-12shot says delete, else B4+signals")):
        v = score(truth["val"], ps["val"] if k == "C1" else combo(k, "val"))
        print(f"{k} val macro-F1 {v['macro_f1']:.3f} delete recall {v['recall']['delete']:.2f}  {label}")
        if k != "C1":
            preds[label] = combo(k, "test")
    print("chosen on validation:", chosen)

    results = {}
    print(f"{'candidate':34s} {'macro-F1':>9s} {'delete rec':>11s} {'add rec':>8s} {'upd rec':>8s}")
    for name, p in preds.items():
        s = score(truth["test"], p)
        results[name] = {**s, "groups": by_group(data["test"], p)}
        print(f"{name[:34]:34s} {s['macro_f1']:>9.3f} {s['recall']['delete']:>11.2f} {s['recall']['add']:>8.2f} {s['recall']['update']:>8.2f}")
    groups = sorted(results["B4 full embedding"]["groups"])
    print("\nper message type (accuracy):")
    print(f"{'':22s}" + "".join(f"{n[:14]:>16s}" for n in preds))
    for g in groups:
        print(f"{g:22s}" + "".join(f"{results[n]['groups'][g]:>16.2f}" for n in preds))
    Path(f"experiments/write_path/hybrid_v1_{DATASET}.json").write_text(
        json.dumps({n: {**r, "predictions": preds[n]} for n, r in results.items()}, indent=1))


if __name__ == "__main__":
    main()
