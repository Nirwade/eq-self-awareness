"""Project-wide rules: every task is tested and independently reviewed, serious findings are fixed and reviewed
again, UI changes are seen to work, dependents wait for all of it, and approvals cover only what was approved."""

import json

import pytest

from project_runtime import dashboard, visual
from project_runtime.manager import TaskManager
from project_runtime.model import AuthorityError, EvidenceError, TransitionError

CHECK = {"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "code.py"], "covers": [0]}


@pytest.fixture
def mgr(tmp_path):
    (tmp_path / "project" / "page").mkdir(parents=True)
    (tmp_path / "project" / "people.json").write_text(json.dumps({"humans": ["shashi"], "agents": ["dev", "reviewer", "lead"]}))
    (tmp_path / "project" / "requirements.json").write_text("[]")
    (tmp_path / "project" / "page" / "index.html").write_text("<p>a</p>")
    (tmp_path / "ok.py").write_text("import sys\nsys.exit(0)\n")
    (tmp_path / "code.py").write_text("x = 1\n")
    t = [0]
    return TaskManager(tmp_path, lambda: t.__setitem__(0, t[0] + 1) or t[0])


def make(m, tid, stage="S0", checks=(CHECK,), **kw):
    m.create({"id": tid, "stage": stage, "title": tid, "acceptance": ["works"], "requirements": [], **kw}, "system")
    if checks:
        m.set_checks(tid, list(checks), "lead")


def submitted(m, tid):
    m.refresh()
    m.start(tid, "dev")
    m.submit(tid, "dev")


def completed(m, tid, **kw):
    make(m, tid, **kw)
    submitted(m, tid)
    m.add_code_review(tid, "reviewer", True, "fine")
    assert m.verify(tid, "runner")["completed"]


def ui_completed(m, tid):
    make(m, tid, checks=({**CHECK, "inputs": ["ok.py", "project/page/index.html"]},))
    submitted(m, tid)
    m.add_code_review(tid, "reviewer", True, "fine")
    m.add_visual_check(tid, "reviewer", True, "opened the page; the change is visible and right")
    assert m.verify(tid, "runner")["completed"]


def publish(m):
    path = m.root / "published.json"
    path.write_text(json.dumps(dashboard.snapshot(m.root)))
    return path


# ---------------------------------------------------------------- 1. every task is reviewed
@pytest.mark.parametrize("kw", [{"stage": "S0"}, {"kind": "docs"}, {"kind": "research"}, {"legacy": True},
                                {"review_required": False}])
def test_every_kind_of_task_needs_an_independent_review(mgr, kw):
    make(mgr, "T1", **kw)
    submitted(mgr, "T1")
    report = mgr.verify("T1", "runner")
    assert not report["completed"] and report["review_missing"]


def test_only_tasks_finished_before_the_policy_are_exempt_and_reopening_ends_that(mgr):
    make(mgr, "T1")
    (mgr.root / "project" / "policy.json").write_text(json.dumps({"exempt_completed": {"T1": 0}}))
    submitted(mgr, "T1")
    assert mgr.verify("T1", "runner")["review_missing"]  # exemption covers finished tasks only
    mgr.store.put({**mgr.get("T1"), "status": "completed", "completed_at": 1}, event="completed", actor="runner")
    assert mgr.review_ok(mgr.get("T1"))
    mgr.reopen("T1", "lead", "change")
    mgr.submit("T1", "dev")
    assert mgr.verify("T1", "runner")["review_missing"]


# ---------------------------------------------------------------- 3. every task is tested
def test_a_task_without_a_passing_test_run_cannot_complete(mgr):
    make(mgr, "T1", checks=())
    mgr.refresh()
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev", ["code.py"])
    mgr.add_review("T1", "reviewer", 0, True, "looks right")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    report = mgr.verify("T1", "runner")
    assert not report["completed"] and report["test_missing"]


# ---------------------------------------------------------------- 2. serious findings
def test_a_review_with_open_serious_findings_cannot_pass(mgr):
    make(mgr, "T1")
    submitted(mgr, "T1")
    with pytest.raises(EvidenceError, match="serious"):
        mgr.add_code_review("T1", "reviewer", True, "one bad bug", serious=1)
    mgr.add_code_review("T1", "reviewer", False, "one bad bug", serious=1)
    assert mgr.verify("T1", "runner")["review_missing"]


def test_after_a_rejection_the_files_must_change_before_a_pass(mgr):
    make(mgr, "T1")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", False, "bad", serious=1)
    with pytest.raises(EvidenceError, match="unchanged"):
        mgr.add_code_review("T1", "reviewer", True, "second thoughts")
    (mgr.root / "code.py").write_text("x = 2\n")
    mgr.add_code_review("T1", "reviewer", True, "fixed")
    assert mgr.verify("T1", "runner")["completed"]


def test_a_fix_after_a_passing_review_needs_another_review(mgr):
    make(mgr, "T1")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    (mgr.root / "code.py").write_text("x = 3\n")
    assert mgr.verify("T1", "runner")["review_missing"]


# ---------------------------------------------------------------- 3. UI changes are looked at
def test_a_ui_change_needs_an_independent_visual_check(mgr):
    make(mgr, "T1", checks=({**CHECK, "inputs": ["ok.py", "project/page/index.html"]},))
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["visual_missing"]
    with pytest.raises(AuthorityError):
        mgr.add_visual_check("T1", "dev", True, "looks fine to me")
    mgr.add_visual_check("T1", "reviewer", False, "button missing")
    assert mgr.verify("T1", "runner", run_checks=False)["visual_missing"]
    (mgr.root / "project" / "page" / "index.html").write_text("<p>b</p>")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    mgr.add_visual_check("T1", "reviewer", True, "visible and right")
    assert mgr.verify("T1", "runner")["completed"]


# ---------------------------------------------------------------- 4. dependents wait
def test_dependents_wait_for_the_visual_check_after_the_final_sync(mgr):
    ui_completed(mgr, "UI")
    make(mgr, "NEXT", deps=["UI"])
    make(mgr, "LATER", stage="S1")
    mgr.refresh()
    assert mgr.get("NEXT")["status"] == "not_started" and mgr.get("LATER")["status"] == "not_started"
    with pytest.raises(TransitionError):
        mgr.start("NEXT", "dev")
    path = publish(mgr)
    visual.record_dashboard_check(mgr, "reviewer", True, "opened the published page", path)
    mgr.refresh()
    assert mgr.get("NEXT")["status"] == "ready"


def test_the_final_check_refuses_a_stale_snapshot_and_a_dependent_author(mgr):
    make(mgr, "OTHER")
    path = publish(mgr)
    ui_completed(mgr, "UI")
    with pytest.raises(EvidenceError, match="match"):
        visual.record_dashboard_check(mgr, "reviewer", True, "looked", path)
    with pytest.raises(AuthorityError):
        visual.record_dashboard_check(mgr, "lead", True, "looked", publish(mgr))
    visual.record_dashboard_check(mgr, "reviewer", False, "wrong figures", publish(mgr))
    assert mgr.final_check_pending(mgr.get("UI"))


def test_dashboard_status_is_complete_only_when_the_current_records_were_seen(mgr):
    ui_completed(mgr, "UI")
    assert not visual.status(mgr)["fully_verified"]
    visual.record_dashboard_check(mgr, "reviewer", True, "seen", publish(mgr))
    assert not visual.status(mgr)["fully_verified"]  # that check changed what the page must show: sync once more
    visual.record_dashboard_check(mgr, "reviewer", True, "seen after the final sync", publish(mgr))
    assert visual.status(mgr)["fully_verified"]
    make(mgr, "NEW")
    assert not visual.status(mgr)["fully_verified"]


def test_a_task_cannot_complete_while_a_dependency_is_reopened(mgr):
    completed(mgr, "A")
    make(mgr, "B", deps=["A"])
    submitted(mgr, "B")
    mgr.add_code_review("B", "reviewer", True, "fine")
    mgr.reopen("A", "lead", "found a bug")
    report = mgr.verify("B", "runner")
    assert not report["completed"] and report["deps_open"] == ["A"]


# ---------------------------------------------------------------- approvals cover what was approved
def approved_once(m):
    make(m, "T1", approval_required=True)
    submitted(m, "T1")
    m.add_code_review("T1", "reviewer", True, "fine")
    m.verify("T1", "runner")
    m.approve("T1", "shashi")


def again(m):
    m.submit("T1", "dev")
    m.add_code_review("T1", "reviewer", True, "fine")
    return m.verify("T1", "runner")


def test_an_old_approval_never_completes_changed_work(mgr):
    approved_once(mgr)
    mgr.reopen("T1", "lead", "change")
    (mgr.root / "code.py").write_text("x = 9\n")
    assert again(mgr)["status"] == "awaiting_approval"


def test_reopening_alone_asks_for_a_new_approval(mgr):
    approved_once(mgr)
    mgr.reopen("T1", "lead", "second look")
    assert again(mgr)["status"] == "awaiting_approval"


def test_an_approval_recorded_without_a_snapshot_does_not_count(mgr):
    make(mgr, "T1", approval_required=True)
    mgr.approvals.record("task:T1", "shashi", "approved")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "awaiting_approval"
