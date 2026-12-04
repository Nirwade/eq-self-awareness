"""Compare a dashboard snapshot (for example the copy downloaded from the live page) with the repository.

Usage: python project_runtime/checks/dashboard_check.py [snapshot.json]
Without a file it checks project/dashboard.json. Exit code 1 and one line per mismatch.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from project_runtime import dashboard

KEYS = ("totals", "board", "current_phase", "requirements_totals")
TASK_FIELDS = ("effective_status", "verified", "assigned_agent", "column", "stage", "title")


def differences(shown: dict, truth: dict) -> list[str]:
    out = [f"{k}: page {shown.get(k)!r} != records {truth.get(k)!r}" for k in KEYS if shown.get(k) != truth.get(k)]
    a = {t["id"]: t for t in shown.get("tasks", [])}
    b = {t["id"]: t for t in truth.get("tasks", [])}
    out += [f"task missing from page: {i}" for i in sorted(b.keys() - a.keys())]
    out += [f"task on page but not in records: {i}" for i in sorted(a.keys() - b.keys())]
    for i in sorted(a.keys() & b.keys()):
        out += [f"{i}.{f}: page {a[i].get(f)!r} != records {b[i].get(f)!r}" for f in TASK_FIELDS if a[i].get(f) != b[i].get(f)]
    return out


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else ROOT / "project" / "dashboard.json"
    shown = json.loads(path.read_text())
    truth = json.loads(json.dumps(dashboard.snapshot(ROOT)))
    found = differences(shown, truth)
    print("\n".join(found) if found else f"OK: {len(truth['tasks'])} tasks match the records ({path.name})")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
