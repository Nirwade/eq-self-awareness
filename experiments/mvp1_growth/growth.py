"""MVP-1 growth check: insert N records, then time lookups. Run from the repo root:
  uv run python experiments/mvp1_growth/growth.py 100000
"""
import itertools
import sys
import tempfile
import time
from pathlib import Path

from eq_memory.model import Actor, Kind, Namespace, SourceType
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore

n = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
with tempfile.TemporaryDirectory() as d:
    store = SqliteMemoryStore.open(Path(d), Namespace("bench"))
    svc = MemoryService(store, clock=itertools.count(1).__next__)
    ids = []
    t = time.perf_counter()
    with store.transaction():
        for i in range(n):
            ids.append(svc.add_memory(f"memory number {i} about a normal day of work and life",
                                      Kind.EPISODIC, SourceType.USER, Actor.HUMAN).memory_id)
    insert_s = time.perf_counter() - t
    size = (Path(d) / "bench" / "personal.db").stat().st_size
    t = time.perf_counter()
    for mid in ids[:: max(1, n // 1000)]:
        svc.get(mid)
    get_ms = (time.perf_counter() - t) / len(ids[:: max(1, n // 1000)]) * 1000
    t = time.perf_counter()
    for mid in ids[:200]:
        svc.recall(mid)
    recall_ms = (time.perf_counter() - t) / 200 * 1000
    print(f"records={n} insert_total_s={insert_s:.1f} file_mb={size/2**20:.1f} "
          f"get_ms={get_ms:.3f} recall_ms={recall_ms:.3f}")
