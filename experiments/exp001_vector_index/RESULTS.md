# EXP-001: vector index for the memory system (FAISS vs TurboVec)

Date: 2026-10-15. Machine: Apple M5, 10 cores, 16 GB. Python 3.12. faiss-cpu 1.15.1 (MIT), turbovec 1.1.2 (MIT).
Scripts: `bench.py` (sizes as arguments) and `rerank.py`. Both were run; the numbers below are their output.

## Setup and limits (read first)

- Data is synthetic: unit vectors, 384 dimensions, clustered with heavy noise. It is not real text embeddings. Recall on real embeddings must be re-checked in MVP-2 before this decision is final.
- Ground truth is exact inner-product search (FAISS Flat). Recall@10 is the share of the exact top 10 that an index also returns.
- 200 queries, one at a time (one chat turn). Latency is the median per query.
- "Size" is the serialized index size, used as the memory figure. Process RSS was measured too but was unreliable (it went negative), so it is not used.
- IVF-PQ and HNSW were run with one fixed setting each, not tuned. IVF-PQ recall is low here partly because the data is noisy; do not read it as FAISS's best.

## Results (recall@10, median ms per query, size in MB)

| Index | 10k | 100k | 1M |
|---|---|---|---|
| FAISS Flat (exact, float32) | 1.00, 0.36 ms, 15 MB | 1.00, 2.5 ms, 147 MB | 1.00, 21.6 ms, 1465 MB |
| FAISS HNSW M32 | 1.00, 0.11 ms, 17 MB | 1.00, 0.38 ms, 172 MB | 0.977, 0.59 ms, 1724 MB (build 321 s) |
| FAISS SQ8 (8-bit) | 0.99, 0.89 ms, 3.7 MB | 0.99, 8.6 ms, 37 MB | 0.99, 82.9 ms, 366 MB |
| FAISS IVF-PQ (48 B/vec) | 0.54, 0.10 ms, 1.5 MB | 0.51, 0.14 ms, 7.6 MB | 0.30, 0.29 ms, 60 MB |
| TurboVec 4-bit | 0.90, 0.13 ms, 2.4 MB | 0.89, 0.13 ms, 20 MB | 0.90, 1.2 ms, 195 MB (build 0.9 s) |
| TurboVec 2-bit | 0.70, 0.06 ms, 1.3 MB | 0.69, 0.20 ms, 10.5 MB | 0.68, 1.1 ms, 103 MB |

Calibration (TurboVec's optional step) changed recall by less than 0.01 on this data.

## TurboVec 4-bit plus re-rank with the original vectors

Take N candidates from TurboVec, then score them against the stored float32 vectors and keep the top 10.

| Vectors | Candidates | Recall@10 | ms per query |
|---|---|---|---|
| 100k | 10 | 0.89 | 0.21 |
| 100k | 30 | 1.00 | 0.24 |
| 1M | 10 | 0.90 | 1.25 |
| 1M | 30 | 1.00 | 1.53 |
| 1M | 50 | 1.00 | 1.99 |

## Operations (100k and 1M vectors)

| Operation | TurboVec | FAISS Flat |
|---|---|---|
| Search limited to 10% allowed IDs | 0.45 ms (100k), 6.3 ms (1M) | 1.6 ms (100k), 32 ms (1M) |
| Remove 1000 vectors by ID | 0.6 ms (100k), 1.1 ms (1M) | 11.7 ms (100k) |
| Add 1000 vectors | 0.9 ms (100k), 1.4 ms (1M) | not measured |
| Save after a small change | 4.6 ms for 10 new vectors (incremental sync) | whole index is rewritten |
| Delete in HNSW | not applicable | not supported |

## What this shows

1. Exact FAISS search is fast enough up to about 1M vectors per user (22 ms) but needs 1.5 GB of RAM there.
2. FAISS HNSW is fastest at high recall, but needs the most memory, took 5 minutes to build at 1M, and cannot delete vectors. Deleting is required by D-044 (beliefs must weaken when evidence is removed).
3. TurboVec 4-bit is about 7.5 times smaller than float32 and about 18 times faster than exact search at 1M. Alone it misses about 1 in 10 of the true top 10. With re-ranking over 30 candidates, recall was 1.00 on this data at 1.5 ms.
4. TurboVec has the operations our rules need built in: remove by ID, search limited to allowed IDs, incremental durable saving.

## Not tested

Real embeddings; more than one thread; concurrent writers; query-time memory under load; how TurboVec behaves after heavy add and remove churn; TurboVec's long-term maintenance (it is a small, unofficial project).
