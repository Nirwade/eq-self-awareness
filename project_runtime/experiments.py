"""Experiment toolkit (file 11): manifests with hashes, cluster bootstrap, result schema, one-shot final run,
and a blind scoring sheet. Control plane only; it never reads personal data."""

from __future__ import annotations

import hashlib
import json
import os
import random
from collections.abc import Callable, Sequence
from pathlib import Path

VERDICTS = {"keep", "reject", "pilot", "inconclusive"}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_manifest(files: Sequence[Path], out: Path, *, name: str, splits: dict[str, str] | None = None) -> dict:
    """Record every dataset file with its SHA-256 and size. `splits` maps file name to train/val/test."""
    entries = []
    for f in sorted(Path(p) for p in files):
        entries.append({"file": f.name, "sha256": sha256_file(f), "bytes": f.stat().st_size, "split": (splits or {}).get(f.name, "")})
    manifest = {"name": name, "files": entries,
                "manifest_hash": hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()}
    Path(out).write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def cluster_bootstrap_ci(values: Sequence[float], clusters: Sequence[object], *, n_boot: int = 2000, seed: int = 0,
                         alpha: float = 0.05, stat: Callable[[list[float]], float] | None = None) -> tuple[float, float, float]:
    """Resample whole clusters (templates, scenarios, personas), not single rows. Returns (point, low, high)."""
    if len(values) != len(clusters) or not values:
        raise ValueError("values and clusters must be non-empty and the same length")
    stat = stat or (lambda xs: sum(xs) / len(xs))
    groups: dict[object, list[float]] = {}
    for v, c in zip(values, clusters, strict=True):
        groups.setdefault(c, []).append(v)
    keys = list(groups)
    rng = random.Random(seed)
    stats = []
    for _ in range(n_boot):
        sample: list[float] = []
        for _k in keys:
            sample.extend(groups[rng.choice(keys)])
        stats.append(stat(sample))
    stats.sort()
    lo = stats[int((alpha / 2) * n_boot)]
    hi = stats[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return stat(list(values)), lo, hi


REQUIRED = ("experiment_id", "date", "git_commit", "dataset_manifest_hashes", "models", "library_lock_hash", "seeds",
            "prompts", "hardware", "command", "metrics", "decision_rule", "verdict")


def validate_result(result: dict) -> list[str]:
    errs = [f"missing {k}" for k in REQUIRED if k not in result]
    if errs:
        return errs
    if result["verdict"] not in VERDICTS:
        errs.append(f"verdict must be one of {sorted(VERDICTS)}")
    for m in result["models"]:
        if not (m.get("name") and m.get("digest")):
            errs.append("every model needs a name and a digest")
    if not result["metrics"]:
        errs.append("at least one metric is required")
    for name, met in result["metrics"].items():
        for k in ("value", "ci_low", "ci_high", "n"):
            if k not in met:
                errs.append(f"metric {name}: missing {k}")
        if all(k in met for k in ("value", "ci_low", "ci_high")) and not met["ci_low"] <= met["value"] <= met["ci_high"]:
            errs.append(f"metric {name}: value outside its interval")
    if not result["dataset_manifest_hashes"]:
        errs.append("a dataset manifest hash is required")
    return errs


def final_run(result_dir: Path, dataset_version: str, run: Callable[[], dict], *, exploratory: bool = False) -> Path:
    """Run the experiment once on a dataset version. A second final run on the same version is refused; an
    exploratory run is stored under a separate name and cannot trigger a keep or reject decision."""
    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    final_path = result_dir / f"result-{dataset_version}.json"
    if not exploratory and final_path.exists():
        raise FileExistsError(f"a final run already exists for dataset {dataset_version}; build a new dataset version, or mark the run exploratory")
    result = run()
    errs = validate_result(result)
    if errs:
        raise ValueError("result is not valid: " + "; ".join(errs))
    if exploratory:
        n = len(list(result_dir.glob(f"exploratory-{dataset_version}-*.json"))) + 1
        path = result_dir / f"exploratory-{dataset_version}-{n}.json"
        result = {**result, "verdict": "inconclusive", "exploratory": True}
    else:
        path = final_path
    path.write_text(json.dumps(result, indent=1) + "\n")
    os.chmod(path, 0o444)
    return path


def blind_sheet(items: list[dict], conditions: Sequence[str], *, seed: int = 0) -> tuple[list[dict], dict]:
    """Hide condition names and randomise order. items: [{id, prompt, answers: {condition: text}}].
    Returns (sheet rows for scorers, key mapping row id -> condition). Keep the key away from the scorers."""
    rng = random.Random(seed)
    rows, key = [], {}
    for it in items:
        order = list(conditions)
        rng.shuffle(order)
        for i, c in enumerate(order):
            rid = f"{it['id']}-{chr(65 + i)}"
            rows.append({"row": rid, "scenario": it["id"], "prompt": it.get("prompt", ""), "answer": it["answers"][c]})
            key[rid] = c
    rng.shuffle(rows)
    return rows, key
