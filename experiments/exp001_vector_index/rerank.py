"""EXP-001 part 2: TurboVec 4-bit candidates, re-ranked with the original float32 vectors.

Run from this folder:
  uv run --no-project --with numpy --with faiss-cpu --with turbovec --with psutil python rerank.py
"""
import time

import faiss
import numpy as np
import turbovec
from bench import DIM, K, make_data

for n in (100000, 1000000):
    data, q = make_data(n)
    flat = faiss.IndexFlatIP(DIM)
    flat.add(data)
    _, truth = flat.search(q, K)
    tv = turbovec.IdMapIndex(DIM, 4)
    tv.add_with_ids(data, np.arange(n, dtype=np.uint64))
    tv.prepare()
    for cand in (10, 30, 50, 100):
        t = time.perf_counter()
        hits = 0
        for qi in range(len(q)):
            _, ids = tv.search(q[qi:qi + 1], cand)
            ids = ids[0].astype(np.int64)
            top = ids[np.argsort(-(data[ids] @ q[qi]))[:K]]
            hits += len(set(top) & set(truth[qi]))
        ms = (time.perf_counter() - t) / len(q) * 1000
        print(n, "candidates", cand, "recall@10", round(hits / truth.size, 4), "ms/query", round(ms, 2))
