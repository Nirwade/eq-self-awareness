"""Jira-style task management on top of the task manager: create, assign, move between board columns,
submit evidence, and apply requests written to the dashboard inbox.

The board columns are a view: New, In Progress, Blocked, In Review, Done. Moving a card is a *request*; the
task manager's rules decide. In particular Done is reachable only through In Review and verification, and
only a registered human can approve. A refused move returns the reason; nothing is changed silently.
"""

from __future__ import annotations

import json

from project_runtime.manager import TaskManager
from project_runtime.model import (
    STAGE_ORDER,
    AuthorityError,
    ProjectError,
    Status,
    TransitionError,
)

S = Status
COLUMNS = ["new", "in_progress", "blocked", "in_review", "done"]
COLUMN_LABELS = {"new": "New", "in_progress": "In Progress", "blocked": "Blocked", "in_review": "In Review", "done": "Done"}


def column_of(status: str) -> str:
    return {
        "not_started": "new", "ready": "new", "in_progress": "in_progress", "failed": "blocked", "blocked": "blocked",
        "awaiting_verification": "in_review", "awaiting_approval": "in_review", "completed": "done", "cancelled": "cancelled",
    }[status]


def _people(m: TaskManager) -> dict:
    p = m.people()
    p.setdefault("leads", [])
    p.setdefault("dashboard_ids", {})
    return p


def _can_assign_others(m: TaskManager, actor: str) -> bool:
    return m._is_human(actor) or actor in _people(m)["leads"]


# ---------------------------------------------------------------- create and assign
def create_task(m: TaskManager, spec: dict, actor: str) -> dict:
    """Create a new task. It needs a title, a phase and at least one acceptance criterion."""
    if not m._is_known(actor):
        raise AuthorityError(f"{actor!r} is not a registered agent or human")
    title = str(spec.get("title", "")).strip()
    if not title:
        raise ValueError("a title is required")
    acceptance = [a.strip() for a in spec.get("acceptance", []) if str(a).strip()]
    if not acceptance:
        raise ValueError("at least one acceptance criterion is required (it is how the task will be verified)")
    stage = spec.get("stage") or "S0"
    if stage not in STAGE_ORDER:
        raise ValueError(f"phase must be one of {STAGE_ORDER}")
    known_reqs = {r["id"] for r in json.loads((m.root / "project" / "requirements.json").read_text())}
    reqs = [r.strip() for r in spec.get("requirements", []) if str(r).strip()]
    unknown = [r for r in reqs if r not in known_reqs]
    if unknown:
        raise ValueError(f"unknown requirement id(s): {', '.join(unknown)}")
    existing = m.all()
    deps = [d.strip() for d in spec.get("deps", []) if str(d).strip()]
    missing = [d for d in deps if d not in existing]
    if missing:
        raise ValueError(f"unknown dependency task(s): {', '.join(missing)}")
    n = sum(1 for k in existing if k.startswith("T-A-")) + 1
    tid = f"T-A-{n:03d}"
    task = {
        "id": tid, "stage": stage, "title": title, "kind": spec.get("kind", "code"), "acceptance": acceptance,
        "requirements": reqs, "deps": deps, "owner_role": spec.get("owner_role", "developer"),
        "approval_required": bool(spec.get("approval_required", False)), "created_by": actor,
        "adhoc": not reqs, "evidence_expected": spec.get("evidence_expected", "evidence for every criterion"),
    }
    created = m.create(task, actor)
    assignee = spec.get("assignee")
    if assignee:
        created = assign(m, tid, actor, assignee)
    return created


def assign(m: TaskManager, task_id: str, actor: str, agent: str) -> dict:
    t = m.get(task_id)
    if t["status"] in {S.COMPLETED, S.CANCELLED}:
        raise TransitionError(f"{task_id} is {t['status']}; reopen it first")
    if not m._is_known(actor):
        raise AuthorityError(f"{actor!r} is not registered")
    if not m._is_known(agent):
        raise AuthorityError(f"{agent!r} is not a registered agent or human")
    if not _can_assign_others(m, actor):
        if agent != actor:
            raise AuthorityError("an agent can only assign a task to itself; the lead or a human assigns others")
        if t.get("assigned_agent") and t["assigned_agent"] != actor:
            raise AuthorityError(f"{task_id} is already assigned to {t['assigned_agent']}")
    snap = m.store.put({**t, "assigned_agent": agent}, event="assigned", actor=actor, note=f"assigned to {agent}")
    return snap


