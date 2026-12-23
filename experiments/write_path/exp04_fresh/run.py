"""The one run of EXP-04. Refuses to run twice or on files that changed after freezing.

Run: uv run --group quantum python experiments/write_path/exp04_fresh/run.py
"""

from __future__ import annotations

import datetime
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["experiments/quantum", "experiments/write_path", str(HERE)]
from c2 import predict

from eq_eval.action_metrics import load, score

RESULT = HERE / "result-v3.json"
BOOTSTRAPS = 2000


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extra(truth, predicted):
    """Delete precision, false-delete rate and lost-update rate."""
    pairs = list(zip(truth, predicted, strict=True))
    called = sum(p == "delete" for _, p in pairs)
    right = sum(t == p == "delete" for t, p in pairs)
    others = [p for t, p in pairs if t != "delete"]
    updates = [p for t, p in pairs if t == "update"]
    return {"delete_precision": round(right / called, 4) if called else 0.0,
            "false_delete_rate": round(sum(p == "delete" for p in others) / len(others), 4) if others else 0.0,
            "lost_update_rate": round(sum(p in ("delete", "none") for p in updates) / len(updates), 4) if updates else 0.0}


def summary(examples, predicted):
    truth = [e["label"] for e in examples]
    out = {**score(truth, predicted), **extra(truth, predicted)}
    for name, key in (("by_group", group), ("by_fact_type", lambda e: e["fact_key"])):
        tally = defaultdict(lambda: [0, 0])
        for e, p in zip(examples, predicted, strict=True):
            tally[key(e)][0] += p == e["label"]
            tally[key(e)][1] += 1
        out[name] = {k: {"accuracy": round(c / n, 3), "n": n} for k, (c, n) in sorted(tally.items())}
    return out


def group(e):
    for tag in ("elliptical", "replace_style", "forget_talk", "other_person", "question", "generic", "named",
                "needs_context", "uncued"):
        if tag in e["tags"]:
            return f"{tag}:{e['label']}"
    return f"cued:{e['label']}"


def intervals(examples, predicted, seed=0):
    """95% intervals, resampling whole templates."""
    clusters = defaultdict(list)
    for e, p in zip(examples, predicted, strict=True):
        clusters[e["template_id"]].append((e["label"], p))
    keys = sorted(clusters)
    rng = np.random.default_rng(seed)
    f1, dr = [], []
    for _ in range(BOOTSTRAPS):
        rows = [r for k in rng.choice(len(keys), len(keys)) for r in clusters[keys[k]]]
        s = score([t for t, _ in rows], [p for _, p in rows])
        f1.append(s["macro_f1"]), dr.append(s["recall"]["delete"])
    return {name: [round(float(np.percentile(v, q)), 4) for q in (2.5, 97.5)]
            for name, v in (("macro_f1", f1), ("delete_recall", dr))}


def passed(metrics) -> bool:
    return metrics["macro_f1"] >= 0.80 and metrics["recall"]["delete"] >= 0.98


def leakage(examples, embedder):
    train = sorted({e["text"] for e in load("train", Path("scenarios/synthetic/actions_v2_1"))})
    texts = sorted({e["text"] for e in examples})
    sims = np.asarray(embedder.embed_documents(texts)) @ np.asarray(embedder.embed_documents(train)).T
    flagged = [{"v3": texts[i], "train": train[int(sims[i].argmax())], "cosine": round(float(sims[i].max()), 4)}
               for i in range(len(texts)) if sims[i].max() > 0.95]
    return {"threshold": 0.95, "distinct_texts": len(texts), "exact_matches": len(set(texts) & set(train)),
            "flagged": len(flagged), "items": flagged}


def main():
    if RESULT.exists():
        raise SystemExit("result-v3.json exists: EXP-04 runs once on dataset v3")
    frozen = json.loads((HERE / "frozen.json").read_text(encoding="utf-8"))
    changed = [f for f, h in frozen["files"].items() if sha(HERE / f) != h]
    if changed:
        raise SystemExit(f"changed since freezing: {changed}")

    from q1_baselines import embed_all
    from signals_v1 import signals

    from eq_eval.pair_signals import NLI_FILE, RERANK_MODEL, Nli, Reranker
    from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

    examples = [json.loads(x) for x in (HERE / "dataset_v3.jsonl").read_text(encoding="utf-8").splitlines()]
    model = dict(np.load(HERE / "c2_model.npz"))
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    msgs, top, cos, has = embed_all(embedder, examples)
    full = np.hstack([msgs, top, msgs * top, cos[:, None], has[:, None]]).astype(np.float32)
    predictions = predict(model, full, signals(examples, embedder, Reranker(), Nli()))
    metrics = {name: summary(examples, p) for name, p in predictions.items()}
    for name, p in predictions.items():
        metrics[name]["ci95"] = intervals(examples, p)
    verdict = "pass" if passed(metrics["C2"]) else "fail"
    chosen = "C2" if verdict == "pass" else next(
        (n for n in ("B4", "B4 + signals", "C2") if metrics[n]["recall"]["delete"] >= 0.98), None)
    git = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    result = {
        "experiment": "EXP-04", "date": datetime.datetime.now(tz=datetime.UTC).date().isoformat(), "git_commit": git,
        "command": "uv run --group quantum python experiments/write_path/exp04_fresh/run.py",
        "frozen": frozen["files"], "uv_lock": sha(Path("uv.lock")), "seed": 0,
        "models": {"embedding": DEFAULT_MODEL, "reranker": RERANK_MODEL, "nli_file_sha256": sha(NLI_FILE)},
        "items": len(examples), "templates": len({e["template_id"] for e in examples}),
        "decision_rule": "C2 macro-F1 >= 0.80 and delete recall >= 0.98",
        "verdict": verdict, "classifier_to_use": chosen,
        "metrics": metrics, "leakage": leakage(examples, embedder),
        "predictions": predictions,
    }
    with RESULT.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=1)
    for name, m in metrics.items():
        print(f"{name:14s} macro-F1 {m['macro_f1']} {m['ci95']['macro_f1']}  delete recall {m['recall']['delete']} "
              f"{m['ci95']['delete_recall']}  false-delete {m['false_delete_rate']} lost-update {m['lost_update_rate']}")
    print("verdict:", verdict, "| classifier to use:", chosen, "| leakage flagged:", result["leakage"]["flagged"])


if __name__ == "__main__":
    main()
