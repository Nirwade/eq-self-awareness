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


# ---------------------------------------------------------------- findings of the independent review (EV-000204)
@pytest.mark.parametrize("trick", ["add_artifact", "add_input", "drop_input"])
def test_s1_changing_the_file_list_is_not_a_fix(mgr, trick):
    (mgr.root / "extra.py").write_text("y = 1\n")
    make(mgr, "T1")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", False, "bad", serious=1)
    if trick == "add_artifact":
        mgr.store.put({**mgr.get("T1"), "artifacts": ["notes.md"]}, event="artifact_added", actor="dev")
    else:
        inputs = ["ok.py", "code.py", "extra.py"] if trick == "add_input" else ["ok.py"]
        mgr.set_checks("T1", [{**CHECK, "inputs": inputs}], "lead")
    with pytest.raises(EvidenceError, match="unchanged"):
        mgr.add_code_review("T1", "reviewer", True, "fine now")


def test_s2_checks_cannot_be_redefined_on_a_finished_task_or_by_strangers(mgr):
    ui_completed(mgr, "UI")
    with pytest.raises(TransitionError, match="reopen"):
        mgr.set_checks("UI", [CHECK], "lead")
    make(mgr, "T2")
    with pytest.raises(AuthorityError):
        mgr.set_checks("T2", [], "stranger")


def test_s2_a_ui_file_once_named_keeps_needing_a_visual_check(mgr):
    make(mgr, "T1", checks=({**CHECK, "inputs": ["ok.py", "project/page/index.html"]},))
    mgr.set_checks("T1", [CHECK], "lead")
    assert mgr.needs_visual(mgr.get("T1"))
    assert "project/page/index.html" in mgr._review_inputs(mgr.get("T1"))


def test_s3_only_reopen_leaves_completed(mgr):
    approved_once(mgr)
    with pytest.raises(TransitionError):
        mgr.start("T1", "dev")
    with pytest.raises(TransitionError):
        mgr.request_changes("T1", "shashi", "again")
    assert mgr.approvals.latest("task:T1")["decision"] == "approved" and mgr.get("T1")["status"] == "completed"


@pytest.mark.parametrize("how", ["files_changed", "recheck_failed", "grand_dependency_reopened"])
def test_s4_a_dependency_counts_only_while_it_is_verified(mgr, how):
    completed(mgr, "A")
    completed(mgr, "B", deps=["A"])
    make(mgr, "C", deps=["B"])
    if how == "files_changed":
        (mgr.root / "code.py").write_text("x = 7\n")
    elif how == "recheck_failed":
        (mgr.root / "ok.py").write_text("import sys\nsys.exit(1)\n")
        mgr.recheck("A", "runner")
    else:
        mgr.reopen("A", "lead", "bug")
    mgr.refresh()
    assert mgr.get("C")["status"] == "not_started"


@pytest.mark.parametrize("spelling", ["./project/page/index.html", "project//page/index.html",
                                      "project/Page/index.html", "ABSOLUTE", "."])
def test_s5_ui_files_are_recognised_however_the_path_is_written(mgr, spelling):
    path = str(mgr.root / "project" / "page" / "index.html") if spelling == "ABSOLUTE" else spelling
    make(mgr, "T1", checks=({**CHECK, "inputs": ["ok.py", path]},))
    assert mgr.needs_visual(mgr.get("T1"))


def test_s6_every_defined_check_must_pass_even_when_results_are_reused(mgr):
    (mgr.root / "bad.py").write_text("import sys\nsys.exit(1)\n")
    make(mgr, "T1", checks=(CHECK, {"tool": "script", "args": ["bad.py"], "inputs": ["bad.py"], "covers": [0]}))
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "failed"
    mgr.retry("T1", "dev")
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev")
    report = mgr.verify("T1", "runner", run_checks=False)
    assert not report["completed"] and report["test_missing"]


@pytest.mark.parametrize("change", ["reopen", "files", "criterion"])
def test_s7_a_criterion_confirmation_covers_only_what_was_confirmed(mgr, change):
    mgr.create({"id": "T1", "stage": "S0", "title": "T1", "acceptance": ["works", "looks right"], "requirements": []}, "system")
    mgr.set_checks("T1", [CHECK], "lead")
    submitted(mgr, "T1")
    mgr.add_review("T1", "reviewer", 1, True, "saw it")
    if change == "reopen":
        mgr.reopen("T1", "lead", "again")
        mgr.submit("T1", "dev")
    elif change == "files":
        (mgr.root / "code.py").write_text("x = 8\n")
    else:
        mgr.amend_acceptance("T1", ["works", "does something else"], "lead", "changed")
    assert not mgr.coverage(mgr.get("T1"))[1]["covered"]


