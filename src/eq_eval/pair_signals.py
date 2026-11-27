"""Pair signals for the write path: how does a new message relate to a stored memory?

Two small local models (downloaded once into data/models, no data leaves the machine):
- `Reranker`: cross-encoder relevance of a stored memory to the message (higher = more related).
- `Nli`: natural-language inference with the stored memory as premise and the message as hypothesis.
  Probabilities of contradiction, entailment and neutral. A replaced fact reads as contradiction,
  a new unrelated fact as neutral.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np

NLI_DIR = Path("data/models/nli-deberta-v3-xsmall")
NLI_FILE = NLI_DIR / "onnx" / "model_qint8_arm64.onnx"
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
NLI_LABELS = ("contradiction", "entailment", "neutral")  # order from the model's config.json


class Reranker:
    def __init__(self, cache_dir: Path = Path("data/models")) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(RERANK_MODEL, cache_dir=str(cache_dir))

    def scores(self, message: str, memories: Sequence[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(message, list(memories))] if memories else []


class Nli:
    def __init__(self) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self._tok = Tokenizer.from_file(str(NLI_DIR / "tokenizer.json"))
        self._tok.enable_padding()
        self._tok.enable_truncation(max_length=128)
        self._session = ort.InferenceSession(str(NLI_FILE), providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}

    def probabilities(self, premises: Sequence[str], hypotheses: Sequence[str], batch: int = 64) -> np.ndarray:
        """Shape (n, 3): contradiction, entailment, neutral."""
        out = []
        for start in range(0, len(premises), batch):
            enc = self._tok.encode_batch(list(zip(premises[start:start + batch], hypotheses[start:start + batch],
                                                  strict=True)))
            feed = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64),
                    "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64)}
            if "token_type_ids" in self._inputs:
                feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
            logits = self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[0]
            e = np.exp(logits - logits.max(1, keepdims=True))
            out.append(e / e.sum(1, keepdims=True))
        return np.concatenate(out) if out else np.empty((0, 3))
