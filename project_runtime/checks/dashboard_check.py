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

# Everything is compared except these: when the snapshot was taken, and which commit the working tree was on then.
IGNORED = ("generated_at", "git_commit", "git_dirty_tracked")


def _unique_ids(items: list) -> bool:
    return bool(items) and _have_ids(items) and len({x["id"] for x in items}) == len(items)


def _have_ids(items: list) -> bool:
    return all(isinstance(x, dict) and isinstance(x.get("id"), str) for x in items)


def _walk(shown: object, truth: object, where: str, out: list[str]) -> None:
    if isinstance(truth, dict) and isinstance(shown, dict):
        for k in sorted(truth.keys() - shown.keys()):
            out.append(f"{where}{k}: missing from page")
        for k in sorted(shown.keys() - truth.keys()):
            out.append(f"{where}{k}: on page but not in records")
        for k in sorted(truth.keys() & shown.keys()):
            _walk(shown[k], truth[k], f"{where}{k}.", out)
    elif isinstance(truth, list) and isinstance(shown, list):
        name = where.rstrip(".")
        if _unique_ids(truth) and _have_ids(shown):
            ids = [x["id"] for x in shown]
            out.extend(f"{name}: duplicate row on page: {i}" for i in sorted({i for i in ids if ids.count(i) > 1}))
            a = {x["id"]: x for x in shown}
            b = {x["id"]: x for x in truth}
            out.extend(f"{name}: missing from page: {i}" for i in sorted(b.keys() - a.keys()))
            out.extend(f"{name}: on page but not in records: {i}" for i in sorted(a.keys() - b.keys()))
            if not (a.keys() ^ b.keys()) and ids != [x["id"] for x in truth]:
                out.append(f"{name}: rows are in a different order or repeated")
            for i in sorted(a.keys() & b.keys()):
                _walk(a[i], b[i], f"{where}{i}.", out)
        else:
            if len(shown) != len(truth):
                out.append(f"{name}: page has {len(shown)} rows, records have {len(truth)}")
            for n, (x, y) in enumerate(zip(shown, truth, strict=False)):
                _walk(x, y, f"{where}{n}.", out)
    elif type(shown) is not type(truth) or shown != truth:
        out.append(f"{where.rstrip('.')}: page {shown!r} != records {truth!r}")


def differences(shown: dict, truth: dict) -> list[str]:
    out: list[str] = []
    _walk({k: v for k, v in shown.items() if k not in IGNORED}, {k: v for k, v in truth.items() if k not in IGNORED}, "", out)
    return out


def recount(snapshot: dict, log: Path) -> list[str]:
    """Count task statuses straight from the append-only task log, without the dashboard code, so an error in
    the snapshot builder cannot hide itself."""
    latest: dict[str, str] = {}
    for line in log.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            latest[rec["id"]] = rec["status"]
    shown = {t.get("id"): t.get("status") for t in snapshot.get("tasks", [])}
    return [f"task log: {i} is {s!r}, page says {shown.get(i)!r}" for i, s in sorted(latest.items()) if shown.get(i) != s]


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else ROOT / "project" / "dashboard.json"
    shown = json.loads(path.read_text())
    truth = json.loads(json.dumps(dashboard.snapshot(ROOT)))
    found = differences(shown, truth) + recount(shown, ROOT / "project" / "tasks.jsonl")
    ok = f"OK: the whole snapshot matches the records ({len(truth['tasks'])} tasks; not compared: {', '.join(IGNORED)}) ({path.name})"
    print("\n".join(found) if found else ok)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
