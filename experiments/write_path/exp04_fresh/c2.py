"""The frozen C2 classifier in plain numpy: delete if B4 says delete, else B4 + pair signals."""

from __future__ import annotations

import numpy as np

from eq_eval.actions import LABELS


def predict(model: dict, full: np.ndarray, signals: np.ndarray) -> dict[str, list[str]]:
    """Labels from B4, B4 + signals and C2. `full` is (n, d) embedding features, `signals` (n, 6) raw signals."""
    b4 = (full @ model["b4_w"].T + model["b4_b"]).argmax(1)
    z = (signals - model["mu"]) / model["sd"]
    with_signals = (np.hstack([full, z]) @ model["bs_w"].T + model["bs_b"]).argmax(1)
    out = {"B4": [LABELS[i] for i in b4], "B4 + signals": [LABELS[i] for i in with_signals]}
    out["C2"] = ["delete" if a == "delete" else s for a, s in zip(out["B4"], out["B4 + signals"], strict=True)]
    return out
