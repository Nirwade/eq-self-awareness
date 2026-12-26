"""Run EXP-05 once on the frozen pairs. Run from the project root: uv run python experiments/memory/exp05_dups/run.py"""

from __future__ import annotations

import datetime
import json
import platform
import subprocess
from pathlib import Path

import numpy as np

from project_runtime.experiments import (
    cluster_bootstrap_ci,
    final_run,
    sha256_file,
    write_manifest,
)

HERE = Path(__file__).resolve().parent
THRESHOLDS = (0.88, 0.92, 0.96)
NLI_AT_LEAST = 0.7
LIMIT = 0.01


def merged(row: dict, threshold: float, nli: bool) -> bool:
    both = min(row["entail_ab"], row["entail_ba"]) >= NLI_AT_LEAST
    return row["cosine"] >= threshold and (both or not nli)


def rate(rows: list[dict], threshold: float, nli: bool, labels: tuple[str, ...]) -> dict:
    """Share of the pairs with one of `labels` that would be merged, with a family bootstrap interval."""
    chosen = [r for r in rows if r["label"] in labels]
    values = [float(merged(r, threshold, nli)) for r in chosen]
    value, low, high = cluster_bootstrap_ci(values, [r["family"] for r in chosen])
    out = {"value": value, "ci_low": low, "ci_high": high, "n": len(chosen), "count": int(sum(values))}
    if not out["count"]:
        out["upper_bound_rule_of_three"] = 3 / len(chosen)
    return out


def table(rows: list[dict]) -> dict:
    """Every setting on one split."""
    out = {}
    for nli in (True, False):
        for t in THRESHOLDS:
            entry = {
                "wrong_merge": rate(rows, t, nli, ("near", "update")),
                "wrong_merge_near": rate(rows, t, nli, ("near",)),
                "wrong_merge_update": rate(rows, t, nli, ("update",)),
                "duplicates_merged": rate(rows, t, nli, ("duplicate",))}
            entry["wrong_by_kind"] = {k: sum(merged(r, t, nli) for r in rows if r["kind"] == k)
                                      for k in ("value", "meaning", "general", "changed")}
            out[f"{'nli' if nli else 'cosine'}@{t}"] = entry
    return out


def acceptable(entry: dict) -> bool:
    return (entry["wrong_merge_near"]["count"] == 0 and entry["wrong_merge_update"]["value"] <= LIMIT
            and entry["wrong_merge"]["value"] <= LIMIT)


def decide(val: dict, test: dict) -> tuple[float | None, str]:
    """PLAN.md: pick on validation (with NLI), confirm once on test. Returns (threshold, verdict)."""
    for t in THRESHOLDS:
        if acceptable(val[f"nli@{t}"]):
            return t, "keep" if acceptable(test[f"nli@{t}"]) else "reject"
    return None, "reject"


def score(pairs: list[dict]) -> tuple[list[dict], list[dict], int]:
    from eq_eval.pair_signals import NLI_FILE, Nli
    from eq_memory.embedding import FastEmbedEmbedder

    embedder = FastEmbedEmbedder(cache_dir=Path("data/models"))
    a, b = [p["a"] for p in pairs], [p["b"] for p in pairs]
    va, vb = embedder.embed_documents(a), embedder.embed_documents(b)
    nli = Nli()
    ab, ba = nli.probabilities(a, b), nli.probabilities(b, a)
    rows = [{**p, "cosine": float(np.dot(va[i], vb[i])), "entail_ab": float(ab[i, 1]), "entail_ba": float(ba[i, 1])}
            for i, p in enumerate(pairs)]
    val = np.array([v for i, p in enumerate(pairs) if p["split"] == "val" for v in (va[i], vb[i])])
    test = np.array([v for i, p in enumerate(pairs) if p["split"] == "test" for v in (va[i], vb[i])])
    leaks = int(((test @ val.T).max(axis=1) > 0.95).sum())
    onnx = next(Path("data/models/models--nomic-ai--nomic-embed-text-v1.5").rglob("model_quantized.onnx"))
    models = [{"name": embedder.name, "digest": sha256_file(onnx)},
              {"name": "nli-deberta-v3-xsmall", "digest": sha256_file(NLI_FILE)}]
    return rows, models, leaks


def main() -> None:
    manifest = json.loads((HERE / "manifest.json").read_text())
    if manifest["files"][0]["sha256"] != sha256_file(HERE / "pairs.jsonl"):
        raise SystemExit("pairs.jsonl is not the frozen file")

    def run() -> dict:
        pairs = [json.loads(line) for line in (HERE / "pairs.jsonl").read_text().splitlines()]
        rows, models, leaks = score(pairs)
        val = table([r for r in rows if r["split"] == "val"])
        test = table([r for r in rows if r["split"] == "test"])
        threshold, verdict = decide(val, test)
        chosen = test[f"nli@{threshold if threshold else THRESHOLDS[0]}"]
        return {"experiment_id": "EXP-05", "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
                "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                "dataset_manifest_hashes": [manifest["manifest_hash"]], "models": models,
                "library_lock_hash": sha256_file(Path("uv.lock")), "seeds": [0], "prompts": [],
                "hardware": f"{platform.machine()} {platform.system()} {platform.release()}",
                "command": "uv run python experiments/memory/exp05_dups/run.py",
                "metrics": {k: v for k, v in chosen.items() if k != "wrong_by_kind"},
                "wrong_by_kind": chosen["wrong_by_kind"], "decision_rule": "PLAN.md, fixed before the run", "verdict": verdict,
                "threshold": threshold, "validation": val, "test": test, "leak_pairs_above_095": leaks, "rows": rows}

    path = final_run(HERE, "v1", run)
    print(path)

def freeze() -> None:
    write_manifest([HERE / "pairs.jsonl"], HERE / "manifest.json", name="exp05-v1")


if __name__ == "__main__":
    main()
