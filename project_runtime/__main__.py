"""Command line: `uv run python -m project_runtime <command>` (also available as `eq-tasks` once installed)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_runtime import board, dashboard, trace, visual
from project_runtime.manager import TaskManager
from project_runtime.model import ProjectError

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eq-tasks")
    ap.add_argument("--root", default=str(ROOT), help="project root (default: this repository)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("init", "refresh", "next", "trace", "dashboard", "adopt-legacy", "sync-requirements", "recheck-all"):
        sub.add_parser(name)
    ls = sub.add_parser("list"); ls.add_argument("--stage"); ls.add_argument("--status")
    for name in ("show", "history"):
        p = sub.add_parser(name); p.add_argument("task")
    st = sub.add_parser("start"); st.add_argument("task"); st.add_argument("--agent", required=True)
    sb = sub.add_parser("submit"); sb.add_argument("task"); sb.add_argument("--agent", required=True); sb.add_argument("--note", default=""); sb.add_argument("--artifact", action="append", default=[])
    vf = sub.add_parser("verify"); vf.add_argument("task"); vf.add_argument("--actor", default="runner"); vf.add_argument("--reuse", action="store_true")
    ck = sub.add_parser("set-checks"); ck.add_argument("task"); ck.add_argument("--file", required=True); ck.add_argument("--actor", required=True)
    rf = sub.add_parser("set-review-files"); rf.add_argument("task"); rf.add_argument("--file", required=True); rf.add_argument("--actor", required=True)
    rv = sub.add_parser("review"); rv.add_argument("task"); rv.add_argument("--reviewer", required=True); rv.add_argument("--criterion", type=int, required=True); rv.add_argument("--ok", choices=["yes", "no"], required=True); rv.add_argument("--note", required=True)
    ap_ = sub.add_parser("approve"); ap_.add_argument("task"); ap_.add_argument("--approver", required=True); ap_.add_argument("--note", default=""); ap_.add_argument("--source", default="chat")
    ch = sub.add_parser("changes"); ch.add_argument("task"); ch.add_argument("--approver", required=True); ch.add_argument("--note", required=True)
    for name in ("fail", "block", "cancel", "reopen"):
        p = sub.add_parser(name); p.add_argument("task"); p.add_argument("--actor", required=True); p.add_argument("--reason", required=True)
    for name in ("retry", "unblock"):
        p = sub.add_parser(name); p.add_argument("task"); p.add_argument("--actor", required=True)
    nt = sub.add_parser("note"); nt.add_argument("task"); nt.add_argument("--actor", required=True); nt.add_argument("--text", required=True); nt.add_argument("--source", default="chat")
    pa = sub.add_parser("approve-scope"); pa.add_argument("scope"); pa.add_argument("--approver", required=True); pa.add_argument("--note", default=""); pa.add_argument("--source", default="chat")
    cr = sub.add_parser("create"); cr.add_argument("--actor", required=True); cr.add_argument("--title", required=True); cr.add_argument("--stage", default="S0")
    cr.add_argument("--accept", action="append", required=True); cr.add_argument("--req", action="append", default=[]); cr.add_argument("--dep", action="append", default=[])
    cr.add_argument("--assignee"); cr.add_argument("--approval", action="store_true")
    asg = sub.add_parser("assign"); asg.add_argument("task"); asg.add_argument("--actor", required=True); asg.add_argument("--to", required=True)
    mv = sub.add_parser("move"); mv.add_argument("task"); mv.add_argument("--to", required=True, choices=["new", "in_progress", "blocked", "in_review", "done"]); mv.add_argument("--actor", required=True); mv.add_argument("--note", default="")
    ev = sub.add_parser("evidence"); ev.add_argument("task"); ev.add_argument("--actor", required=True); ev.add_argument("--kind", default="note", choices=["artifact", "result", "note"]); ev.add_argument("--ref", default=""); ev.add_argument("--text", default="")
    cr2 = sub.add_parser("code-review"); cr2.add_argument("task"); cr2.add_argument("--reviewer", required=True); cr2.add_argument("--ok", choices=["yes", "no"], required=True); cr2.add_argument("--report", required=True, help="file with the written review"); cr2.add_argument("--serious", type=int, default=0, help="open serious findings")
    vc = sub.add_parser("visual-check"); vc.add_argument("task"); vc.add_argument("--reviewer", required=True); vc.add_argument("--ok", choices=["yes", "no"], required=True); vc.add_argument("--report", required=True)
    dv = sub.add_parser("dashboard-visual-check"); dv.add_argument("--reviewer", required=True); dv.add_argument("--ok", choices=["yes", "no"], required=True); dv.add_argument("--snapshot", required=True, help="the snapshot file the page shows"); dv.add_argument("--report", required=True)
    sub.add_parser("dashboard-status")
    dp = sub.add_parser("add-dep"); dp.add_argument("task"); dp.add_argument("--on", required=True); dp.add_argument("--actor", required=True); dp.add_argument("--reason", required=True)
    am = sub.add_parser("amend"); am.add_argument("task"); am.add_argument("--add", required=True, help="new acceptance criterion"); am.add_argument("--actor", required=True); am.add_argument("--reason", required=True)
    ia = sub.add_parser("inbox-apply"); ia.add_argument("--file", required=True); ia.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    root = Path(a.root)
    m = TaskManager(root)
    try:
        if a.cmd == "init":
            print(f"created {m.init_from_seed()} tasks")
        elif a.cmd == "sync-requirements":
            print("re-linked:", ", ".join(m.sync_requirements()) or "none")
        elif a.cmd == "recheck-all":
            for t in [x for x in m.all().values() if x["status"] == "completed" and x.get("checks") and not m.is_verified(x)]:
                rep = m.recheck(t["id"], "runner")
                print(t["id"], "verified" if all(c["covered"] for c in rep["coverage"]) else "NOT verified")
        elif a.cmd == "refresh":
            print("released:", ", ".join(m.refresh()) or "none")
        elif a.cmd == "list":
            for t in sorted(m.all().values(), key=lambda x: (x["stage"], x["id"])):
                if (a.stage and t["stage"] != a.stage) or (a.status and t["status"] != a.status):
                    continue
                print(f"{t['id']:<10} {t['status']:<22} {t.get('assigned_agent') or '-':<14} {t['title'][:70]}")
        elif a.cmd == "next":
            snap = dashboard.snapshot(root)
            print(f"current phase: {snap['current_phase']}")
            for x in snap["next_actions"]:
                print(f"  {x['id']:<10} {x['owner_role']:<14} {x['title'][:70]}")
        elif a.cmd == "show":
            t = m.get(a.task)
            print(json.dumps({**t, "coverage": m.coverage(t), "deps_state": m.deps_state(t)}, indent=1))
        elif a.cmd == "history":
            for r in m.store.history(a.task):
                print(r["at"], r["event"], r["actor"], r["status"], r.get("note", ""))
        elif a.cmd == "start":
            print(m.start(a.task, a.agent)["status"])
        elif a.cmd == "submit":
            print(m.submit(a.task, a.agent, a.artifact, a.note)["status"])
        elif a.cmd == "verify":
            rep = m.verify(a.task, a.actor, run_checks=not a.reuse)
            print(json.dumps(rep, indent=1))
            return 0 if rep["completed"] or rep["status"] == "awaiting_approval" else 2
        elif a.cmd == "set-checks":
            print(len(m.set_checks(a.task, json.loads(Path(a.file).read_text()), a.actor)["checks"]), "checks set")
        elif a.cmd == "set-review-files":
            print(len(m.set_review_files(a.task, json.loads(Path(a.file).read_text()), a.actor)["review_files"]), "review files set")
        elif a.cmd == "code-review":
            print(m.add_code_review(a.task, a.reviewer, a.ok == "yes", Path(a.report).read_text(), a.serious)["evidence_id"])
        elif a.cmd == "visual-check":
            print(m.add_visual_check(a.task, a.reviewer, a.ok == "yes", Path(a.report).read_text())["evidence_id"])
        elif a.cmd == "dashboard-visual-check":
            r = visual.record_dashboard_check(m, a.reviewer, a.ok == "yes", Path(a.report).read_text(), Path(a.snapshot))
            print("recorded; covers: " + (", ".join(r["completed"]) or "no waiting task"))
        elif a.cmd == "dashboard-status":
            r = visual.status(m)
            print(json.dumps(r, indent=1))
            return 0 if r["fully_verified"] else 2
        elif a.cmd == "add-dep":
            print(m.add_dependency(a.task, a.on, a.actor, a.reason)["status"])
        elif a.cmd == "amend":
            print(len(m.amend_acceptance(a.task, [*m.get(a.task)["acceptance"], a.add], a.actor, a.reason)["acceptance"]), "criteria")
        elif a.cmd == "review":
            print(m.add_review(a.task, a.reviewer, a.criterion, a.ok == "yes", a.note)["evidence_id"])
        elif a.cmd == "approve":
            print(m.approve(a.task, a.approver, a.note, a.source)["status"])
        elif a.cmd == "changes":
            print(m.request_changes(a.task, a.approver, a.note)["status"])
        elif a.cmd == "approve-scope":
            print(m.approvals.record(a.scope, a.approver, "approved", note=a.note, source=a.source)["approval_id"])
        elif a.cmd == "fail":
            print(m.fail(a.task, a.actor, a.reason)["status"])
        elif a.cmd == "block":
            print(m.block(a.task, a.actor, a.reason)["status"])
        elif a.cmd == "cancel":
            print(m.cancel(a.task, a.actor, a.reason)["status"])
        elif a.cmd == "reopen":
            print(m.reopen(a.task, a.actor, a.reason)["status"])
        elif a.cmd == "retry":
            print(m.retry(a.task, a.actor)["status"])
        elif a.cmd == "unblock":
            print(m.unblock(a.task, a.actor)["status"])
        elif a.cmd == "note":
            m.note(a.task, a.actor, a.text, a.source); print("noted")
        elif a.cmd == "create":
            t = board.create_task(m, {"title": a.title, "stage": a.stage, "acceptance": a.accept, "requirements": a.req, "deps": a.dep,
                                      "assignee": a.assignee, "approval_required": a.approval}, a.actor)
            print(t["id"], t["status"])
        elif a.cmd == "assign":
            print(board.assign(m, a.task, a.actor, a.to)["assigned_agent"])
        elif a.cmd == "move":
            r = board.move(m, a.task, a.to, a.actor, a.note)
            print(json.dumps(r))
            return 0 if r["ok"] else 2
        elif a.cmd == "evidence":
            print(board.submit_evidence(m, a.task, a.actor, a.kind, a.ref, a.text)["evidence_id"])
        elif a.cmd == "inbox-apply":
            results = board.apply_inbox(m, json.loads(Path(a.file).read_text()))
            Path(a.out).write_text(json.dumps(results, indent=1))
            for r in results:
                print(r["id"], r["status"], "-", r["reply"])
        elif a.cmd == "trace":
            r = trace.check(root)
            print(json.dumps({k: v for k, v in r.items() if k != "violations"}, indent=1))
            for v in r["violations"]:
                print("VIOLATION:", v)
            return 0 if r["ok"] else 1
        elif a.cmd == "dashboard":
            print(dashboard.write(root))
        elif a.cmd == "adopt-legacy":
            for t in [x for x in m.all().values() if x.get("legacy") and x["status"] != "completed"]:
                m.refresh(); m.start(t["id"], "legacy-import"); m.submit(t["id"], "legacy-import", note="adopting pre-existing work")
                rep = m.verify(t["id"], "runner")
                print(t["id"], rep["status"])
    except ProjectError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
