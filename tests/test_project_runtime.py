"""The project execution system enforces its own rules: no completion without independent evidence."""

import hashlib
import json

import pytest

from project_runtime import dashboard, trace
from project_runtime.evidence import spec_digest
from project_runtime.manager import TaskManager
from project_runtime.model import AuthorityError, EvidenceError, TransitionError
from project_runtime.store import JsonlLog


class Clock:
    def __init__(self):
        self.t = 1_000

    def __call__(self):
        self.t += 1
        return self.t


@pytest.fixture
def root(tmp_path):
    (tmp_path / "project").mkdir()
    (tmp_path / "project" / "people.json").write_text(json.dumps(
        {"humans": ["shashi"], "agents": ["dev", "rev", "dev2", "reviewer"]}))
    (tmp_path / "ok.py").write_text("import sys\nsys.exit(0)\n")
    (tmp_path / "bad.py").write_text("import sys\nsys.exit(1)\n")
    (tmp_path / "code.py").write_text("x = 1\n")
    return tmp_path


@pytest.fixture
def mgr(root):
    return TaskManager(root, Clock())


def task(tid, **kw):
    base = {"id": tid, "stage": "S0", "title": f"task {tid}", "acceptance": ["it works"], "requirements": ["R-1"]}
    base.update(kw)
    return base


