"""The visual check of the finally synced dashboard.

Someone independent opens the published page after a sync and records what they saw. The record holds a
digest of that snapshot, so "dashboard verified" is true only while the records still match what was seen.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from project_runtime import dashboard
from project_runtime.checks.dashboard_check import IGNORED, differences
from project_runtime.manager import DASHBOARD_CHECKS, TaskManager
from project_runtime.model import EvidenceError, Status
from project_runtime.store import JsonlLog


def _current(root: Path) -> dict:
    return json.loads(json.dumps(dashboard.snapshot(root)))


def _digest(snapshot: dict) -> str:
    kept = {k: v for k, v in snapshot.items() if k not in IGNORED}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()


def record_dashboard_check(m: TaskManager, reviewer: str, ok: bool, report: str, published: Path) -> dict:
    """`published` is the snapshot file the page is showing. A pass is refused unless it matches the records."""
    finished = [t for t in m.all().values() if t["status"] == Status.COMPLETED and m.needs_visual(t)]
    waiting = [t for t in finished if m.final_check_pending(t)]
    m.require_independent("", reviewer, "dashboard check")
    for t in waiting:
        m.require_independent(t["id"], reviewer, "dashboard check")
    if not report.strip():
        raise EvidenceError("say what was seen on the page")
    truth = _current(m.root)
    found = differences(json.loads(Path(published).read_text()), truth)
    if ok and found:
        raise EvidenceError("the published snapshot does not match the records: " + "; ".join(found[:3]))
    # a pass releases the waiting tasks that are otherwise in order; a rejection holds every finished UI task again
    named = [t for t in waiting if m.review_ok(t) and m.visual_ok(t)] if ok else finished
    record = {"reviewer": reviewer, "ok": bool(ok), "report": report, "snapshot": _digest(truth),
              "completed": {t["id"]: m.final_key(t) for t in named}, "at": m.clock()}
    JsonlLog(m.root / "project" / DASHBOARD_CHECKS).append(record)
    return record


def status(m: TaskManager) -> dict:
    """Fully verified: the last visual check passed, covers exactly the current records, and nothing waits for one."""
    records = JsonlLog(m.root / "project" / DASHBOARD_CHECKS).read()
    last = records[-1] if records else None
    waiting = sorted(t["id"] for t in m.all().values() if m.final_check_pending(t))
    seen = bool(last and last["ok"] and last["snapshot"] == _digest(_current(m.root)))
    return {"fully_verified": seen and not waiting, "waiting_for_final_check": waiting,
            "last_check": {k: last[k] for k in ("reviewer", "ok", "at")} if last else None}
