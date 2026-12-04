"""Independent code review gate, added dependencies, and the dashboard accuracy comparison."""

import json

import pytest

from project_runtime import board, dashboard
from project_runtime.checks.dashboard_check import IGNORED, differences, recount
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


def test_review_gate_only_the_reviewer_or_a_human_may_review(mgr):
    ready(mgr, "T1")
    submitted(mgr, "T1")
    for who in ("dev", "lead", "nobody"):
        with pytest.raises(AuthorityError):
            mgr.add_code_review("T1", who, True, "fine")
    with pytest.raises(EvidenceError, match="report"):
        mgr.add_code_review("T1", "reviewer", True, "  ")
    assert mgr.add_code_review("T1", "shashi", True, "fine")["ok"]


@pytest.mark.parametrize("who", ["reviewer", "shashi"])
def test_review_gate_refuses_whoever_held_the_task_even_after_reassignment(mgr, who):
    ready(mgr, "T1")
    mgr.refresh()
    mgr.start("T1", who)
    mgr.store.put({**mgr.get("T1"), "assigned_agent": "dev"}, event="assigned", actor="lead")
    mgr.submit("T1", "dev")
    with pytest.raises(EvidenceError, match="written"):
        mgr.add_code_review("T1", who, True, "fine")


@pytest.mark.parametrize("who", ["reviewer", "shashi"])
def test_review_gate_refuses_whoever_wrote_the_checks_even_if_resaved(mgr, who):
    ready(mgr, "T1")
    checks = mgr.get("T1")["checks"]
    mgr.set_checks("T1", checks, who)
    mgr.set_checks("T1", checks, "lead")
    submitted(mgr, "T1")
    with pytest.raises(EvidenceError, match="written"):
        mgr.add_code_review("T1", who, True, "fine")


