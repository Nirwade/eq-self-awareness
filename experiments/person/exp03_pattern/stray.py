"""EXP-03 addendum, added after review: how much the result depends on stray mentions.

Exploratory only: it does not change the verdict. A "stray" is a supporting mention on a day outside the bad week,
or after a habit has faded. PLAN.md fixed its chance at 0.02 a day; here it is varied. Writes stray.json.

    uv run python experiments/person/exp03_pattern/stray.py
"""

from __future__ import annotations

import hashlib
import json
import platform
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from sim import (
    CARD_RULES,
    HORIZON,
    SOURCE_SHARE,
    SOURCES,
    WIDENED_RULES,
    Evidence,
    Polarity,
    rate,
    run,
)

STRAY_RATES = (0.0, 0.005, 0.01, 0.02)
SEEDS = (101, 102, 103)  # the validation seeds: the test seeds are not used again


def timeline(kind: str, rng: random.Random, stray: float) -> list[Evidence]:
    """`sim.timeline` for the two main non-habit-only types, with the stray chance as a setting."""
    out: list[Evidence] = []
    start, length = rng.randint(0, 45), rng.randint(5, 10)
    chance = rng.uniform(0.20, 0.60)
    for day in range(HORIZON):
        if kind == "bad_week":
            support = 0.70 if start <= day < start + length else stray
            against = 0.15 if day >= start + length else 0.0
        elif kind == "fading" and day >= 45:
            support, against = stray, 0.15
        else:
            support, against = chance, 0.05
        if rng.random() < support:
            out.append(Evidence(day, Polarity.SUPPORT, rng.choices(SOURCES, SOURCE_SHARE)[0]))
        elif rng.random() < against:
            out.append(Evidence(day, Polarity.CONTRADICT, rng.choices(SOURCES, SOURCE_SHARE)[0]))
    return out


def main() -> None:
    rows: dict = {}
    for stray in STRAY_RATES:
        sets = {}
        for kind in ("bad_week", "habit"):
            sets[kind] = []
            for seed in SEEDS:
                rng = random.Random(f"exp03:{kind}:{seed}")
                sets[kind] += [timeline(kind, rng, stray) for _ in range(200)]
        rows[str(stray)] = {r.name: {kind: rate([run(t, r).promoted_day is not None for t in sets[kind]])
                                     for kind in sets} for r in CARD_RULES + WIDENED_RULES}
    (HERE / "stray.json").write_text(json.dumps({
        "experiment": "EXP-03 addendum", "status": "exploratory", "seeds": SEEDS, "stray_rates": STRAY_RATES,
        "decision_rule": "A rule passes if false promotion is at most 2% and recall at least 80% (PLAN.md).",
        "uv_lock_sha256": hashlib.sha256((HERE.parents[2] / "uv.lock").read_bytes()).hexdigest(),
        "python": platform.python_version(), "hardware": f"{platform.system()} {platform.machine()}",
        "results": rows,
    }, indent=1) + "\n")
    for stray, result in rows.items():
        passing = [n for n, m in result.items() if m["bad_week"]["rate"] <= 0.02 and m["habit"]["rate"] >= 0.80]
        worst = max(result[r.name]["bad_week"]["rate"] for r in WIDENED_RULES)
        best = min(result[r.name]["bad_week"]["rate"] for r in WIDENED_RULES)
        print(f"stray {stray}: today's rule {result['beta']['bad_week']['rate']:.3f}, widened {best:.3f} to "
              f"{worst:.3f}, passing: {len(passing)} {passing[:3]}")


if __name__ == "__main__":
    main()