@pytest.mark.parametrize("change", ["reopen", "criterion"])
def test_a_code_review_does_not_survive_a_reopen_or_new_criteria(mgr, change):
    make(mgr, "T1")
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    if change == "reopen":
        mgr.reopen("T1", "lead", "again")
    else:
        mgr.amend_acceptance("T1", ["works", "more"], "lead", "added")
    assert not mgr.review_ok(mgr.get("T1"))


def test_dashboard_does_not_call_unverified_work_verified(mgr):
    ui_completed(mgr, "UI")
    row = next(t for t in dashboard.snapshot(mgr.root)["tasks"] if t["id"] == "UI")
    assert not row["verified"] and row["visual"] == "final check pending" and "None (verified)" not in row["next_action"]


# ---------------------------------------------------------------- findings of the second independent review (EV-000233)
@pytest.mark.parametrize("redefined", [[{**CHECK, "args": ["ok.py", "-x"]}], []])
def test_redefining_the_checks_needs_a_new_review(mgr, redefined):
    make(mgr, "T1")
    submitted(mgr, "T1")
    mgr.evidence.run_check("T1", CHECK)
    mgr.add_code_review("T1", "reviewer", True, "fine")
    mgr.set_checks("T1", redefined, "dev")
    assert not mgr.review_ok(mgr.get("T1"))
    assert not mgr.verify("T1", "runner")["completed"]


def test_an_approval_does_not_count_again_for_changed_files(mgr):
    approved_once(mgr)
    make(mgr, "T2", deps=["T1"])
    (mgr.root / "code.py").write_text("x = 9\n")
    mgr.recheck("T1", "runner")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    mgr.refresh()
    t = mgr.get("T1")
    assert not mgr.approval_ok(t) and not mgr.is_verified(t) and mgr.get("T2")["status"] == "not_started"
    mgr.reopen("T1", "lead", "new files need a new approval")
    mgr.submit("T1", "dev")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "awaiting_approval"
    mgr.approve("T1", "shashi")
    mgr.refresh()
    assert mgr.get("T2")["status"] == "ready"


def test_a_later_ui_change_needs_a_new_final_dashboard_check(mgr):
    ui_completed(mgr, "UI")
    make(mgr, "T2", deps=["UI"])
    visual.record_dashboard_check(mgr, "reviewer", True, "seen", publish(mgr))
    mgr.refresh()
    assert mgr.get("T2")["status"] == "ready"
    (mgr.root / "project" / "page" / "index.html").write_text("<p>changed</p>")
    mgr.recheck("UI", "runner")
    mgr.add_code_review("UI", "reviewer", True, "fine")
    mgr.add_visual_check("UI", "reviewer", True, "seen")
    mgr.refresh()
    assert mgr.final_check_pending(mgr.get("UI")) and mgr.get("T2")["status"] == "not_started"
    visual.record_dashboard_check(mgr, "reviewer", True, "seen again", publish(mgr))
    mgr.refresh()
    assert mgr.get("T2")["status"] == "ready"


def test_a_check_cannot_read_files_outside_the_project(mgr):
    make(mgr, "T1", checks=())
    with pytest.raises(EvidenceError, match="outside"):
        mgr.set_checks("T1", [{**CHECK, "inputs": ["../elsewhere.py"]}], "lead")


def test_a_human_can_request_changes_before_the_task_awaits_approval(mgr):
    make(mgr, "T1")
    submitted(mgr, "T1")
    assert mgr.request_changes("T1", "shashi", "redo")["status"] == "in_progress"


# ---------------------------------------------------------------- findings of the third independent review (EV-000265)
def swap_run_restore(m, loosened, original=CHECK):
    for checks in ([loosened], [original]):
        m.set_checks("T1", checks, "dev")
        report = m.verify("T1", "runner")
        if m.get("T1")["status"] == "failed":
            m.retry("T1", "dev")
            m.start("T1", "dev")
            m.submit("T1", "dev")
    return report


