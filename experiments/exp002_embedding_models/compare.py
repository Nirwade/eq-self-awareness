"""EXP-002: compare embedding models on the synthetic memory test set.
Run from the repo root:  uv run python experiments/exp002_embedding_models/compare.py
Model files are cached in data/models (git-ignored).
"""
import json
import sys
import time

import numpy as np
from fastembed import TextEmbedding

sys.path.insert(0, "tests")
from memory_eval_set import build  # noqa: E402

MODELS = [
    "BAAI/bge-small-en-v1.5",
    "BAAI/bge-base-en-v1.5",
    "nomic-ai/nomic-embed-text-v1.5-Q",
    "sentence-transformers/all-MiniLM-L6-v2",
    "snowflake/snowflake-arctic-embed-s",
    "minishlab/potion-retrieval-32M",
]
memories, questions = build()
texts = [q for q, _ in questions]
truth = np.array([t for _, t in questions])

for name in MODELS:
    try:
        t0 = time.perf_counter()
        model = TextEmbedding(model_name=name, cache_dir="data/models")
        load_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        docs = np.array(list(model.passage_embed(memories)), dtype="float32")
        doc_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        qs = np.array([next(iter(model.query_embed(t))) for t in texts], dtype="float32")
        q_ms = (time.perf_counter() - t0) / len(texts) * 1000
        docs /= np.linalg.norm(docs, axis=1, keepdims=True)
        qs /= np.linalg.norm(qs, axis=1, keepdims=True)
        order = np.argsort(-(qs @ docs.T), axis=1)
        rank = np.array([int(np.where(order[i] == truth[i])[0][0]) + 1 for i in range(len(truth))])
        print(json.dumps({
            "model": name, "dim": int(docs.shape[1]),
            "top1": round(float((rank == 1).mean()), 3),
            "recall@3": round(float((rank <= 3).mean()), 3),
            "recall@10": round(float((rank <= 10).mean()), 3),
            "mrr": round(float((1 / rank).mean()), 3),
            "embed_200_docs_s": round(doc_s, 2), "query_ms": round(q_ms, 1),
            "load_s": round(load_s, 1),
        }), flush=True)
    except Exception as e:  # report and continue
        print(json.dumps({"model": name, "error": f"{type(e).__name__}: {e}"[:200]}), flush=True)
