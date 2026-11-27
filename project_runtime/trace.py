"""Traceability checker: every requirement maps to a module, a task, a verification and an evidence type;
every task cites a requirement; every module has a requirement; the original plan is unchanged."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

CATALOGUE = {f"M{i:02d}" for i in range(1, 37)} | {f"C{i}" for i in range(1, 10)}


def source_lock_ok(root: Path) -> tuple[bool, str]:
    lock = root / "project" / "source.lock"
    if not lock.exists():
        return False, "project/source.lock is missing"
    for line in lock.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        digest, name = line.split(None, 1)
        f = root / name.strip()
        if not f.exists():
            return False, f"{name.strip()} is missing"
        if hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            return False, f"{name.strip()} no longer matches its recorded hash"
    return True, "original plan matches its recorded hash"


def check(root: Path) -> dict:
    root = Path(root)
    reqs = json.loads((root / "project" / "requirements.json").read_text())
    task_ids = set()
    tasks_file = root / "project" / "tasks.jsonl"
    if tasks_file.exists():
        for line in tasks_file.read_text().splitlines():
            if line.strip():
                task_ids.add(json.loads(line)["id"])
    violations: list[str] = []
    cited_tasks: set[str] = set()
    cited_modules: set[str] = set()
    for r in reqs:
        if not r["modules"]:
            violations.append(f"{r['id']}: no module")
        cited_modules.update(r["modules"])
        if r["type"] != "N" and not r["tasks"]:
            violations.append(f"{r['id']}: no task")
        if not r["verification_text"].strip():
            violations.append(f"{r['id']}: no verification method")
        if not r["evidence_type"].strip():
            violations.append(f"{r['id']}: no evidence type")
        for t in r["tasks"]:
            cited_tasks.add(t)
            if task_ids and t not in task_ids:
                violations.append(f"{r['id']}: cites unknown task {t}")
    for t in sorted(task_ids - cited_tasks):
        violations.append(f"{t}: task cites no requirement")
    for m in sorted(CATALOGUE - cited_modules):
        violations.append(f"{m}: module has no requirement")
    ok, msg = source_lock_ok(root)
    if not ok:
        violations.append(f"source lock: {msg}")
    plan_rows = [r for r in reqs if not r["id"].startswith("R-PROC")]
    return {"ok": not violations, "violations": violations, "requirements": len(reqs), "plan_requirements": len(plan_rows),
            "tasks": len(task_ids), "source_lock": msg}
