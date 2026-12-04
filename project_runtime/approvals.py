"""Approval records. Only a named human can approve; an agent never can."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from project_runtime.model import AuthorityError
from project_runtime.store import JsonlLog, now_ms


def load_people(root: Path) -> dict:
    p = Path(root) / "project" / "people.json"
    if not p.exists():
        return {"humans": [], "agents": []}
    return json.loads(p.read_text())


class ApprovalStore:
    def __init__(self, root: Path, clock: Callable[[], int] = now_ms) -> None:
        self.root = Path(root)
        self.log = JsonlLog(self.root / "project" / "approvals.jsonl")
        self.clock = clock

    def record(self, scope: str, approver: str, decision: str, *, note: str = "", source: str = "chat",
               snapshot: str = "") -> dict:
        if decision not in {"approved", "rejected", "changes_requested"}:
            raise ValueError("decision must be approved, rejected or changes_requested")
        if approver not in load_people(self.root).get("humans", []):
            raise AuthorityError(f"{approver!r} is not a registered human; only humans can approve")
        rec = {"approval_id": f"AP-{len(self.log.read()) + 1:05d}", "scope": scope, "approver": approver,
               "decision": decision, "note": note, "source": source, "at": self.clock()}
        if snapshot:
            rec["snapshot"] = snapshot  # the exact work that was approved
        self.log.append(rec)
        return rec

    def latest(self, scope: str) -> dict | None:
        found = [r for r in self.log.read() if r["scope"] == scope]
        return found[-1] if found else None

    def is_approved(self, scope: str) -> bool:
        last = self.latest(scope)
        return bool(last and last["decision"] == "approved")

    def all(self) -> list[dict]:
        return self.log.read()
