"""Additions asked for by review. Computed from the saved predictions and the files; the result is not changed.

Run: uv run --group quantum python experiments/write_path/exp04_fresh/supplement.py
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["experiments/quantum", "experiments/write_path", str(HERE)]
from run import BOOTSTRAPS, extra

from eq_eval.action_metrics import load, score


def intervals(examples, predicted, seed=0):
    clusters = defaultdict(list)
    for e, p in zip(examples, predicted, strict=True):
        clusters[e["template_id"]].append((e["label"], p))
    keys = sorted(clusters)
    rng = np.random.default_rng(seed)
    values = defaultdict(list)
    for _ in range(BOOTSTRAPS):
        rows = [r for k in rng.choice(len(keys), len(keys)) for r in clusters[keys[k]]]
        truth, got = [t for t, _ in rows], [p for _, p in rows]
        for name, v in {**{f"recall_{k}": x for k, x in score(truth, got)["recall"].items()},
                        **extra(truth, got)}.items():
            values[name].append(v)
    return {name: [round(float(np.percentile(v, q)), 4) for q in (2.5, 97.5)] for name, v in values.items()}


def main():
    from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

    examples = [json.loads(x) for x in (HERE / "dataset_v3.jsonl").read_text(encoding="utf-8").splitlines()]
    result = json.loads((HERE / "result-v3.json").read_text(encoding="utf-8"))
    val = sorted({e["text"] for e in load("val", Path("scenarios/synthetic/actions_v2_1"))})
    texts = sorted({e["text"] for e in examples})
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    sims = np.asarray(embedder.embed_documents(texts)) @ np.asarray(embedder.embed_documents(val)).T
    files = sorted(Path("data/models").glob("models--*nomic*/snapshots/*/onnx/*.onnx")) + sorted(
        Path("data/models").glob("models--Xenova--ms-marco*/snapshots/*/onnx/*.onnx"))
    out = {
        "hardware": {"machine": platform.machine(), "system": platform.platform(),
                     "chip": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                            text=True, check=True).stdout.strip()},
        "model_file_sha256": {f.parts[2]: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        "leakage_against_v2_1_validation": {"threshold": 0.95, "exact_matches": len(set(texts) & set(val)),
                                            "flagged": int((sims.max(1) > 0.95).sum())},
        "ci95": {name: intervals(examples, p) for name, p in result["predictions"].items()},
    }
    (HERE / "supplement.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("hardware", "leakage_against_v2_1_validation")}, indent=1))
    print(out["ci95"]["C2"], sorted(out["model_file_sha256"]))


if __name__ == "__main__":
    main()
