"""Scores for the memory-action classifier: macro-F1, recall per class, confusion matrix.

Delete recall is reported on its own because a missed delete breaks a privacy promise.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from eq_eval.actions import LABELS

SPLITS_DIR = Path("scenarios/synthetic/actions_v1")


def load(split: str, folder: Path = SPLITS_DIR) -> list[dict]:
    path = folder / f"{split}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def confusion(truth: list[str], predicted: list[str]) -> np.ndarray:
    """Rows = true label, columns = predicted label, in LABELS order."""
    matrix = np.zeros((len(LABELS), len(LABELS)), dtype=int)
    for t, p in zip(truth, predicted, strict=True):
        matrix[LABELS.index(t), LABELS.index(p)] += 1
    return matrix


def score(truth: list[str], predicted: list[str]) -> dict:
    matrix = confusion(truth, predicted)
    recall, f1 = {}, []
    for i, label in enumerate(LABELS):
        tp = matrix[i, i]
        support, called = matrix[i].sum(), matrix[:, i].sum()
        rec = tp / support if support else 0.0
        prec = tp / called if called else 0.0
        recall[label] = round(float(rec), 4)
        f1.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return {
        "macro_f1": round(float(np.mean(f1)), 4),
        "accuracy": round(float(np.trace(matrix) / matrix.sum()), 4),
        "recall": recall,
        "confusion": matrix.tolist(),
    }
