"""Run EXP-03 as PLAN.md fixes it. Writes result.json once; refuses to overwrite it.

    uv run python experiments/person/exp03_pattern/run.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from sim import CARD_RULES, WIDENED_RULES, measure

VALIDATION_SEEDS, TEST_SEEDS = (101, 102, 103), (1, 2, 3)


def choose() -> tuple[str | None, dict]:
    """The rule to test, picked on the validation seeds only."""
    validation = {r.name: measure(r, VALIDATION_SEEDS) for r in CARD_RULES}
    passing = [n for n, m in validation.items() if m["passes"]]
    if not passing:
        validation |= {r.name: measure(r, VALIDATION_SEEDS) for r in WIDENED_RULES}
        passing = [n for n, m in validation.items() if m["passes"]]
    if not passing:
        return None, validation
    return min(passing, key=lambda n: validation[n]["habit"]["median_days_to_detect"]), validation


def main() -> None:
    out = HERE / "result.json"
    if out.exists():
        raise SystemExit("result.json exists: the test seeds are run once")
    chosen, validation = choose()
    rules = {r.name: r for r in CARD_RULES + WIDENED_RULES}
    tested = [r.name for r in CARD_RULES] + ([chosen] if chosen and chosen not in {r.name for r in CARD_RULES} else [])
    test = {name: measure(rules[name], TEST_SEEDS) for name in tested}
    verdict = (f"adopt {chosen}" if chosen and test[chosen]["passes"]
               else "reject: do not rely on automatic promotion")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HERE, check=True).stdout.strip()
    out.write_text(json.dumps({
        "experiment": "EXP-03", "date": datetime.now(UTC).date().isoformat(), "git_commit": commit,
        "files_sha256": {p: hashlib.sha256((HERE / p).read_bytes()).hexdigest()
                         for p in ("PLAN.md", "sim.py", "run.py")},
        "command": "uv run python experiments/person/exp03_pattern/run.py", "models": [],
        "validation_seeds": VALIDATION_SEEDS, "test_seeds": TEST_SEEDS, "timelines_per_type_and_seed": 200,
        "chosen_on_validation": chosen, "validation": validation, "test": test, "verdict": verdict,
    }, indent=1) + "\n")
    print(verdict)
    for name, m in test.items():
        print(f"{name:14} false_promotion={m['bad_week']['promoted']['rate']:.3f} "
              f"recall={m['habit']['promoted']['rate']:.3f} days={m['habit']['median_days_to_detect']}")


if __name__ == "__main__":
    main()
