"""Check: project/ files have the required shape (tasks, evidence index, approvals, requirements, people)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "project"
errors: list[str] = []


def lines(name: str) -> list[dict]:
    f = P / name
    out = []
    for n, line in enumerate(f.read_text().splitlines(), 1) if f.exists() else []:
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                errors.append(f"{name} line {n}: not valid JSON")
    return out


STATUSES = {"not_started", "ready", "in_progress", "awaiting_verification", "awaiting_approval", "completed", "failed", "blocked", "cancelled"}
for t in lines("tasks.jsonl"):
    for k in ("id", "status", "title", "acceptance", "at", "actor", "event"):
        if k not in t:
            errors.append(f"tasks.jsonl {t.get('id', '?')}: missing {k}")
    if t.get("status") not in STATUSES:
        errors.append(f"tasks.jsonl {t.get('id')}: bad status {t.get('status')}")
    if not t.get("acceptance"):
        errors.append(f"tasks.jsonl {t.get('id')}: no acceptance criteria")
for e in lines("evidence/index.jsonl"):
    for k in ("evidence_id", "task_id", "kind", "produced_by", "ok", "path", "sha256", "at"):
        if k not in e:
            errors.append(f"evidence index {e.get('evidence_id', '?')}: missing {k}")
for a in lines("approvals.jsonl"):
    for k in ("approval_id", "scope", "approver", "decision", "at"):
        if k not in a:
            errors.append(f"approvals {a.get('approval_id', '?')}: missing {k}")
for r in json.loads((P / "requirements.json").read_text()):
    for k in ("id", "type", "modules", "tasks", "verification_text", "evidence_type"):
        if k not in r:
            errors.append(f"requirements {r.get('id', '?')}: missing {k}")
people = json.loads((P / "people.json").read_text())
if not people.get("humans"):
    errors.append("people.json: no registered human")
print("problems:", errors[:20] or "none")
sys.exit(1 if errors else 0)