@pytest.mark.parametrize("review_first", [True, False])
def test_results_from_another_check_definition_do_not_count(mgr, review_first):
    mgr.create({"id": "T1", "stage": "S0", "title": "T1", "acceptance": ["works", "also"], "requirements": []}, "system")
    mgr.set_checks("T1", [CHECK], "lead")
    submitted(mgr, "T1")
    if review_first:
        mgr.add_code_review("T1", "reviewer", True, "fine")
    swap_run_restore(mgr, {**CHECK, "covers": [0, 1]})
    if not review_first:
        mgr.add_code_review("T1", "reviewer", True, "fine")
    report = mgr.verify("T1", "runner")
    assert not report["completed"] and not mgr.coverage(mgr.get("T1"))[1]["covered"]


def test_a_check_that_never_passed_cannot_borrow_a_loosened_run(mgr):
    (mgr.root / "test_skip.py").write_text("import pytest\n\ndef test_a():\n    pytest.skip('x')\n")
    strict = {"tool": "pytest", "args": ["test_skip.py"], "covers": [0], "no_skips": True}
    make(mgr, "T1", checks=(strict,))
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "failed"
    mgr.retry("T1", "dev")
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev")
    mgr.set_checks("T1", [{**strict, "no_skips": False}], "dev")
    mgr.evidence.run_check("T1", mgr.get("T1")["checks"][0])
    mgr.set_checks("T1", [strict], "dev")
    report = mgr.verify("T1", "runner", run_checks=False)
    assert not report["completed"]


def test_two_checks_with_one_command_cannot_hide_each_other(mgr):
    (mgr.root / "test_skip.py").write_text("import pytest\n\ndef test_a():\n    pytest.skip('x')\n")
    loose = {"tool": "pytest", "args": ["test_skip.py"], "covers": [0]}
    make(mgr, "T1", checks=({**loose, "no_skips": True}, loose))
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "failed"
    mgr.retry("T1", "dev")
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev")
    assert not mgr.verify("T1", "runner", run_checks=False)["completed"]


def changed_and_rechecked(m, text, review=True):
    (m.root / "project" / "page" / "index.html").write_text(text)
    m.recheck("UI", "runner")
    if review:
        m.add_code_review("UI", "reviewer", True, "fine")
        m.add_visual_check("UI", "reviewer", True, "seen")


def test_only_the_last_final_check_counts(mgr):
    ui_completed(mgr, "UI")
    visual.record_dashboard_check(mgr, "reviewer", True, "saw A", publish(mgr))
    changed_and_rechecked(mgr, "<p>B</p>")
    visual.record_dashboard_check(mgr, "reviewer", True, "saw B", publish(mgr))
    changed_and_rechecked(mgr, "<p>a</p>")
    assert mgr.final_check_pending(mgr.get("UI"))


def test_a_final_check_made_before_the_re_review_does_not_count(mgr):
    ui_completed(mgr, "UI")
    visual.record_dashboard_check(mgr, "reviewer", True, "saw A", publish(mgr))
    changed_and_rechecked(mgr, "<p>B</p>", review=False)
    visual.record_dashboard_check(mgr, "reviewer", True, "saw B early", publish(mgr))
    changed_and_rechecked(mgr, "<p>B</p>")
    assert mgr.final_check_pending(mgr.get("UI"))


# ---------------------------------------------------------------- findings of the fourth independent review (EV-000299)
def released(m, tid="T2"):
    m.refresh()
    return m.get(tid)["status"] == "ready"


def test_a_later_rejected_final_check_holds_dependents_again(mgr):
    ui_completed(mgr, "UI")
    make(mgr, "T2", deps=["UI"])
    visual.record_dashboard_check(mgr, "reviewer", True, "seen", publish(mgr))
    assert released(mgr)
    visual.record_dashboard_check(mgr, "reviewer", False, "the figures are wrong", publish(mgr))
    assert mgr.final_check_pending(mgr.get("UI")) and not mgr.is_verified(mgr.get("UI")) and not released(mgr)
    visual.record_dashboard_check(mgr, "reviewer", True, "fixed", publish(mgr))
    assert released(mgr)


def test_a_new_visual_check_needs_a_new_final_check(mgr):
    ui_completed(mgr, "UI")
    make(mgr, "T2", deps=["UI"])
    visual.record_dashboard_check(mgr, "reviewer", True, "seen", publish(mgr))
    mgr.add_visual_check("UI", "reviewer", False, "button missing")
    assert not released(mgr)
    mgr.add_visual_check("UI", "reviewer", True, "second look")
    assert mgr.final_check_pending(mgr.get("UI")) and not released(mgr)
    visual.record_dashboard_check(mgr, "reviewer", True, "seen again", publish(mgr))
    assert released(mgr)
