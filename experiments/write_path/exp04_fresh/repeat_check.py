"""Run-to-run variance (protocol section 4): predict a fixed 10% sample three times. Never changes the result.

Run: uv run --group quantum python experiments/write_path/exp04_fresh/repeat_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["experiments/quantum", "experiments/write_path", str(HERE)]
from c2 import predict


def main():
    from q1_baselines import embed_all
    from signals_v1 import signals

    from eq_eval.pair_signals import Nli, Reranker
    from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

    everything = [json.loads(x) for x in (HERE / "dataset_v3.jsonl").read_text(encoding="utf-8").splitlines()]
    sample = everything[::10]
    saved = json.loads((HERE / "result-v3.json").read_text(encoding="utf-8"))["predictions"]["C2"][::10]
    model = dict(np.load(HERE / "c2_model.npz"))
    differing = []
    for _ in range(3):
        msgs, top, cos, has = embed_all(FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")), sample)
        full = np.hstack([msgs, top, msgs * top, cos[:, None], has[:, None]]).astype(np.float32)
        again = predict(model, full, signals(sample, FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models")),
                                             Reranker(), Nli()))["C2"]
        differing.append(sum(a != b for a, b in zip(again, saved, strict=True)))
    (HERE / "repeat_check.json").write_text(json.dumps({"sample": len(sample), "differing_per_run": differing}) + "\n",
                                            encoding="utf-8")
    print(len(sample), differing)


if __name__ == "__main__":
    main()