OK = {"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "code.py"], "covers": [0]}
BAD = {"tool": "script", "args": ["bad.py"], "inputs": ["bad.py"], "covers": [0]}


def run_to_verification(m, tid, agent="dev"):
    m.refresh()
    m.start(tid, agent)
    m.submit(tid, agent)
    if m.get(tid).get("checks"):
        review(m, tid)


def review(m, tid):
    m.add_code_review(tid, "reviewer", True, "read it; fine")


# ---------------------------------------------------------------- storage
def test_log_is_append_only_and_latest_wins(root):
    log = JsonlLog(root / "x.jsonl")
    log.append({"id": "a", "v": 1})
    log.append({"id": "a", "v": 2})
    assert [r["v"] for r in log.read()] == [1, 2]
    (root / "bad.jsonl").write_text("{not json}\n")
    with pytest.raises(ValueError):
        JsonlLog(root / "bad.jsonl").read()


def test_every_change_is_recorded_with_actor_and_time(mgr):
    mgr.create(task("T1"), "system")
    run_to_verification(mgr, "T1")
    hist = mgr.store.history("T1")
    assert [h["event"] for h in hist] == ["created", "released", "started", "submitted"]
    assert all(h["actor"] and h["at"] for h in hist)


# ---------------------------------------------------------------- dependencies
def test_task_is_not_ready_until_dependencies_complete(mgr):
    mgr.create(task("A", checks=[OK]), "system")
    mgr.create(task("B", deps=["A"]), "system")
    mgr.refresh()
    assert mgr.get("B")["status"] == "not_started"
    with pytest.raises(TransitionError):
        mgr.start("B", "dev")
    run_to_verification(mgr, "A")
    assert mgr.verify("A", "runner")["completed"]
    assert "B" in mgr.refresh()
    assert mgr.get("B")["status"] == "ready"


def test_prerequisite_approval_gates_release(mgr):
    mgr.create(task("A", prerequisites=["design-pack"]), "system")
    assert mgr.refresh() == []
    mgr.approvals.record("design-pack", "shashi", "approved", note="chat")
    assert mgr.refresh() == ["A"]


def test_illegal_transitions_are_refused(mgr):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    with pytest.raises(TransitionError):
        mgr.retry("A", "dev")
    mgr.create(task("C"), "system")
    mgr.cancel("C", "dev", "not needed")
    with pytest.raises(TransitionError):
        mgr.block("C", "dev", "x")


def test_unknown_agent_cannot_start(mgr):
    mgr.create(task("A"), "system")
    mgr.refresh()
    with pytest.raises(AuthorityError):
        mgr.start("A", "stranger")


# ---------------------------------------------------------------- evidence rules
def test_no_completion_without_evidence(mgr):
    mgr.create(task("A"), "system")  # no checks defined
    run_to_verification(mgr, "A")
    rep = mgr.verify("A", "runner")
    assert not rep["completed"] and mgr.get("A")["status"] == "awaiting_verification"
    assert [c["covered"] for c in rep["coverage"]] == [False]


def test_runner_evidence_completes_and_is_recorded(mgr, root):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    rep = mgr.verify("A", "runner")
    assert rep["completed"]
    ev = next(e for e in mgr.evidence.for_task("A") if e["kind"] == "check")
    assert ev["produced_by"] == "runner:script" and ev["exit_code"] == 0 and ev["ok"]
    assert hashlib.sha256((root / ev["path"]).read_bytes()).hexdigest() == ev["sha256"]
    assert mgr.is_verified(mgr.get("A"))


def test_every_criterion_must_be_covered(mgr):
    mgr.create(task("A", acceptance=["one", "two"], checks=[OK]), "system")  # OK covers only criterion 0
    run_to_verification(mgr, "A")
    rep = mgr.verify("A", "runner")
    assert not rep["completed"]
    assert [c["covered"] for c in rep["coverage"]] == [True, False]


def test_failing_check_fails_the_task_and_three_failures_escalate(mgr):
    mgr.create(task("A", checks=[BAD]), "system")
    for attempt in (1, 2):
        run_to_verification(mgr, "A") if attempt == 1 else (mgr.retry("A", "dev"), mgr.start("A", "dev"), mgr.submit("A", "dev"))
        mgr.verify("A", "runner")
        assert mgr.get("A")["status"] == "failed" and mgr.get("A")["attempts"] == attempt
    mgr.retry("A", "dev"); mgr.start("A", "dev"); mgr.submit("A", "dev")
    mgr.verify("A", "runner")
    t = mgr.get("A")
    assert t["status"] == "blocked" and t["escalated"] and t["attempts"] == 3
    with pytest.raises(AuthorityError):
        mgr.unblock("A", "dev")
    assert mgr.unblock("A", "shashi")["status"] == "ready"


def test_stale_evidence_does_not_count(mgr, root):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    assert mgr.verify("A", "runner")["completed"]
    (root / "code.py").write_text("x = 2\n")  # an input the check depended on changed
    assert not mgr.is_verified(mgr.get("A"))
    assert not mgr.coverage(mgr.get("A"))[0]["covered"]


def test_tampered_evidence_file_does_not_count(mgr, root):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    ev = next(e for e in mgr.evidence.for_task("A") if e["kind"] == "check")
    (root / ev["path"]).write_text("forged\n")
    assert not mgr.is_verified(mgr.get("A"))


def test_assignee_cannot_vouch_for_own_work(mgr):
    mgr.create(task("A", checks=[{**OK, "covers": []}]), "system")  # a test run that covers no criterion
    run_to_verification(mgr, "A", "dev")
    mgr.evidence.run_check("A", mgr.get("A")["checks"][0])
    with pytest.raises(EvidenceError):
        mgr.add_review("A", "dev", 0, True, "looks fine to me")
    mgr.evidence.add("A", kind="review", produced_by="dev", ok=True, name="self.txt", data="done", covers=[0])
    assert not mgr.coverage(mgr.get("A"))[0]["covered"]  # forged self-review is ignored
    mgr.add_review("A", "rev", 0, True, "independently read and ran it")
    assert mgr.verify("A", "rev", run_checks=False)["completed"]


def test_a_later_failing_run_overrides_an_earlier_pass(mgr, root):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    mgr.evidence.add("A", kind="check", produced_by="runner:script", ok=False, name="s.txt", data="x", covers=[0],
                     command=OK_COMMAND, inputs=["ok.py", "code.py"], context=spec_digest(OK))
    assert not mgr.coverage(mgr.get("A"))[0]["covered"]


OK_COMMAND = "script ok.py"


def test_skipped_tests_do_not_count_when_skips_are_not_accepted(mgr, root):
    (root / "test_skip.py").write_text("import pytest\n\ndef test_x():\n    pytest.skip('no')\n")
    mgr.create(task("A", checks=[{"tool": "pytest", "args": ["test_skip.py"], "covers": [0], "no_skips": True}]), "system")
    run_to_verification(mgr, "A")
    assert not mgr.verify("A", "runner")["completed"]


def test_script_checks_must_stay_inside_the_project(mgr):
    with pytest.raises(EvidenceError):
        mgr.evidence.run_check("A", {"tool": "script", "args": ["../outside.py"]})
    with pytest.raises(EvidenceError):
        mgr.evidence.run_check("A", {"tool": "bash", "args": ["-c", "ls"]})


# ---------------------------------------------------------------- approvals
def test_only_a_human_can_approve_and_approval_is_a_gate(mgr):
    mgr.create(task("A", checks=[OK], approval_required=True), "system")
    run_to_verification(mgr, "A")
    rep = mgr.verify("A", "runner")
    assert rep["status"] == "awaiting_approval" and not rep["completed"]
    with pytest.raises(AuthorityError):
        mgr.approve("A", "dev")
    assert mgr.get("A")["status"] == "awaiting_approval"
    assert mgr.approve("A", "shashi", "ok", source="dashboard")["status"] == "completed"
    assert mgr.approvals.latest("task:A")["source"] == "dashboard"


def test_approval_cannot_complete_a_task_whose_evidence_went_stale(mgr, root):
    mgr.create(task("A", checks=[OK], approval_required=True), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    (root / "code.py").write_text("x = 99\n")
    with pytest.raises(EvidenceError):
        mgr.approve("A", "shashi")


def test_changes_requested_returns_the_task_to_work(mgr):
    mgr.create(task("A", checks=[OK], approval_required=True), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    assert mgr.request_changes("A", "shashi", "please revise")["status"] == "in_progress"


def test_reopen_needs_a_reason_and_clears_verification(mgr):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    with pytest.raises(ValueError):
        mgr.reopen("A", "dev", "")
    t = mgr.reopen("A", "dev", "found a bug")
    assert t["status"] == "in_progress" and t["reopened"] == 1 and t["verified_by"] == []


# ---------------------------------------------------------------- traceability and dashboard
def write_reqs(root, reqs):
    (root / "project" / "requirements.json").write_text(json.dumps(reqs))


def req(rid, **kw):
    base = {"id": rid, "section": "P01", "text": "t", "type": "B", "modules": ["M01"], "tasks": ["T1"],
            "verification_text": "tests", "evidence_type": "P"}
    base.update(kw)
    return base


def test_trace_flags_missing_links(root, mgr):
    mgr.create(task("T1"), "system")
    mgr.create(task("ORPHAN"), "system")
    write_reqs(root, [req("R-1"), req("R-2", modules=[], tasks=[]), req("R-3", verification_text=" "), req("R-4", tasks=["NOPE"])])
    out = trace.check(root)["violations"]
    assert any("R-2: no module" in v for v in out) and any("R-2: no task" in v for v in out)
    assert any("R-3: no verification" in v for v in out)
    assert any("R-4: cites unknown task NOPE" in v for v in out)
    assert any("ORPHAN: task cites no requirement" in v for v in out)


def test_source_lock_detects_changes_to_the_original_plan(root):
    plan = root / "plan.md"
    plan.write_text("original")
    (root / "project" / "source.lock").write_text(f"{hashlib.sha256(b'original').hexdigest()}  plan.md\n")
    assert trace.source_lock_ok(root)[0]
    plan.write_text("edited")
    assert not trace.source_lock_ok(root)[0]


def test_dashboard_keeps_coverage_separate_from_verified_implementation(root, mgr):
    mgr.create(task("T1", checks=[OK], requirements=["R-1"]), "system")
    mgr.create(task("T2", requirements=["R-2"]), "system")
    write_reqs(root, [req("R-1", tasks=["T1"]), req("R-2", tasks=["T2"]), req("R-3", type="N", tasks=[])])
    snap = dashboard.snapshot(root)
    rt = snap["requirements_totals"]
    assert rt["coverage_mapped"] == 3 and rt["verification"].get("verified", 0) == 0  # mapped, but nothing verified yet
    run_to_verification(mgr, "T1")
    mgr.verify("T1", "runner")
    snap = dashboard.snapshot(root)
    by = {r["id"]: r for r in snap["requirements"]}
    assert by["R-1"]["verification_status"] == "verified" and by["R-2"]["verification_status"] == "unverified"
    assert by["R-3"]["implementation"] == "n/a"
    assert snap["totals"]["completed"] == 1 and snap["totals"]["remaining"] == 1 and snap["totals"]["verified"] == 1


def test_dashboard_shows_phase_active_task_and_next_action(root, mgr):
    mgr.create(task("T1", checks=[OK]), "system")
    mgr.create(task("T2", deps=["T1"]), "system")
    write_reqs(root, [req("R-1", tasks=["T1"]), req("R-2", tasks=["T2"])])
    mgr.refresh(); mgr.start("T1", "dev")
    snap = dashboard.snapshot(root)
    assert snap["current_phase"] == "S0"
    assert snap["active_tasks"][0]["id"] == "T1" and snap["active_tasks"][0]["assigned_agent"] == "dev"
    t2 = next(t for t in snap["tasks"] if t["id"] == "T2")
    assert t2["effective_status"] == "not_started" and "T1" in t2["next_action"]


# ---------------------------------------------------------------- stage gates
def test_a_later_stage_waits_for_the_previous_stage_to_complete(mgr):
    mgr.create(task("A", stage="S0", checks=[OK]), "system")
    mgr.create(task("B", stage="S1"), "system")
    mgr.refresh()
    assert mgr.get("B")["status"] == "not_started"
    assert any(d["id"] == "gate:S0" for d in mgr.deps_state(mgr.get("B")))
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    assert "B" in mgr.refresh()


def test_only_a_human_override_opens_a_closed_stage_gate(mgr):
    mgr.create(task("A", stage="S0"), "system")
    mgr.create(task("B", stage="S1"), "system")
    mgr.refresh()
    with pytest.raises(AuthorityError):
        mgr.approvals.record("gate-override:B", "dev", "approved")
    mgr.approvals.record("gate-override:B", "shashi", "approved", note="run alongside")
    assert "B" in mgr.refresh()


def test_a_task_released_in_error_is_held_back_visibly(mgr):
    mgr.create(task("A", stage="S0"), "system")
    mgr.create(task("B", stage="S1"), "system")
    mgr.store.put({**mgr.get("B"), "status": "ready"}, event="released", actor="system")  # simulate an old, wrong release
    mgr.refresh()
    assert mgr.get("B")["status"] == "not_started"
    assert mgr.store.history("B")[-1]["event"] == "held"


# ---------------------------------------------------------------- approvals, in detail
def test_approval_record_has_approver_decision_and_time(mgr):
    rec = mgr.approvals.record("task:X", "shashi", "approved", note="fine", source="dashboard")
    assert rec["approver"] == "shashi" and rec["decision"] == "approved" and rec["at"] and rec["approval_id"].startswith("AP-")
    with pytest.raises(ValueError):
        mgr.approvals.record("task:X", "shashi", "maybe")


def test_approval_of_one_task_never_approves_another(mgr):
    for tid in ("A", "B"):
        mgr.create(task(tid, checks=[OK], approval_required=True), "system")
        run_to_verification(mgr, tid, "dev" if tid == "A" else "dev2")
        mgr.verify(tid, "runner")
    mgr.approve("A", "shashi")
    assert mgr.get("A")["status"] == "completed" and mgr.get("B")["status"] == "awaiting_approval"
    assert not mgr.approvals.is_approved("task:B")


# ---------------------------------------------------------------- command line
def test_command_line_runs_the_lifecycle(root, mgr, capsys):
    from project_runtime.__main__ import main
    mgr.create(task("A", checks=[OK], approval_required=True), "system")
    write_reqs(root, [req("R-1", tasks=["A"])])
    base = ["--root", str(root)]
    assert main([*base, "list"]) == 0 and "A" in capsys.readouterr().out
    main([*base, "refresh"])
    assert main([*base, "start", "A", "--agent", "dev"]) == 0
    assert main([*base, "submit", "A", "--agent", "dev"]) == 0
    assert main([*base, "verify", "A"]) == 2  # no independent review yet
    (root / "review.md").write_text("read it; fine")
    assert main([*base, "code-review", "A", "--reviewer", "reviewer", "--ok", "yes", "--report", str(root / "review.md")]) == 0
    assert main([*base, "verify", "A"]) == 0
    assert main([*base, "approve", "A", "--approver", "dev"]) == 3  # refused: not a human
    assert main([*base, "approve", "A", "--approver", "shashi"]) == 0
    assert TaskManager(root).get("A")["status"] == "completed"
    capsys.readouterr()
    assert main([*base, "next"]) == 0


def test_recheck_refreshes_evidence_without_changing_status(mgr, root):
    mgr.create(task("A", checks=[OK]), "system")
    run_to_verification(mgr, "A")
    mgr.verify("A", "runner")
    (root / "code.py").write_text("x = 5\n")
    assert not mgr.is_verified(mgr.get("A"))
    mgr.recheck("A", "runner")
    assert not mgr.is_verified(mgr.get("A"))  # tests rerun, but the changed code has not been reviewed
    review(mgr, "A")
    assert mgr.is_verified(mgr.get("A")) and mgr.get("A")["status"] == "completed"


def test_acceptance_changes_are_recorded_with_a_reason(mgr):
    mgr.create(task("A", acceptance=["one", "two"]), "system")
    with pytest.raises(ValueError):
        mgr.amend_acceptance("A", ["one"], "dev", "")
    t = mgr.amend_acceptance("A", ["one"], "dev", "criterion two belongs to another task")
    assert t["acceptance"] == ["one"] and t["acceptance_before"] == ["one", "two"]
    assert mgr.store.history("A")[-1]["event"] == "acceptance_amended"


# ---------------------------------------------------------------- board: create, assign, move, evidence, inbox
from project_runtime import board


@pytest.fixture
def bmgr(root, mgr):
    (root / "project" / "people.json").write_text(json.dumps(
        {"humans": ["shashi"], "agents": ["lead", "dev", "dev2", "rev"], "leads": ["lead"], "dashboard_ids": {"u_human": "shashi"}}))
    write_reqs(root, [req("R-1", tasks=[])])
    return mgr


def spec(**kw):
    base = {"title": "New thing", "stage": "S0", "acceptance": ["it works"]}
    base.update(kw)
    return base


def test_create_task_needs_a_criterion_and_validates_links(bmgr):
    with pytest.raises(ValueError):
        board.create_task(bmgr, spec(acceptance=[]), "lead")
    with pytest.raises(ValueError):
        board.create_task(bmgr, spec(requirements=["R-NOPE"]), "lead")
    with pytest.raises(ValueError):
        board.create_task(bmgr, spec(deps=["NOPE"]), "lead")
    with pytest.raises(AuthorityError):
        board.create_task(bmgr, spec(), "stranger")
    t = board.create_task(bmgr, spec(requirements=["R-1"]), "lead")
    assert t["id"] == "T-A-001" and not t["adhoc"] and t["created_by"] == "lead"
    assert board.create_task(bmgr, spec(), "shashi")["id"] == "T-A-002"
    assert bmgr.get("T-A-002")["adhoc"]


def test_who_can_assign_whom(bmgr):
    bmgr.create(task("A"), "system")
    with pytest.raises(AuthorityError):
        board.assign(bmgr, "A", "dev", "dev2")  # an agent cannot hand work to another agent
    assert board.assign(bmgr, "A", "dev", "dev")["assigned_agent"] == "dev"  # but can take unassigned work
    with pytest.raises(AuthorityError):
        board.assign(bmgr, "A", "dev2", "dev2")  # not if it is already taken
    assert board.assign(bmgr, "A", "lead", "dev2")["assigned_agent"] == "dev2"  # the lead can
    assert board.assign(bmgr, "A", "shashi", "shashi")["assigned_agent"] == "shashi"  # a human can


def test_moves_follow_the_rules_and_done_needs_verification(bmgr):
    bmgr.create(task("A", checks=[OK]), "system")
    bmgr.refresh()
    r = board.move(bmgr, "A", "in_progress", "dev")
    assert not r["ok"] and "assign" in r["message"]
    board.assign(bmgr, "A", "lead", "dev")
    assert board.move(bmgr, "A", "in_progress", "dev2")["ok"] is False  # not the assignee
    assert board.move(bmgr, "A", "in_progress", "dev")["column"] == "in_progress"
    assert not board.move(bmgr, "A", "done", "dev")["ok"]  # cannot skip In Review
    assert board.move(bmgr, "A", "in_review", "dev")["column"] == "in_review"
    refused = board.move(bmgr, "A", "done", "dev")
    assert not refused["ok"] and "review" in refused["message"]
    review(bmgr, "A")
    assert board.move(bmgr, "A", "done", "dev")["column"] == "done"  # the runner's evidence verifies it
    assert bmgr.is_verified(bmgr.get("A"))


def test_done_is_refused_without_evidence_and_with_reasons(bmgr):
    bmgr.create(task("A"), "system")  # no checks defined
    bmgr.refresh()
    board.assign(bmgr, "A", "lead", "dev")
    board.move(bmgr, "A", "in_progress", "dev")
    board.move(bmgr, "A", "in_review", "dev")
    r = board.move(bmgr, "A", "done", "shashi")
    assert not r["ok"] and "without independent passing evidence" in r["message"]
    assert bmgr.get("A")["status"] == "awaiting_verification"


def test_only_a_human_moves_an_approval_task_to_done(bmgr):
    bmgr.create(task("A", checks=[OK], approval_required=True), "system")
    bmgr.refresh()
    board.assign(bmgr, "A", "lead", "dev")
    for col in ("in_progress", "in_review"):
        board.move(bmgr, "A", col, "dev")
    review(bmgr, "A")
    assert board.move(bmgr, "A", "done", "dev")["status"] == "awaiting_approval"
    r = board.move(bmgr, "A", "done", "dev")
    assert not r["ok"] and "human" in r["message"]
    assert board.move(bmgr, "A", "done", "shashi")["column"] == "done"


def test_blocking_needs_a_reason_and_unblocking_returns_to_new(bmgr):
    bmgr.create(task("A"), "system")
    bmgr.refresh()
    assert not board.move(bmgr, "A", "blocked", "dev")["ok"]
    assert board.move(bmgr, "A", "blocked", "dev", "waiting for a decision")["column"] == "blocked"
    assert board.move(bmgr, "A", "new", "lead")["column"] == "new"
    assert not board.move(bmgr, "A", "new", "lead")["ok"] is False  # already there is fine


def test_submitted_evidence_is_visible_but_never_counts_by_itself(bmgr):
    bmgr.create(task("A"), "system")
    bmgr.refresh()
    board.assign(bmgr, "A", "lead", "dev")
    board.move(bmgr, "A", "in_progress", "dev")
    with pytest.raises(AuthorityError):
        board.submit_evidence(bmgr, "A", "dev2", "note", "x", "not my task")
    out = board.submit_evidence(bmgr, "A", "dev", "result", "out.txt", "all green on my machine")
    assert out["counts_toward_completion"] is False
    assert bmgr.evidence.for_task("A") and not bmgr.coverage(bmgr.get("A"))[0]["covered"]


def test_inbox_rows_are_applied_through_the_rules(bmgr):
    rows = [
        {"id": "r1", "status": "new", "kind": "create_task", "by": "u_human", "via": "page", "text": "",
         "payload": {"title": "From the page", "stage": "S0", "acceptance": "first\nsecond", "assignee": "dev"}},
        {"id": "r2", "status": "new", "kind": "approve", "task": "T-A-001", "by": "someone", "via": "tool", "actor": "dev", "text": "forged"},
        {"id": "r3", "status": "new", "kind": "approve", "task": "T-A-001", "by": "u_human", "via": "page", "text": "ok"},
        {"id": "r4", "status": "new", "kind": "move", "task": "T-A-001", "by": "u_human", "via": "page", "payload": {"column": "done"}},
        {"id": "r5", "status": "new", "kind": "comment", "task": "T-A-001", "text": "hi"},
        {"id": "r6", "status": "handled", "kind": "comment", "task": "T-A-001", "text": "already done"},
    ]
    res = {r["id"]: r for r in board.apply_inbox(bmgr, rows)}
    assert res["r1"]["status"] == "handled" and "T-A-001" in res["r1"]["reply"]
    assert res["r2"]["status"] == "refused" and "human-origin" in res["r2"]["reply"]
    assert res["r3"]["status"] == "refused"  # not awaiting approval: the rules still apply to a human
    assert res["r4"]["status"] == "refused" and "Done is reached only through" in res["r4"]["reply"]
    assert res["r5"]["status"] == "refused" and "does not identify" in res["r5"]["reply"]
    assert "r6" not in res  # handled rows are skipped
    assert bmgr.get("T-A-001")["assigned_agent"] == "dev"


def test_adhoc_tasks_are_not_trace_violations_but_are_reported(bmgr, root):
    board.create_task(bmgr, spec(), "lead")
    out = trace.check(root)
    assert out["adhoc_tasks"] == ["T-A-001"]
    assert not any("T-A-001" in v for v in out["violations"])


def test_dashboard_shows_board_columns_and_task_requirement_links(bmgr, root):
    board.create_task(bmgr, spec(requirements=["R-1"], assignee="dev"), "lead")
    snap = dashboard.snapshot(root)
    t = next(x for x in snap["tasks"] if x["id"] == "T-A-001")
    assert t["column"] == "new" and t["created_by"] == "lead"
    assert snap["board"]["new"] == 1
    assert next(r for r in snap["requirements"] if r["id"] == "R-1")["tasks"][0]["id"] == "T-A-001"
