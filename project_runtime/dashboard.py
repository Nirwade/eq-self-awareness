"""Dashboard snapshot built only from real task records, evidence and approvals.

Two numbers are kept apart on purpose:
  * COVERAGE: the requirement is mapped to a module, task, verification method and evidence type.
  * VERIFIED IMPLEMENTATION: every linked task is completed with fresh, independent, passing evidence.
Nothing here estimates progress or accepts an agent's claim.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from project_runtime.board import COLUMNS, column_of
from project_runtime.manager import TaskManager
from project_runtime.model import ACTIVE, Status
from project_runtime.trace import check as trace_check

STAGES = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7"]
STAGE_NAMES = {
    "S0": "Requirements, audit, task system", "S1": "Core, safety, consent, crisis resources", "S2": "Memory integrity, write path, person model",
    "S3": "Self-awareness and affect", "S4": "Outcomes, decisions, verification", "S5": "Graph, routing, RAG, summaries, knowledge",
    "S6": "Agent orchestration", "S7": "Connectors, multimodal, training, research",
}


def _gates(root: Path) -> dict[str, str]:
    f = root / "docs/design/05_IMPLEMENTATION_TASKS_v2.md"
    out: dict[str, str] = {}
    if f.exists():
        for line in f.read_text().splitlines():
            m = re.match(r"\| (S\d) \| [^|]+ \| (.+) \|$", line)
            if m:
                out[m.group(1)] = m.group(2)
    return out


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def snapshot(root: Path) -> dict:
    root = Path(root)
    mgr = TaskManager(root)
    tasks = mgr.all()
    reqs = json.loads((root / "project" / "requirements.json").read_text())
    approvals = mgr.approvals.all()
    evidence_all = mgr.evidence.index.read()

    # ---- tasks
    t_out = []
    memo: dict[str, str] = {}
    verified_ids: set[str] = set()
    for t in tasks.values():
        deps = mgr.deps_state(t, tasks, memo)
        eff = t["status"]
        if eff == Status.NOT_STARTED and all(d["status"] == "completed" for d in deps):
            eff = Status.READY.value
        cov = mgr.coverage(t)
        verified = mgr.is_verified(t)
        if verified:
            verified_ids.add(t["id"])
        evs = [{"id": e["evidence_id"], "kind": e["kind"], "ok": e["ok"], "fresh": mgr.evidence.is_fresh(e),
                "produced_by": e["produced_by"], "path": e["path"], "sha256": e["sha256"][:12], "command": e["command"],
                "exit_code": e["exit_code"], "at": e["at"], "covers": e["covers"]} for e in evidence_all if e["task_id"] == t["id"]]
        hist = mgr.store.history(t["id"])
        last = hist[-1]
        looked = mgr.code_review(t)
        review = ("exempt" if mgr.exempt(t) else "passed" if mgr.review_ok(t)
                  else "rejected" if looked and not looked["ok"] else "missing")
        sighted = mgr.visual_check(t)
        seen = ("exempt" if mgr.exempt(t) else "not needed" if not mgr.needs_visual(t)
                else ("rejected" if sighted and not sighted["ok"] else "missing") if not mgr.visual_ok(t)
                else "final check pending" if mgr.final_check_pending(t) else "passed")
        todo = mgr._next_action({**t, "status": eff})
        if eff == Status.COMPLETED and not verified:
            todo = ("Waiting for a visual check of the synced dashboard" if mgr.final_check_pending(t)
                    else "Completed earlier, but not verified for the current files")
        t_out.append({
            "id": t["id"], "stage": t["stage"], "title": t["title"], "kind": t["kind"], "status": t["status"], "effective_status": eff,
            "assigned_agent": t.get("assigned_agent"), "owner_role": t.get("owner_role"), "requirements": t["requirements"],
            "deps": deps, "prerequisites": t.get("prerequisites", []), "attempts": t.get("attempts", 0), "approval_required": t.get("approval_required", False),
            "next_action": todo, "coverage": cov, "evidence": evs, "verified": verified,
            "review": review, "visual": seen,
            "files": t.get("files", ""), "hours_estimate": t.get("hours"), "legacy": t.get("legacy", False),
            "checks": t.get("checks", []), "checks_defined_by": t.get("checks_defined_by"), "escalated": t.get("escalated", False),
            "blocked_reason": t.get("blocked_reason", ""), "artifacts": t.get("artifacts", []), "history_len": len(hist),
            "last_event": {"event": last["event"], "actor": last["actor"], "at": last["at"], "note": last.get("note", "")},
            "dep_notes": t.get("dep_notes", []), "evidence_expected": t.get("evidence_expected", ""),
            "column": column_of(eff), "created_by": t.get("created_by"), "adhoc": t.get("adhoc", False),
        })

    by_id = {t["id"]: t for t in t_out}

    # ---- requirements
    extra: dict[str, list[str]] = {}
    for x in t_out:
        if x["created_by"]:
            for rid in x["requirements"]:
                extra.setdefault(rid, []).append(x["id"])
    r_out = []
    for r in reqs:
        r = {**r, "tasks": list(dict.fromkeys(r["tasks"] + extra.get(r["id"], [])))}
        linked = [by_id[x] for x in r["tasks"] if x in by_id]
        statuses = [x["effective_status"] for x in linked]
        if r["type"] == "N":
            impl, ver = "n/a", "n/a"
        else:
            if linked and all(s == "completed" for s in statuses):
                impl = "complete"
            elif any(s in ("blocked", "failed") for s in statuses):
                impl = "blocked"
            elif any(s in {a.value for a in ACTIVE} or s == "completed" for s in statuses):
                impl = "in_progress"
            else:
                impl = "not_started"
            if impl == "complete" and all(x["verified"] for x in linked):
                ver = "legacy_verified" if all(x["legacy"] for x in linked) else "verified"
            else:
                ver = "unverified"
        r_out.append({"id": r["id"], "section": r["section"], "text": r["text"], "type": r["type"], "modules": r["modules"],
                      "tasks": [{"id": x, "status": by_id[x]["effective_status"] if x in by_id else "missing",
                                 "verified": by_id[x]["verified"] if x in by_id else False} for x in r["tasks"]],
                      "verification": r["verification_text"], "evidence_type": r["evidence_type"],
                      "covered": bool(r["modules"]) and (r["type"] == "N" or bool(r["tasks"])),
                      "implementation": impl, "verification_status": ver})

    plan = [r for r in r_out if not r["id"].startswith("R-PROC")]
    tc = Counter(x["effective_status"] for x in t_out)

    def n(*keys: str) -> int:
        return sum(tc[k] for k in keys)

    totals = {
        "tasks": len(t_out), "completed": n("completed"),
        "in_progress": n("in_progress", "awaiting_verification", "awaiting_approval"),
        "blocked": n("blocked", "failed"), "remaining": n("not_started", "ready"), "cancelled": n("cancelled"),
        "ready": n("ready"), "awaiting_approval": n("awaiting_approval"), "verified": len(verified_ids),
    }
    req_totals = {
        "total": len(r_out), "plan": len(plan), "process": len(r_out) - len(plan),
        "plan_by_type": dict(Counter(r["type"] for r in plan)),
        "coverage_mapped": sum(1 for r in r_out if r["covered"]), "plan_coverage_mapped": sum(1 for r in plan if r["covered"]),
        "implementation": dict(Counter(r["implementation"] for r in r_out)),
        "verification": dict(Counter(r["verification_status"] for r in r_out)),
        "plan_implementation": dict(Counter(r["implementation"] for r in plan)),
        "plan_verification": dict(Counter(r["verification_status"] for r in plan)),
    }

    # ---- phases
    gates = _gates(root)
    phases = []
    for s in STAGES:
        ts = [x for x in t_out if x["stage"] == s]
        c = Counter(x["effective_status"] for x in ts)
        done = c["completed"]
        phases.append({"id": s, "name": STAGE_NAMES[s], "gate": gates.get(s, ""), "total": len(ts), "completed": done,
                       "in_progress": c["in_progress"] + c["awaiting_verification"] + c["awaiting_approval"],
                       "blocked": c["blocked"] + c["failed"], "remaining": c["not_started"] + c["ready"],
                       "cancelled": c["cancelled"],
                       "verified": sum(1 for x in ts if x["verified"]), "percent_verified": round(100 * sum(1 for x in ts if x["verified"]) / len(ts), 1) if ts else 0})
    current = next((p["id"] for p in phases if p["completed"] + p["cancelled"] < p["total"]), "done")  # cancelled tasks are closed, as in the stage gate
    cur_tasks = [x for x in t_out if x["stage"] == current]
    active = [x for x in t_out if x["effective_status"] in {a.value for a in ACTIVE}]
    next_actions = [{"id": x["id"], "title": x["title"], "owner_role": x["owner_role"], "next_action": x["next_action"]}
                    for x in sorted(cur_tasks, key=lambda z: z["id"]) if x["effective_status"] == "ready"][:12]
    needs_human = [{"id": x["id"], "title": x["title"], "why": x["next_action"]} for x in t_out
                   if x["effective_status"] == "awaiting_approval" or (x["effective_status"] == "blocked" and x["escalated"])]
    for x in t_out:
        if x["effective_status"] == "awaiting_verification":
            checked = {i for c in x["checks"] for i in c.get("covers", [])}
            manual = [c["index"] for c in x["coverage"] if not c["covered"] and c["index"] not in checked]
            if manual:
                needs_human.append({"id": x["id"], "title": x["title"],
                                    "why": "Independent review needed for criterion " + ", ".join(str(i) for i in manual) + " (no automatic check covers it)"})

    events = []
    for rec in mgr.store.log.read():
        events.append({"id": rec["id"], "event": rec["event"], "actor": rec["actor"], "at": rec["at"], "note": rec.get("note", ""), "status": rec["status"]})
    events = [e for e in events if e["event"] != "created"][-60:]

    tr = trace_check(root)
    return {
        "generated_at": mgr.clock(), "git_commit": _git(root, "rev-parse", "--short", "HEAD"),
        "git_dirty_tracked": bool(_git(root, "status", "--porcelain", "--untracked-files=no")),
        "source_lock": tr["source_lock"], "trace_ok": tr["ok"], "trace_violations": tr["violations"][:20],
        "board": {c: sum(1 for x in t_out if x["column"] == c) for c in COLUMNS}, "adhoc_tasks": [x["id"] for x in t_out if x["adhoc"]],
        "totals": totals, "requirements_totals": req_totals, "phases": phases, "current_phase": current,
        "active_tasks": [{"id": x["id"], "title": x["title"], "assigned_agent": x["assigned_agent"], "status": x["effective_status"], "next_action": x["next_action"]} for x in active],
        "next_actions": next_actions, "needs_human": needs_human, "tasks": t_out, "requirements": r_out,
        "approvals": approvals, "events": events, "people": mgr.people(),
    }


def write(root: Path, out: Path | None = None) -> Path:
    root = Path(root)
    out = out or root / "project" / "dashboard.json"
    out.write_text(json.dumps(snapshot(root), indent=1) + "\n")
    return out