def test_review_gate_covers_artifacts_added_files_and_every_file_type(mgr):
    (mgr.root / "pkg").mkdir()
    (mgr.root / "pkg" / "page.html").write_text("a")
    (mgr.root / "other.py").write_text("a")
    ready(mgr, "T1")
    checks = [{"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "pkg"], "covers": [0]}]
    mgr.set_checks("T1", checks, "lead")
    mgr.refresh()
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev", artifacts=["code.py"])
    mgr.add_code_review("T1", "reviewer", True, "fine")
    t = mgr.get("T1")
    assert mgr.review_ok(t)
    for path in ("code.py", "pkg/page.html"):
        old = (mgr.root / path).read_text()
        (mgr.root / path).write_text(old + "#")
        assert not mgr.review_ok(t), path
        (mgr.root / path).write_text(old)
    (mgr.root / "pkg" / "new.js").write_text("a")
    assert not mgr.review_ok(t)
    (mgr.root / "pkg" / "new.js").unlink()
    assert mgr.review_ok(t)
    mgr.set_checks("T1", [*checks, {"tool": "script", "args": ["ok.py"], "inputs": ["other.py"], "covers": [0]}], "lead")
    assert not mgr.review_ok(mgr.get("T1"))


def test_review_gate_links_and_descriptions_as_artifacts_never_block_a_review(mgr):
    ready(mgr, "T1")
    mgr.refresh()
    mgr.start("T1", "dev")
    free = ["https://example.test/pull/12", "git log: five commits", "d" * 400, "/etc/hosts", "../outside.py", "two\nlines"]
    mgr.submit("T1", "dev", artifacts=[*free, "code.py", "gone/removed.py", str(mgr.root / "ok.py")])
    rec = mgr.add_code_review("T1", "reviewer", True, "fine")
    assert {"code.py", "ok.py", "gone/removed.py"} <= set(rec["inputs"]) and not set(free) & set(rec["inputs"])
    assert "not covered" in rec["note"] and "pull/12" in rec["note"]
    assert mgr.verify("T1", "runner")["completed"]
    board.submit_evidence(mgr, "T1", "dev", "artifact", "https://example.test/pull/13")
    assert mgr.is_verified(mgr.get("T1"))  # a link added later changes no reviewed file


def test_review_gate_a_deleted_artifact_stales_the_review_and_can_be_reviewed_again(mgr):
    (mgr.root / "extra.py").write_text("a")
    ready(mgr, "T1")
    mgr.refresh()
    mgr.start("T1", "dev")
    mgr.submit("T1", "dev", artifacts=["extra.py"])
    mgr.add_code_review("T1", "reviewer", True, "fine")
    (mgr.root / "extra.py").unlink()
    assert not mgr.review_ok(mgr.get("T1"))
    mgr.add_code_review("T1", "reviewer", True, "the file was removed on purpose")
    assert mgr.review_ok(mgr.get("T1"))


def test_review_gate_still_refuses_a_missing_check_input(mgr):
    ready(mgr, "T1")
    mgr.set_checks("T1", [{"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "typo.py"], "covers": [0]}], "lead")
    submitted(mgr, "T1")
    with pytest.raises(EvidenceError, match=r"typo\.py"):
        mgr.add_code_review("T1", "reviewer", True, "fine")


def test_review_gate_refused_approval_leaves_no_record(mgr):
    ready(mgr, "T1", approval_required=True)
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    assert mgr.verify("T1", "runner")["status"] == "awaiting_approval"
    (mgr.root / "code.py").write_text("x = 3\n")
    mgr.recheck("T1", "runner")
    with pytest.raises(EvidenceError, match="review"):
        mgr.approve("T1", "shashi")
    assert not mgr.approvals.is_approved("task:T1")


def test_review_gate_board_says_when_only_the_review_is_missing(mgr):
    ready(mgr, "T1")
    submitted(mgr, "T1")
    reply = board.move(mgr, "T1", "done", "shashi")
    assert not reply["ok"] and "code review" in reply["message"]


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
    ready(mgr, "LATER", stage="S2")
    with pytest.raises(ValueError, match="later stage"):
        mgr.add_dependency("C", "LATER", "lead", "deadlock")
    with pytest.raises(AuthorityError):
        mgr.add_dependency("C", "B", "nobody", "x")
    mgr.start("A", "dev")
    with pytest.raises(TransitionError):
        mgr.add_dependency("A", "C", "lead", "too late")


def _leaves(x, path=()):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _leaves(v, (*path, k))
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _leaves(v, (*path, i))
    else:
        yield path


def test_dashboard_comparison_reports_a_change_to_any_value_of_a_real_snapshot(mgr):
    ready(mgr, "T1", approval_required=True)
    submitted(mgr, "T1")
    mgr.add_code_review("T1", "reviewer", True, "fine")
    mgr.verify("T1", "runner")
    mgr.approve("T1", "shashi")
    (mgr.root / "project" / "requirements.json").write_text(json.dumps([{
        "id": "R-1", "section": "s", "text": "t", "type": "B", "modules": ["M01"], "tasks": ["T1"],
        "verification_text": "v", "evidence_type": "e"}]))
    truth = json.loads(json.dumps(dashboard.snapshot(mgr.root)))
    assert differences(json.loads(json.dumps(truth)), truth) == []
    paths = [p for p in _leaves(truth) if p[0] not in IGNORED]
    assert {p[0] for p in paths} >= {"totals", "board", "phases", "tasks", "requirements", "approvals", "events", "people"}
    for path in paths:
        forged = json.loads(json.dumps(truth))
        node = forged
        for step in path[:-1]:
            node = node[step]
        node[path[-1]] = ["forged", node[path[-1]]]
        assert differences(forged, truth), path


def test_dashboard_comparison_reports_missing_extra_and_duplicate_rows():
    truth = {"totals": {"completed": 1}, "tasks": [{"id": "A", "status": "completed"}, {"id": "B"}], "approvals": [{"x": 1}]}
    shown = {"totals": {"completed": 1}, "tasks": [{"id": "A", "status": "completed"}, {"id": "C"}], "approvals": [{"x": 1}, {"x": 2}]}
    found = "\n".join(differences(shown, truth))
    for piece in ("missing from page: B", "not in records: C", "approvals: page has 2 rows"):
        assert piece in found
    twice = {**truth, "tasks": [truth["tasks"][0], {"id": "A", "status": "ready"}, truth["tasks"][1]]}
    assert "duplicate row on page: A" in "\n".join(differences(twice, truth))
    assert differences({"tasks": [{"nothing": 1}]}, truth)  # malformed input is reported, not a crash
    assert differences({k: v for k, v in truth.items() if k != "totals"}, truth) == ["totals: missing from page"]


def test_dashboard_comparison_recounts_from_the_task_log(mgr):
    ready(mgr, "T1")
    snap = {"tasks": [{"id": "T1", "status": "completed"}]}
    assert recount(snap, mgr.root / "project" / "tasks.jsonl")
