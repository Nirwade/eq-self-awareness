"""Turns text into vectors so similar meanings can be matched.

`Embedder` is the interface. The product uses `FastEmbedEmbedder` (local ONNX
models, no PyTorch). `HashEmbedder` is a deterministic stand-in for tests.
Every vector is unit length, so inner product equals cosine similarity.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from importlib.metadata import version as _package_version
from pathlib import Path
from typing import Protocol

import numpy as np

# Chosen by measured accuracy on the synthetic test set (EXP-002, D-061).
DEFAULT_MODEL = "nomic-ai/nomic-embed-text-v1.5-Q"


class Embedder(Protocol):
    name: str
    version: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Vectors for memories to be stored, shape (n, dim), float32, unit length."""
        ...

    def embed_query(self, text: str) -> np.ndarray:
        """Vector for a question, shape (dim,), float32, unit length."""
        ...


def _unit(matrix: np.ndarray) -> np.ndarray:
    matrix = np.asarray(matrix, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


class FastEmbedEmbedder:
    """Local embedding model run through FastEmbed (Apache-2.0, ONNX)."""

    def __init__(self, name: str = DEFAULT_MODEL, cache_dir: Path | None = None) -> None:
        from fastembed import TextEmbedding

        self.name = name
        self.version = f"fastembed-{_package_version('fastembed')}"
        self._model = TextEmbedding(
            model_name=name, cache_dir=str(cache_dir) if cache_dir else None
        )
        self.dim = len(next(iter(self._model.embed(["dimension probe"]))))

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dim), dtype=np.float32)
        return _unit(np.array(list(self._model.passage_embed(list(texts)))))

    def embed_query(self, text: str) -> np.ndarray:
        return _unit(np.array(next(iter(self._model.query_embed(text)))))


class HashEmbedder:
    """Deterministic bag-of-words hashing embedder for tests. Not a real model."""

    def __init__(self, dim: int = 256, name: str = "hash-bow", version: str = "1") -> None:
        self.name = name
        self.version = version
        self.dim = dim

    def _one(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[a-z0-9']+", text.lower()):
            digest = hashlib.md5(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
            vector[int.from_bytes(digest[4:8], "big") % self.dim] -= 0.5
        return vector

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.dim), dtype=np.float32)
        return _unit(np.stack([self._one(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return _unit(self._one(text))
