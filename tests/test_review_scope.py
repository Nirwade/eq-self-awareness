"""T-A-007 (D-105): reviews are tied to a task's own files, while tests keep watching folders."""

# ruff: noqa: F811  (pytest fixtures imported from test_review_policy)
from __future__ import annotations

import json

import pytest
from test_review_policy import completed, make, mgr, submitted  # noqa: F401

from project_runtime.__main__ import main
from project_runtime.model import AuthorityError, EvidenceError

WIDE = {"tool": "script", "args": ["ok.py"], "inputs": ["ok.py", "pkg"], "covers": [0]}


def package(m):
    (m.root / "pkg").mkdir()
    (m.root / "pkg" / "mine.py").write_text("x = 1\n")
    (m.root / "pkg" / "other.py").write_text("y = 1\n")


def narrowed(m, tid="T", files=("pkg/mine.py",), **kw):
    package(m)
    make(m, tid, checks=(WIDE,), **kw)
    m.set_review_files(tid, list(files), "lead")
    submitted(m, tid)
    m.add_code_review(tid, "reviewer", True, "fine")
    assert m.verify(tid, "runner")["completed"]
    return m.get(tid)


def test_another_tasks_change_reruns_the_tests_but_keeps_the_review(mgr):
    t = narrowed(mgr)
    (mgr.root / "pkg" / "other.py").write_text("y = 2\n")
    (mgr.root / "pkg" / "new.py").write_text("z = 1\n")
    assert mgr.review_ok(t) and not mgr.tested(t)  # the tests are stale, the review is not
    mgr.recheck("T", "runner")
    assert mgr.is_verified(mgr.get("T"))


def test_a_change_to_a_listed_file_still_voids_the_review(mgr):
    t = narrowed(mgr)
    (mgr.root / "pkg" / "mine.py").write_text("# changed\n")
    assert not mgr.review_ok(t)


def test_a_file_only_named_by_a_check_reruns_the_tests_and_keeps_the_review(mgr):
    t = narrowed(mgr)
    (mgr.root / "ok.py").write_text("import sys\n# a shared test edited by another task\nsys.exit(0)\n")
    assert mgr.review_ok(t) and not mgr.tested(t)


def test_a_named_test_file_that_is_listed_voids_the_review(mgr):
    t = narrowed(mgr, files=("pkg/mine.py", "ok.py"))
    (mgr.root / "ok.py").write_text("import sys\n# weakened\nsys.exit(0)\n")
    assert not mgr.review_ok(t)


def test_a_file_handed_in_with_the_task_stays_covered(mgr):
    package(mgr)
    make(mgr, "T", checks=(WIDE,))
    mgr.set_review_files("T", ["pkg/mine.py"], "lead")
    mgr.refresh()
    mgr.start("T", "dev")
    mgr.submit("T", "dev", artifacts=["pkg/other.py"])
    mgr.add_code_review("T", "reviewer", True, "fine")
    assert mgr.verify("T", "runner")["completed"]
    (mgr.root / "pkg" / "other.py").write_text("y = 2\n")
    assert not mgr.review_ok(mgr.get("T"))


def test_deleting_a_listed_file_voids_the_review(mgr):
    t = narrowed(mgr)
    (mgr.root / "pkg" / "mine.py").unlink()
    assert not mgr.review_ok(t)


def test_without_a_list_any_file_in_a_watched_folder_voids_the_review(mgr):
    package(mgr)
    completed(mgr, "T", checks=(WIDE,))
    (mgr.root / "pkg" / "other.py").write_text("y = 2\n")
    assert not mgr.review_ok(mgr.get("T"))


@pytest.mark.parametrize("bad", [["pkg"], ["."], [], ["pkg/absent.py"], ["../outside.py"], "pkg/mine.py", [""], [3]])
def test_a_list_holds_existing_project_files_only(mgr, bad):
    package(mgr)
    (mgr.root.parent / "outside.py").write_text("")
    make(mgr, "T", checks=(WIDE,))
    with pytest.raises(EvidenceError):
        mgr.set_review_files("T", bad, "lead")


def test_a_stranger_cannot_name_the_list(mgr):
    package(mgr)
    make(mgr, "T", checks=(WIDE,))
    with pytest.raises(AuthorityError):
        mgr.set_review_files("T", ["pkg/mine.py"], "nobody")