# ---------------------------------------------------------------- move between columns
def move(m: TaskManager, task_id: str, column: str, actor: str, note: str = "") -> dict:
    """Request a column change. Returns {ok, status, column, message}; refusals explain why."""
    t = m.get(task_id)
    if column not in COLUMNS:
        return {"ok": False, "status": t["status"], "column": column_of(t["status"]), "message": f"unknown column {column!r}"}
    cur = column_of(t["status"])
    if column == cur:
        return {"ok": True, "status": t["status"], "column": cur, "message": f"already in {COLUMN_LABELS[cur]}"}
    human = m._is_human(actor)
    try:
        if column == "in_progress":
            if t["status"] in {S.READY, S.NOT_STARTED, S.BLOCKED, S.FAILED}:
                if t["status"] == S.BLOCKED:
                    m.unblock(task_id, actor)
                elif t["status"] == S.FAILED:
                    m.retry(task_id, actor)
                agent = t.get("assigned_agent")
                if not agent:
                    raise TransitionError("assign the task to someone before starting it")
                if actor != agent and not (human or actor in _people(m)["leads"]):
                    raise AuthorityError(f"only {agent}, the lead or a human can start {task_id}")
                m.start(task_id, agent)
            elif t["status"] in {S.AWAITING_VERIFICATION, S.AWAITING_APPROVAL}:
                if not (human or actor == t.get("assigned_agent")):
                    raise AuthorityError("only the assignee or a human can return a task to work")
                m._move(t, S.IN_PROGRESS, actor, "returned_to_work", note)
        elif column == "in_review":
            if t["status"] != S.IN_PROGRESS:
                raise TransitionError("only a task that is In Progress can go to In Review")
            if not (human or actor == t.get("assigned_agent")):
                raise AuthorityError(f"only {t.get('assigned_agent')} or a human can submit {task_id}")
            m.submit(task_id, actor, note=note)
        elif column == "blocked":
            if not note:
                raise ValueError("a reason is required to block a task")
            m.block(task_id, actor, note)
        elif column == "new":
            if t["status"] == S.BLOCKED:
                m.unblock(task_id, actor)
            elif t["status"] == S.FAILED:
                m.retry(task_id, actor)
            else:
                raise TransitionError("a task that has started cannot go back to New; block it or ask for changes")
        elif column == "done":
            if t["status"] == S.AWAITING_VERIFICATION:
                rep = m.verify(task_id, actor if human else "runner")
                if not rep["completed"] and rep["status"] != S.AWAITING_APPROVAL:
                    unc = [str(c["index"]) for c in rep["coverage"] if not c["covered"]]
                    blockers = {k: v for k, v in rep.items() if k in ("deps_open", "test_missing", "review_missing", "visual_missing")}
                    if not unc and blockers:
                        raise TransitionError("not done: " + m.describe_blockers(blockers))
                    raise TransitionError("not done: criteria without independent passing evidence: " + (", ".join(unc) or "a check failed"))
            elif t["status"] == S.AWAITING_APPROVAL:
                if not human:
                    raise AuthorityError("only a registered human can approve; this task waits for one")
                m.approve(task_id, actor, note, source="dashboard")
            else:
                raise TransitionError("Done is reached only through In Review and verification")
    except (ProjectError, ValueError) as exc:
        t2 = m.get(task_id)
        return {"ok": False, "status": t2["status"], "column": column_of(t2["status"]), "message": str(exc)}
    t2 = m.get(task_id)
    return {"ok": True, "status": t2["status"], "column": column_of(t2["status"]), "message": f"moved to {COLUMN_LABELS.get(column_of(t2['status']), t2['status'])}"}


# ---------------------------------------------------------------- evidence from agents
def submit_evidence(m: TaskManager, task_id: str, actor: str, kind: str, ref: str, text: str = "") -> dict:
    """An agent attaches evidence to its task. Evidence from the assignee is recorded and shown, but it never
    counts toward completion by itself: a runner check or an independent reviewer must cover each criterion."""
    t = m.get(task_id)
    if kind not in {"artifact", "result", "note"}:
        raise ValueError("kind must be artifact, result or note")
    if not (m._is_human(actor) or actor == t.get("assigned_agent")):
        raise AuthorityError(f"only {t.get('assigned_agent') or 'the assignee'} (or a human) can submit evidence for {task_id}")
    if not ref and not text:
        raise ValueError("give a file path, link or a description of the result")
    n = len(m.evidence.for_task(task_id)) + 1
    rec = m.evidence.add(task_id, kind="result", produced_by=actor, ok=True, name=f"submitted-{n}.txt",
                         data=f"submitted by {actor}\nkind: {kind}\nref: {ref}\n\n{text}\n", note=ref or text[:80])
    if kind == "artifact" and ref:
        m.store.put({**t, "artifacts": sorted(set(t.get("artifacts", [])) | {ref})}, event="artifact_added", actor=actor, note=ref)
    return {**rec, "counts_toward_completion": False,
            "message": "recorded and visible; it counts only when a runner check or an independent reviewer covers the criteria"}


