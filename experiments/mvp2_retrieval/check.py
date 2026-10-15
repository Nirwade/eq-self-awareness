"""MVP-2 acceptance checks 1 and 2, with real embeddings. Run from the repo root:
  uv run python experiments/mvp2_retrieval/check.py
Part A: the 200-memory test set, real model, TurboVec vs exact.
Part B: the same real vectors expanded to 100k with noise, through the full
        search path (SQLite store, TurboVec, re-rank), timing and memory.
"""
import itertools
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import psutil

sys.path.insert(0, "tests")
from memory_eval_set import build  # noqa: E402

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder  # noqa: E402
from eq_memory.model import Actor, Kind, Namespace, SourceType  # noqa: E402
from eq_memory.retrieval import MemorySearch  # noqa: E402
from eq_memory.service import MemoryService  # noqa: E402
from eq_memory.sqlite_store import SqliteMemoryStore  # noqa: E402


class Precomputed:
    """Embedder that answers from tables built with the real model."""

    def __init__(self, real, queries):
        self.name, self.version, self.dim = real.name, real.version, real.dim
        self._q = queries

    def embed_query(self, text):
        return self._q[text]

    def embed_documents(self, texts):
        raise RuntimeError("not used")


real = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
memories, questions = build()
docs = real.embed_documents(memories)
qtexts = [q for q, _ in questions]
qvecs = {q: real.embed_query(q) for q in qtexts}
truth = [t for _, t in questions]
emb = Precomputed(real, qvecs)


def load(base: Path, vectors: np.ndarray, texts: list[str]) -> None:
    store = SqliteMemoryStore.open(base, Namespace("check"))
    svc = MemoryService(store, clock=itertools.count(1).__next__)
    with store.transaction():
        for text, vec in zip(texts, vectors, strict=True):
            rec = svc.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
            store.put_embedding(rec.slot_id, vec, real.name, real.version)
    store.close()


# ---- Part A ----
with tempfile.TemporaryDirectory() as d:
    load(Path(d), docs, memories)
    out = {}
    for backend in ("exact", "turbovec"):
        s = MemorySearch.open(Path(d), Namespace("check"), emb, backend)
        res = [[h.record.slot_id - 1 for h in s.search(q, 10)] for q in qtexts]
        out[backend] = res
        s.close()
    agree = np.mean([len(set(a) & set(b)) / 10 for a, b in zip(out["exact"], out["turbovec"], strict=True)])
    hit = np.mean([t in r for t, r in zip(truth, out["turbovec"], strict=True)])
    print(f"A: 200 real memories: turbovec vs exact recall@10 = {agree:.3f}; "
          f"right answer in top 10 = {hit:.2f}")

# ---- Part B ----
N = 100_000
rng = np.random.default_rng(0)
base = docs[rng.integers(0, len(docs), N)]
big = base + 0.35 * rng.standard_normal(base.shape).astype("float32") / np.sqrt(docs.shape[1]) * 4
big /= np.linalg.norm(big, axis=1, keepdims=True)
big = big.astype("float32")
texts = [f"synthetic memory {i}" for i in range(N)]
with tempfile.TemporaryDirectory() as d:
    t = time.perf_counter()
    load(Path(d), big, texts)
    print(f"B: loaded {N} records + vectors in {time.perf_counter() - t:.1f}s")
    rss0 = psutil.Process().memory_info().rss
    t = time.perf_counter()
    s = MemorySearch.open(Path(d), Namespace("check"), emb, "turbovec")
    print(f"B: opened and built the index in {time.perf_counter() - t:.1f}s")
    rss1 = psutil.Process().memory_info().rss
    ex = MemorySearch.open(Path(d), Namespace("check"), emb, "exact")
    exact_top = [{h.record.slot_id for h in ex.search(q, 10)} for q in qtexts]
    elat = []
    for q in qtexts:
        t = time.perf_counter()
        ex.search(q, 10)
        elat.append((time.perf_counter() - t) * 1000)
    print(f"B: exact search p50 {np.median(elat):.2f} ms")
    for rerank in (30, 50, 100):
        s.index._rerank = rerank
        got, lat = [], []
        for q in qtexts:
            t = time.perf_counter()
            r = s.search(q, 10)
            lat.append((time.perf_counter() - t) * 1000)
            got.append({h.record.slot_id for h in r})
        recall = np.mean([len(a & b) / 10 for a, b in zip(exact_top, got, strict=True)])
        print(f"B: rerank {rerank}: recall@10 vs exact = {recall:.3f}; "
              f"p50 {np.median(lat):.2f} ms, p95 {np.percentile(lat, 95):.2f} ms")
    idx_file = Path(d) / "check" / "personal.tvim"
    print(f"B: turbovec index file {idx_file.stat().st_size / 2**20:.1f} MB; "
          f"float32 vectors would be {N * docs.shape[1] * 4 / 2**20:.0f} MB; "
          f"process RSS grew {(rss1 - rss0) / 2**20:.0f} MB while opening")
