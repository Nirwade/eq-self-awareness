"""Write path v0: Llama decides the semantic action, a small same-slot detector arbitrates add vs update.

Run (after q1_llama.py has produced val and test predictions on the dataset):
  uv run --group quantum python experiments/write_path/hybrid_v0.py [v2_1]
The detector threshold is chosen on the validation split only; the test split is scored once.
Synthetic data only. The detector is trained on train fact types and tested on unseen ones.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, "experiments/quantum")
from q1_baselines import OUT, embed_all  # noqa: E402,F401

from eq_eval.action_metrics import load, score  # noqa: E402
from eq_eval.actions_v2 import memory_kind  # noqa: E402
from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402

DATASET = sys.argv[1] if len(sys.argv) > 1 else "v2_1"
FOLDER = Path(f"scenarios/synthetic/actions_{DATASET}")


def pairs(embedder, examples):
    """Every (message, stored memory) pair: features, label 'stored memory is an own statement of the same fact type'."""
    msgs = embedder.embed_documents([e["text"] for e in examples])
    uniq = sorted({m for e in examples for m in e["existing"]})
    vec = dict(zip(uniq, embedder.embed_documents(uniq), strict=True)) if uniq else {}
    x, y, owner = [], [], []
    for i, (m, e) in enumerate(zip(msgs, examples, strict=True)):
        for memory in e["existing"]:
            t = vec[memory]
            kind, other = memory_kind(memory)
            x.append(np.concatenate([m * t, np.abs(m - t), [float(m @ t)]]))
            y.append(float(kind is not None and kind == e["fact_key"] and not other))
            owner.append(i)
    return torch.tensor(np.array(x), dtype=torch.float32), torch.tensor(y), np.array(owner)


def train_detector(x, y, seed=0, epochs=300):
    torch.manual_seed(seed)
    model = torch.nn.Linear(x.shape[1], 1)
    opt = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=1e-3)
    for _ in range(epochs):
        opt.zero_grad()
        torch.nn.functional.binary_cross_entropy_with_logits(model(x).squeeze(1), y).backward()
        opt.step()
    return model


def arbitrate(llm_labels, probs, owner, n, threshold):
    """add/update by the detector; every other Llama label is kept."""
    best = np.zeros(n)
    for p, o in zip(probs, owner, strict=True):
        best[o] = max(best[o], p)
    out = []
    for i, label in enumerate(llm_labels):
        out.append(("update" if best[i] >= threshold else "add") if label in ("add", "update") else label)
    return out


def by_group(test, predicted):
    def group(e):
        t = set(e["tags"])
        if "elliptical" in t:
            return "elliptical-" + ("no_target(disputed)" if "no_target" in t else "update")
        for k in ("replace_style", "forget_talk", "other_person", "question", "generic", "named", "needs_context"):
            if k in t:
                return k
        return ("uncued-" if "uncued" in t else "cued-") + e["label"]

    tally = defaultdict(lambda: [0, 0])
    for e, p in zip(test, predicted, strict=True):
        g = group(e)
        tally[g][1] += 1
        tally[g][0] += p == e["label"]
    return {g: round(c / n, 2) for g, (c, n) in sorted(tally.items())}


def main():
    data = {s: load(s, FOLDER) for s in ("train", "val", "test")}
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    px = {s: pairs(embedder, data[s]) for s in data}
    detector = train_detector(*px["train"][:2])
    with torch.no_grad():
        prob = {s: torch.sigmoid(detector(px[s][0]).squeeze(1)).numpy() for s in ("val", "test")}
    for s in ("val", "test"):
        acc = float(((prob[s] >= 0.5) == px[s][1].numpy().astype(bool)).mean())
        print(f"detector pair accuracy on {s} (unseen fact types): {acc:.3f}")

    llama = {s: json.loads((OUT / f"q1_llama_llama3.1_8b_{DATASET}{'' if s == 'test' else '_val'}.json").read_text())
             for s in ("val", "test")}
    results = {}
    truth = {s: [e["label"] for e in data[s]] for s in ("val", "test")}
    disputed = [i for i, e in enumerate(data["test"]) if "no_target" in e["tags"]]
    keep = [i for i in range(len(data["test"])) if i not in set(disputed)]
    for mode in ("zero_shot", "few_shot_12"):
        grid = {t: score(truth["val"], arbitrate(llama["val"][mode]["predictions"], prob["val"], px["val"][2],
                                                 len(data["val"]), t))["macro_f1"] for t in np.arange(0.1, 0.95, 0.05)}
        best = max(grid, key=grid.get)
        predicted = arbitrate(llama["test"][mode]["predictions"], prob["test"], px["test"][2], len(data["test"]), best)
        plain = llama["test"][mode]["predictions"]
        sub = lambda p: score([truth["test"][i] for i in keep], [p[i] for i in keep])["macro_f1"]  # noqa: E731
        results[mode] = {
            "threshold_chosen_on_val": round(float(best), 2), "val_macro_f1": grid[best],
            "llama_alone": {"test_macro_f1": llama["test"][mode]["macro_f1"], "excluding_disputed": sub(plain),
                            "delete_recall": llama["test"][mode]["recall"]["delete"],
                            "groups": by_group(data["test"], plain)},
            "hybrid": {**score(truth["test"], predicted), "excluding_disputed": sub(predicted),
                       "groups": by_group(data["test"], predicted)},
        }
        r = results[mode]
        print(f"\n{mode}: threshold {r['threshold_chosen_on_val']} (val F1 {r['val_macro_f1']})")
        print(f"  Llama alone  test macro-F1 {r['llama_alone']['test_macro_f1']:.3f}  excl. disputed {r['llama_alone']['excluding_disputed']:.3f}")
        print(f"  Hybrid       test macro-F1 {r['hybrid']['macro_f1']:.3f}  excl. disputed {r['hybrid']['excluding_disputed']:.3f}  delete recall {r['hybrid']['recall']['delete']}")
        print("  groups  llama:", r["llama_alone"]["groups"])
        print("  groups hybrid:", r["hybrid"]["groups"])
    Path(f"experiments/write_path/hybrid_v0_{DATASET}.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
