"""Independent code review gate, added dependencies, and the dashboard accuracy comparison."""

import json

import pytest

from project_runtime.checks.dashboard_check import differences
from project_runtime.manager import TaskManager
from project_runtime.model import AuthorityError, EvidenceError, TransitionError


@pytest.fixture
def mgr(tmp_path):
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "people.json").write_text(json.dumps({"humans": ["shashi"], "agents": ["dev", "reviewer", "lead"]}))
    (tmp_path / "ok.py").write_text("import sys\nsys.exit(0)\n")
    (tmp_path / "code.py").write_text("x = 1\n")
    t = [0]
    return TaskManager(tmp_path, lambda: t.__setitem__(0, t[0] + 1) or t[0])


def ready(m, tid, stage="S1", **kw):
    m.create({"id": tid, "stage": stage, "title": tid, "acceptance": ["works"], "requirements": ["R-1"], **kw}, "system")
    m.approvals.record(f"gate-override:{tid}", "shashi", "approved")
    m.set_checks(tid, [{"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "code.py"], "covers": [0]}], "lead")


def submitted(m, tid):
    m.refresh()
    m.start(tid, "dev")
    m.submit(tid, "dev")


def test_review_gate_code_task_cannot_complete_without_review(mgr):
    ready(mgr, "T1")
    submitted(mgr, "T1")
    report = mgr.verify("T1", "runner")
    assert report["review_missing"] and not report["completed"]
    mgr.add_code_review("T1", "reviewer", True, "read it; fine")
    assert mgr.verify("T1", "runner", run_checks=False)["completed"] and mgr.is_verified(mgr.get("T1"))


def test_review_gate_refuses_author_check_writer_and_empty_report(mgr):
    ready(mgr, "T1")
    submitted(mgr, "T1")
    for who in ("dev", "lead"):
        with pytest.raises((AuthorityError, EvidenceError)):
            mgr.add_code_review("T1", who, True, "fine")
    with pytest.raises(EvidenceError):
        mgr.add_code_review("T1", "reviewer", True, "  ")


def test_review_gate_failed_or_stale_review_does_not_count(mgr):
    ready(mgr, "T1")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", False, "a bug")
    assert not mgr.verify("T1", "runner")["completed"]
    mgr.add_code_review("T1", "reviewer", True, "fixed")
    assert mgr.verify("T1", "runner")["completed"]
    (mgr.root / "code.py").write_text("x = 2\n")
    mgr.recheck("T1", "runner")
    assert not mgr.is_verified(mgr.get("T1"))  # the code changed after it was reviewed


def test_review_gate_does_not_apply_to_s0_or_non_code(mgr):
    assert not mgr.needs_code_review({"stage": "S0", "kind": "code"})
    assert not mgr.needs_code_review({"stage": "S1", "kind": "doc"})
    assert not mgr.needs_code_review({"stage": "S2", "kind": "code", "legacy": True})
    assert mgr.needs_code_review({"stage": "S2", "kind": "code"})


def test_added_dependency_holds_a_ready_task_and_refuses_cycles(mgr):
    ready(mgr, "A")
    ready(mgr, "B")
    mgr.refresh()
    assert mgr.add_dependency("B", "A", "lead", "A first")["status"] == "not_started"
    with pytest.raises(ValueError, match="cycle"):
        mgr.add_dependency("A", "B", "lead", "no")
    ready(mgr, "C")
    mgr.refresh()
    mgr.start("A", "dev")
    with pytest.raises(TransitionError):
        mgr.add_dependency("A", "C", "lead", "too late")


def test_dashboard_comparison_reports_every_kind_of_mismatch():
    truth = {"totals": {"completed": 1}, "tasks": [{"id": "A", "effective_status": "completed", "verified": True}, {"id": "B"}]}
    assert differences(json.loads(json.dumps(truth)), truth) == []
    shown = {"totals": {"completed": 2}, "tasks": [{"id": "A", "effective_status": "ready", "verified": True}, {"id": "C"}]}
    found = "\n".join(differences(shown, truth))
    for piece in ("totals", "missing from page: B", "not in records: C", "A.effective_status"):
        assert piece in found