# ---------------------------------------------------------------- the dashboard inbox
def resolve_actor(m: TaskManager, row: dict) -> tuple[str | None, bool]:
    """Who made this request, and does it carry human authority? Only rows written by the dashboard page by a
    mapped human account do. (An agent using the same account could write such a row: dashboard approvals are
    therefore listed in 'Approvals on record' with their source, and agents must never write them.)"""
    p = _people(m)
    human = p["dashboard_ids"].get(row.get("by", ""))
    if row.get("via") == "page" and human and human in p.get("humans", []):
        return human, True
    actor = row.get("actor")
    if actor and m._is_known(actor) and not m._is_human(actor):
        return actor, False
    return None, False


def apply_inbox(m: TaskManager, rows: list[dict], lead: str = "claude-lead") -> list[dict]:
    """Apply each new row through the rules. Returns one result per row: {id, status: handled|refused, reply}."""
    out = []
    for row in rows:
        rid, kind, task = row.get("id"), row.get("kind", ""), (row.get("task") or "").strip()
        if row.get("status") != "new":
            continue
        actor, human = resolve_actor(m, row)
        pl = row.get("payload") or {}

        def done(reply: str, ok: bool = True, _rid=rid) -> None:
            out.append({"id": _rid, "status": "handled" if ok else "refused", "reply": reply})

        try:
            if actor is None:
                done("refused: this row does not identify a registered actor (agents must set `actor`; the page sets `via`)", False)
            elif kind == "create_task":
                spec = {"title": pl.get("title", ""), "stage": pl.get("stage"), "acceptance": str(pl.get("acceptance", "")).splitlines(),
                        "requirements": [x for x in str(pl.get("requirements", "")).replace(";", ",").split(",") if x.strip()],
                        "deps": [x for x in str(pl.get("deps", "")).replace(";", ",").split(",") if x.strip()],
                        "assignee": pl.get("assignee") or None, "approval_required": bool(pl.get("approval_required")),
                        "owner_role": pl.get("owner_role", "developer")}
                t = create_task(m, spec, actor)
                done(f"created {t['id']} ({t['stage']}){' assigned to ' + t['assigned_agent'] if t.get('assigned_agent') else ''}; "
                     + ("linked to " + ", ".join(t["requirements"]) if t["requirements"] else "ad-hoc: no requirement linked"))
            elif kind == "assign":
                t = assign(m, task, actor, pl.get("assignee", ""))
                done(f"{task} assigned to {t['assigned_agent']}")
            elif kind == "move":
                r = move(m, task, pl.get("column", ""), actor, row.get("text", ""))
                done(("moved: " if r["ok"] else "refused: ") + r["message"], r["ok"])
            elif kind == "evidence":
                r = submit_evidence(m, task, actor, pl.get("evidence_kind", "note"), pl.get("ref", ""), row.get("text", ""))
                done(f"{r['evidence_id']} recorded. {r['message']}")
            elif kind in {"note", "comment", "priority"}:
                m.note(task, actor, row.get("text", ""), source="dashboard") if task else None
                done("noted on " + task if task else "noted (no task given)")
            elif kind == "approve":
                if not human:
                    done("refused: approvals need a human-origin row from the dashboard page", False)
                else:
                    m.approve(task, actor, row.get("text", ""), source="dashboard")
                    done(f"{task} approved by {actor} (source: dashboard)")
            elif kind == "changes":
                if not human:
                    done("refused: only a human can request changes through the dashboard", False)
                else:
                    m.request_changes(task, actor, row.get("text", ""), source="dashboard")
                    done(f"{task} returned to work")
            elif kind == "confirm":
                if not human:
                    done("refused: only a human review can be recorded from the dashboard", False)
                else:
                    ev = m.add_review(task, actor, int(pl.get("criterion", 0)), True, row.get("text", "") + f" [dashboard row {rid}]")
                    done(f"review evidence {ev['evidence_id']} recorded for criterion {pl.get('criterion', 0)}")
            elif kind == "gate":
                if not human:
                    done("refused: only a human can override a phase gate", False)
                else:
                    scope = f"gate-override:{task}"
                    m.approvals.record(scope, actor, "approved", note=row.get("text", ""), source="dashboard")
                    done(f"gate override recorded for {task}")
            else:
                done(f"refused: unknown request type {kind!r}", False)
        except (ProjectError, ValueError, KeyError) as exc:
            if not out or out[-1]["id"] != rid:
                done(f"refused: {exc}", False)
    return out
