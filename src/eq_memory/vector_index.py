"""Vector search. Two interchangeable backends behind one interface (D-054, D-059).

- `TurboVecIndex`: 4-bit compressed index. It finds candidates, which are then
  re-ranked against the original vectors for exact scores. Default.
- `ExactIndex`: plain NumPy exact search. Reference for tests and fallback.

Both are keyed by the integer `slot_id` of a memory. Neither is the only copy
of a vector: the originals live in the record store, and an index can always
be rebuilt from them.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Iterable, Sequence
from pathlib import Path
from typing import Protocol

import numpy as np

# Callable that returns the original vectors for some slot IDs, shape (n, dim).
VectorSource = Callable[[Sequence[int]], np.ndarray]


class VectorIndex(Protocol):
    dim: int

    def __len__(self) -> int: ...

    def add(self, slot_ids: Sequence[int], vectors: np.ndarray) -> None: ...

    def remove(self, slot_id: int) -> bool: ...

    def search(
        self, query: np.ndarray, k: int, allowed: Collection[int] | None = None
    ) -> list[tuple[int, float]]:
        """Top-k (slot_id, score), best first. `allowed` limits the search."""
        ...

    def save(self) -> None:
        """Persist if this backend persists; otherwise do nothing."""
        ...


class ExactIndex:
    """Exact inner-product search over unit vectors held in memory."""

    persistent = False

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self._ids = np.empty(0, dtype=np.int64)
        self._matrix = np.empty((0, dim), dtype=np.float32)
        self._row: dict[int, int] = {}

    def __len__(self) -> int:
        return len(self._row)

    def add(self, slot_ids: Sequence[int], vectors: np.ndarray) -> None:
        vectors = np.asarray(vectors, dtype=np.float32).reshape(-1, self.dim)
        if len(slot_ids) != len(vectors):
            raise ValueError("slot_ids and vectors differ in length")
        for slot_id in slot_ids:
            if slot_id in self._row:
                raise ValueError(f"slot {slot_id} already in the index")
        start = len(self._row)
        end = start + len(slot_ids)
        if end > len(self._matrix):
            capacity = max(end, 2 * len(self._matrix), 1024)
            matrix = np.empty((capacity, self.dim), dtype=np.float32)
            matrix[:start] = self._matrix[:start]
            ids = np.empty(capacity, dtype=np.int64)
            ids[:start] = self._ids[:start]
            self._matrix, self._ids = matrix, ids
        self._matrix[start:end] = vectors
        self._ids[start:end] = slot_ids
        for offset, slot_id in enumerate(slot_ids):
            self._row[int(slot_id)] = start + offset

    def remove(self, slot_id: int) -> bool:
        row = self._row.pop(slot_id, None)
        if row is None:
            return False
        last = len(self._row)  # row index of the final element before removal
        if row != last:
            self._matrix[row] = self._matrix[last]
            moved = int(self._ids[last])
            self._ids[row] = moved
            self._row[moved] = row
        return True

    def search(
        self, query: np.ndarray, k: int, allowed: Collection[int] | None = None
    ) -> list[tuple[int, float]]:
        n = len(self._row)
        if n == 0 or k <= 0:
            return []
        scores = self._matrix[:n] @ np.asarray(query, dtype=np.float32)
        ids = self._ids[:n]
        if allowed is not None:
            keep = np.isin(ids, np.fromiter(allowed, dtype=np.int64, count=len(allowed)))
            scores, ids = scores[keep], ids[keep]
            if len(ids) == 0:
                return []
        k = min(k, len(ids))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top], kind="stable")]
        return [(int(ids[i]), float(scores[i])) for i in top]

    def save(self) -> None:
        return None


class TurboVecIndex:
    """TurboVec 4-bit candidates, re-ranked with the original vectors."""

    persistent = True

    def __init__(
        self,
        dim: int,
        vector_source: VectorSource,
        path: Path | None = None,
        rerank: int = 100,
        bit_width: int = 4,
    ) -> None:
        import turbovec

        self.dim = dim
        self._source = vector_source
        self._path = path
        self._rerank = rerank
        self._index = turbovec.IdMapIndex(dim, bit_width)
        self._ids: set[int] = set()

    @classmethod
    def load(
        cls,
        path: Path,
        dim: int,
        vector_source: VectorSource,
        known_ids: Iterable[int],
        rerank: int = 100,
    ) -> TurboVecIndex:
        import turbovec

        index = cls(dim, vector_source, path, rerank)
        index._index = turbovec.IdMapIndex.load(str(path))
        index._ids = set(known_ids)
        return index

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, slot_ids: Sequence[int], vectors: np.ndarray) -> None:
        vectors = np.ascontiguousarray(vectors, dtype=np.float32).reshape(-1, self.dim)
        ids = np.asarray(slot_ids, dtype=np.uint64)
        if len(ids) != len(vectors):
            raise ValueError("slot_ids and vectors differ in length")
        self._index.add_with_ids(vectors, ids)
        self._ids.update(int(i) for i in slot_ids)

    def remove(self, slot_id: int) -> bool:
        removed = bool(self._index.remove(slot_id))
        self._ids.discard(slot_id)
        return removed

    def search(
        self, query: np.ndarray, k: int, allowed: Collection[int] | None = None
    ) -> list[tuple[int, float]]:
        n = len(self._ids)
        if n == 0 or k <= 0:
            return []
        query = np.ascontiguousarray(query, dtype=np.float32)
        candidates = min(n, max(k, self._rerank))
        if allowed is None:
            _, found = self._index.search(query[None, :], candidates)
        else:
            allow = np.array([i for i in allowed if i in self._ids], dtype=np.uint64)
            if allow.size == 0:
                return []
            candidates = min(candidates, int(allow.size))
            _, found = self._index.search(query[None, :], candidates, allowlist=allow)
        slots = [int(i) for i in found[0]]
        scores = np.asarray(self._source(slots), dtype=np.float32) @ query
        order = np.argsort(-scores, kind="stable")[:k]
        return [(slots[i], float(scores[i])) for i in order]

    def save(self) -> None:
        if self._path is not None:
            self._index.sync(str(self._path))
            os.chmod(self._path, 0o600)  # vectors are private data


def make_index(
    backend: str,
    dim: int,
    vector_source: VectorSource,
    path: Path | None = None,
    known_ids: Iterable[int] = (),
    fresh: bool = False,
) -> VectorIndex:
    """Create an empty index, or load a saved one when `path` exists.

    With `fresh=True` any saved file is discarded and an empty index is returned.
    """
    if backend == "exact":
        return ExactIndex(dim)
    if backend == "turbovec":
        if fresh and path is not None:
            path.unlink(missing_ok=True)
        known = list(known_ids)
        if path is not None and path.exists():
            try:
                return TurboVecIndex.load(path, dim, vector_source, known)
            except (ValueError, OSError):
                path.unlink(missing_ok=True)  # damaged file: rebuild from the records
        return TurboVecIndex(dim, vector_source, path)
    raise ValueError(f"Unknown index backend: {backend!r}")
