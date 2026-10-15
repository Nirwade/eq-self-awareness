"""Benchmark FAISS and TurboVec on synthetic clustered unit vectors.

Ground truth is exact inner-product search (FAISS IndexFlatIP). Recall@10 is
the share of the exact top 10 that an index also returns.
"""
import gc
import json
import os
import sys
import tempfile
import time

import faiss
import numpy as np
import psutil
import turbovec

DIM = 384
K = 10
NQ = 200
proc = psutil.Process()


def rss_mb():
    gc.collect()
    return proc.memory_info().rss / 2**20


def make_data(n, seed=0):
    rng = np.random.default_rng(seed)
    n_clusters = max(50, n // 100)
    centers = rng.standard_normal((n_clusters, DIM)).astype("float32")
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)

    def draw(m):
        c = rng.integers(0, n_clusters, m)
        x = centers[c] + 0.35 * rng.standard_normal((m, DIM)).astype("float32") / np.sqrt(DIM) * 4
        x /= np.linalg.norm(x, axis=1, keepdims=True)
        return x.astype("float32")

    return draw(n), draw(NQ)


def recall(found, truth):
    hit = sum(len(set(f) & set(t)) for f, t in zip(found, truth))
    return hit / truth.size


def timed_queries(search, queries):
    # single-query latency (what a chat turn would do)
    lat = []
    for q in queries:
        t = time.perf_counter()
        search(q[None, :])
        lat.append((time.perf_counter() - t) * 1000)
    return float(np.median(lat)), float(np.percentile(lat, 95))


keep = []


def run(n):
    data, queries = make_data(n)
    ids = np.arange(n, dtype=np.uint64)
    out = []

    flat = faiss.IndexFlatIP(DIM)
    flat.add(data)
    _, truth = flat.search(queries, K)

    def record(name, build, search, size_bytes, base_rss, note=""):
        t0 = time.perf_counter()
        idx = build()
        build_s = time.perf_counter() - t0
        mem = rss_mb() - base_rss
        _, found = search(idx, queries)
        med, p95 = timed_queries(lambda q: search(idx, q), queries)
        out.append(dict(n=n, index=name, build_s=round(build_s, 2),
                        rss_mb=round(mem, 1), disk_mb=round(size_bytes(idx) / 2**20, 1),
                        recall10=round(recall(found, truth), 4),
                        p50_ms=round(med, 3), p95_ms=round(p95, 3), note=note))
        del idx
        gc.collect()

    def faiss_size(idx):
        return len(faiss.serialize_index(idx))

    def tv_size(idx):
        return len(idx.to_bytes())

    base = rss_mb()
    record("faiss Flat (exact, float32)", lambda: flat, lambda i, q: i.search(q, K),
           faiss_size, base - n * DIM * 4 / 2**20 * 0)  # flat already built; RSS shown is incremental ~0
    base = rss_mb()

    def hnsw():
        i = faiss.IndexHNSWFlat(DIM, 32, faiss.METRIC_INNER_PRODUCT)
        i.hnsw.efConstruction = 100
        i.add(data)
        i.hnsw.efSearch = 64
        return i

    record("faiss HNSW M32 (float32)", hnsw, lambda i, q: i.search(q, K), faiss_size, base)
    base = rss_mb()

    def sq8():
        i = faiss.IndexScalarQuantizer(DIM, faiss.ScalarQuantizer.QT_8bit, faiss.METRIC_INNER_PRODUCT)
        i.train(data[: min(n, 20000)])
        i.add(data)
        return i

    record("faiss SQ8 flat (8-bit)", sq8, lambda i, q: i.search(q, K), faiss_size, base)
    base = rss_mb()

    if n >= 10000:
        def ivfpq():
            nlist = int(4 * np.sqrt(n))
            q = faiss.IndexFlatIP(DIM)
            i = faiss.IndexIVFPQ(q, DIM, nlist, 48, 8, faiss.METRIC_INNER_PRODUCT)
            i.train(data[: min(n, 100000)])
            i.add(data)
            i.nprobe = 16
            keep.append(q)
            return i

        record("faiss IVF-PQ m48 (~48B/vec)", ivfpq, lambda i, q: i.search(q, K), faiss_size, base)
        base = rss_mb()

    for bits in (4, 2):
        for calibrate in (False, True):
            def tv(bits=bits, calibrate=calibrate):
                i = turbovec.IdMapIndex(DIM, bits)
                if calibrate:
                    rng = np.random.default_rng(1)
                    i.calibrate(data[rng.choice(n, min(n, 1024), replace=False)])
                i.add_with_ids(data, ids)
                i.prepare()
                return i

            def tv_search(i, q):
                s, r = i.search(q, K)
                return s, r.astype(np.int64)

            record(f"turbovec {bits}-bit" + (" calibrated" if calibrate else ""),
                   tv, tv_search, tv_size, base)
            base = rss_mb()

    return out, data, queries


def extras(n):
    """Filtered search and deletion for the mid-size index."""
    data, queries = make_data(n)
    ids = np.arange(n, dtype=np.uint64)
    rng = np.random.default_rng(2)
    allowed = rng.choice(n, n // 10, replace=False).astype(np.uint64)
    res = {}

    tv = turbovec.IdMapIndex(DIM, 4)
    tv.add_with_ids(data, ids)
    tv.prepare()
    t = time.perf_counter()
    for q in queries[:100]:
        tv.search(q[None, :], K, allowlist=allowed)
    res["turbovec_filtered_p50_ms_10pct"] = round((time.perf_counter() - t) * 10, 3)
    t = time.perf_counter()
    for i in range(1000):
        tv.remove(int(i))
    res["turbovec_remove_1000_ms"] = round((time.perf_counter() - t) * 1000, 2)
    t = time.perf_counter()
    tv.add_with_ids(data[:1000], np.arange(n, n + 1000, dtype=np.uint64))
    res["turbovec_add_1000_ms"] = round((time.perf_counter() - t) * 1000, 2)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "x.tvim")
        t = time.perf_counter()
        tv.sync(p)
        res["turbovec_first_sync_ms"] = round((time.perf_counter() - t) * 1000, 1)
        tv.add_with_ids(data[:10], np.arange(n + 1000, n + 1010, dtype=np.uint64))
        t = time.perf_counter()
        tv.sync(p)
        res["turbovec_incremental_sync_10_ms"] = round((time.perf_counter() - t) * 1000, 1)

    fl = faiss.IndexIDMap2(faiss.IndexFlatIP(DIM))
    fl.add_with_ids(data, ids.astype(np.int64))
    sel = faiss.IDSelectorBatch(allowed.astype(np.int64))
    params = faiss.SearchParametersIVF() if False else faiss.SearchParameters()
    params.sel = sel
    t = time.perf_counter()
    for q in queries[:100]:
        fl.search(q[None, :], K, params=params)
    res["faiss_flat_filtered_p50_ms_10pct"] = round((time.perf_counter() - t) * 10, 3)
    t = time.perf_counter()
    fl.remove_ids(np.arange(1000, dtype=np.int64))
    res["faiss_flat_remove_1000_ms"] = round((time.perf_counter() - t) * 1000, 2)
    return res


if __name__ == "__main__":
    sizes = [int(s) for s in sys.argv[1:]] or [10000]
    allrows = []
    for n in sizes:
        rows, _, _ = run(n)
        allrows += rows
        for r in rows:
            print(json.dumps(r), flush=True)
    print("EXTRAS", json.dumps(extras(sizes[min(1, len(sizes) - 1)])), flush=True)