def test_whoever_names_the_list_cannot_review_the_task(mgr):
    package(mgr)
    make(mgr, "T", checks=(WIDE,))
    mgr.set_review_files("T", ["pkg/mine.py"], "reviewer")
    submitted(mgr, "T")
    with pytest.raises(EvidenceError):
        mgr.add_code_review("T", "reviewer", True, "fine")


def test_naming_or_changing_a_list_needs_a_new_review(mgr):
    package(mgr)
    completed(mgr, "T", checks=(WIDE,))
    mgr.set_review_files("T", ["pkg/mine.py"], "lead")
    assert not mgr.review_ok(mgr.get("T"))
    mgr.add_code_review("T", "reviewer", True, "list matches the change")
    assert mgr.review_ok(mgr.get("T"))
    mgr.set_review_files("T", ["pkg/mine.py", "pkg/other.py"], "lead")
    assert not mgr.review_ok(mgr.get("T"))


def test_a_listed_file_cannot_be_dropped(mgr):
    narrowed(mgr, files=("pkg/mine.py", "pkg/other.py"))
    mgr.set_review_files("T", ["pkg/mine.py"], "lead")
    mgr.add_code_review("T", "reviewer", True, "fine")
    (mgr.root / "pkg" / "other.py").write_text("y = 2\n")
    assert not mgr.review_ok(mgr.get("T"))


def test_a_wide_test_folder_no_longer_asks_for_a_visual_check_but_a_listed_screen_does(mgr):
    wide = {**WIDE, "inputs": ["ok.py", "project"]}
    make(mgr, "T", checks=(wide,))
    assert mgr.needs_visual(mgr.get("T"))  # no list: "project" holds the page
    (mgr.root / "plain.py").write_text("")
    mgr.set_review_files("T", ["plain.py"], "lead")
    assert not mgr.needs_visual(mgr.get("T"))
    mgr.set_review_files("T", ["project/page/index.html"], "lead")
    assert mgr.needs_visual(mgr.get("T"))


def test_a_screen_path_named_by_a_check_still_needs_a_visual_check(mgr):
    make(mgr, "T", checks=({**WIDE, "inputs": ["ok.py", "project/page"]},))
    mgr.set_review_files("T", ["ok.py"], "lead")
    assert mgr.needs_visual(mgr.get("T"))


def test_an_approval_follows_the_list(mgr):
    package(mgr)
    make(mgr, "T", checks=(WIDE,), approval_required=True)
    mgr.set_review_files("T", ["pkg/mine.py"], "lead")
    t = mgr.get("T")
    mgr.approvals.record("task:T", "shashi", "approved", snapshot=mgr.approval_digest(t))
    (mgr.root / "pkg" / "other.py").write_text("y = 2\n")
    assert mgr.approval_ok(t)
    (mgr.root / "pkg" / "mine.py").write_text("x = 2\n")
    assert not mgr.approval_ok(t)


def test_the_command_line_sets_the_list(mgr, capsys):
    package(mgr)
    make(mgr, "T", checks=(WIDE,))
    listing = mgr.root / "list.json"
    listing.write_text(json.dumps(["pkg/mine.py"]))
    assert main(["--root", str(mgr.root), "set-review-files", "T", "--file", str(listing), "--actor", "lead"]) in (0, None)
    assert mgr.get("T")["review_files"] == ["pkg/mine.py"]


def test_a_screen_file_named_only_by_a_check_still_reopens_the_visual_check(mgr):
    make(mgr, "T", checks=({**WIDE, "inputs": ["ok.py", "project/page/index.html"]},))
    (mgr.root / "plain.py").write_text("")
    mgr.set_review_files("T", ["plain.py"], "lead")
    submitted(mgr, "T")
    mgr.add_code_review("T", "reviewer", True, "fine")
    mgr.add_visual_check("T", "reviewer", True, "opened the page")
    assert mgr.verify("T", "runner")["completed"]
    (mgr.root / "project" / "page" / "index.html").write_text("<p>b</p>")
    assert not mgr.visual_ok(mgr.get("T")) and not mgr.review_ok(mgr.get("T"))
