"""Command line: `uv run python -m project_runtime <command>` (also available as `eq-tasks` once installed)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from project_runtime import dashboard, trace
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
    rv = sub.add_parser("review"); rv.add_argument("task"); rv.add_argument("--reviewer", required=True); rv.add_argument("--criterion", type=int, required=True); rv.add_argument("--ok", choices=["yes", "no"], required=True); rv.add_argument("--note", required=True)
    ap_ = sub.add_parser("approve"); ap_.add_argument("task"); ap_.add_argument("--approver", required=True); ap_.add_argument("--note", default=""); ap_.add_argument("--source", default="chat")
    ch = sub.add_parser("changes"); ch.add_argument("task"); ch.add_argument("--approver", required=True); ch.add_argument("--note", required=True)
    for name in ("fail", "block", "cancel", "reopen"):
        p = sub.add_parser(name); p.add_argument("task"); p.add_argument("--actor", required=True); p.add_argument("--reason", required=True)
    for name in ("retry", "unblock"):
        p = sub.add_parser(name); p.add_argument("task"); p.add_argument("--actor", required=True)
    nt = sub.add_parser("note"); nt.add_argument("task"); nt.add_argument("--actor", required=True); nt.add_argument("--text", required=True); nt.add_argument("--source", default="chat")
    pa = sub.add_parser("approve-scope"); pa.add_argument("scope"); pa.add_argument("--approver", required=True); pa.add_argument("--note", default=""); pa.add_argument("--source", default="chat")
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
