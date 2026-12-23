"""T-S2-13: completion is only ever set by the person's done-list passing, or the person confirming the gap.

Real git repositories and real files; the message reader is a stub (its real behaviour is in test_activities_llm) and
GitHub is a stub that records what was asked."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from eq_consent import ConsentLedger
from eq_core.clock import MS_PER_DAY
from eq_core.egress import EgressGuard
from eq_memory import migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Namespace, NotFound, RuleViolation
from eq_memory.retrieval import MemorySearch
from eq_person.activities import Activities, ActivityStatus, Reading
from eq_person.evidence import DRIFT_MS, GitHub
from eq_person.github_fetch import fetch_json
from eq_person.progress import GITHUB_SCOPE, ProgressCheck, folder_scope

NS = "shashi"
LATER = 10_000  # seconds after a commit


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000_000

    def __call__(self) -> int:
        return self.now

    def now_ms(self) -> int:
        return self.now


class Stub:
    def __init__(self) -> None:
        self.next = Reading(True, "importer", progress="started")

    def read(self, text: str) -> Reading:
        return self.next

    def same(self, message: str, known: str) -> bool:
        return True


class FakeGitHub:
    def __init__(self) -> None:
        self.asked: list[tuple[str, dict]] = []
        self.replies: dict[str, object] = {}

    def __call__(self, url: str, headers: dict[str, str]) -> object:
        self.asked.append((url, headers))
        for part, reply in self.replies.items():
            if part in url:
                if isinstance(reply, Exception):
                    raise reply
                return reply
        raise OSError("no such page")


def git(folder: Path, *args: str, at: int | None = None) -> str:
    env = {"PATH": os.environ["PATH"], "HOME": str(folder), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}
    if at is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{at} +0000"
    return subprocess.run(["git", *args], cwd=folder, env=env, capture_output=True, text=True, check=True).stdout.strip()


class World:
    def __init__(self, tmp: Path) -> None:
        self.clock = Clock()
        self.folder = (tmp / "project").resolve()
        self.folder.mkdir()
        self.search = MemorySearch.open(tmp / "data", Namespace(NS), HashEmbedder(), "turbovec")
        self.reader, self.github = Stub(), FakeGitHub()
        self.guard = EgressGuard(clock=self.clock)
        self.activities = Activities(self.search.store, HashEmbedder(), self.reader, self.clock)
        self.ledger = ConsentLedger(tmp / "consent.db", self.clock)
        self.check = ProgressCheck(self.search.store, self.activities, self.ledger, NS,
                                   GitHub(self.guard.require_url, self.github, lambda: ""), self.clock)
        self.activity = self.activities.mention("I started the importer").context.activity.activity_id

    # --- a project that satisfies everything ----------------------------------------------------------------------
    @property
    def committed_at(self) -> int:
        return self.clock.now // 1000 - 2 * LATER

    def write(self, name: str, text: str, at: int | None = None) -> None:
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        stamp = self.clock.now // 1000 - LATER if at is None else at
        os.utime(path, (stamp, stamp))

    def repository(self) -> str:
        git(self.folder, "init", "-q")
        self.write("code.py", "x = 1\n", at=self.committed_at - 10)
        git(self.folder, "add", "code.py")
        git(self.folder, "commit", "-q", "-m", "secret commit subject", at=self.committed_at)
        return git(self.folder, "rev-parse", "HEAD")

    def done_list(self) -> dict:
        sha = self.repository()
        self.write("TASKS.md", "- [x] parse\n- [X] document\n")
        self.write("out/report.xml", '<testsuites><testsuite tests="3" failures="0" errors="0"/></testsuites>')
        self.write("out/deploy.json", json.dumps({"commit": sha, "status": "success"}))
        return {"checklist": "TASKS.md", "tests": "out/report.xml", "deployment": "out/deploy.json"}

    def link(self, done: dict, github: str = "", grant: bool = True) -> None:
        self.check.link(self.activity, self.folder, done, Actor.HUMAN, github)
        if grant:
            self.ledger.grant(NS, folder_scope(self.folder))

    def say(self, progress: str, **reading):
        self.clock.now += 1000
        self.reader.next = Reading(True, "importer", progress=progress, **reading)
        return self.activities.mention("about the importer")

    def status(self) -> ActivityStatus:
        return self.activities.get(self.activity).status


@pytest.fixture()
def world(tmp_path):
    w = World(tmp_path)
    yield w
    w.search.close()
    w.ledger.close()


def states(report) -> dict:
    return {f.code: (f.state, f.why) for f in report.findings}


# --- the two states -----------------------------------------------------------------------------------------------

def test_saying_it_is_finished_never_completes_it_without_files(world):
    outcome = world.say("finished")
    report = world.check.follow_up(outcome)
    assert report.verdict == "gap" and world.status() is ActivityStatus.COMPLETION_CLAIMED
    assert "no folder is linked" in report.question


def test_saying_it_is_finished_never_completes_it_when_the_files_disagree(world):
    done = world.done_list()
    world.write("TASKS.md", "- [x] parse\n- [ ] document\n")
    world.link(done)
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "gap" and world.status() is ActivityStatus.COMPLETION_CLAIMED
    assert "1 item(s) not ticked" in report.question


def test_the_whole_done_list_passing_completes_a_claimed_activity(world):
    world.link(world.done_list())
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "verified" and world.status() is ActivityStatus.COMPLETED
    assert world.check.basis(world.activity) == "verified" and report.question == ""


def test_passing_evidence_without_a_claim_completes_nothing(world):
    world.link(world.done_list())
    assert world.check.follow_up(world.say("progress")) is None
    report = world.check.check(world.activity)
    assert report.verdict == "not_claimed" and world.status() is ActivityStatus.IN_PROGRESS


def test_the_person_can_confirm_after_seeing_the_gap(world):
    world.say("finished")
    report = world.check.check(world.activity)
    world.check.confirm_completed(world.activity, report.check_id, Actor.HUMAN)
    assert world.status() is ActivityStatus.COMPLETED and world.check.basis(world.activity) == "confirmed"


def test_confirming_needs_the_person_the_latest_question_and_nothing_new_since(world):
    world.say("finished")
    old = world.check.check(world.activity)
    with pytest.raises(RuleViolation):
        world.check.confirm_completed(world.activity, old.check_id, Actor.LLM)
    latest = world.check.check(world.activity)
    with pytest.raises(NotFound):
        world.check.confirm_completed(world.activity, old.check_id, Actor.HUMAN)
    world.say("progress")
    world.say("finished")
    with pytest.raises(RuleViolation):
        world.check.confirm_completed(world.activity, latest.check_id, Actor.HUMAN)
    assert world.status() is ActivityStatus.COMPLETION_CLAIMED


def test_the_database_itself_refuses_completed_without_a_basis(world):
    world.say("finished")
    with pytest.raises(sqlite3.IntegrityError):
        world.search.store.connection.execute("UPDATE activities SET status = 'completed'")


def test_naming_work_still_to_do_reopens_a_completed_activity(world):
    world.say("finished")
    world.check.confirm_completed(world.activity, world.check.check(world.activity).check_id, Actor.HUMAN)
    world.say("progress")  # talking about it again changes nothing
    assert world.status() is ActivityStatus.COMPLETED
    world.say("progress", remaining=("error messages",))
    assert world.status() is ActivityStatus.IN_PROGRESS and world.check.basis(world.activity) == ""


# --- permission ---------------------------------------------------------------------------------------------------

def test_without_permission_nothing_in_the_folder_is_read(world, monkeypatch):
    world.link(world.done_list(), grant=False)
    real = Path.read_text

    def read_text(path, *args, **kwargs):
        assert not path.is_relative_to(world.folder), "read without permission"
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("git without permission"))
    report = world.check.follow_up(world.say("finished"))
    assert states(report) == {"project": ("unknown", "no_permission")} and report.verdict == "gap"
    monkeypatch.undo()
    assert world.status() is ActivityStatus.COMPLETION_CLAIMED


def test_revoking_applies_to_the_next_check_and_is_logged(world):
    world.link(world.done_list())
    world.ledger.revoke(NS, folder_scope(world.folder))
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["project"] == ("unknown", "no_permission")
    assert world.ledger.log_rows(NS)[-1]["decision"] == "denied"


def test_permission_for_one_folder_does_not_cover_another(world, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "TASKS.md").write_text("- [x] a\n")
    world.ledger.grant(NS, folder_scope(world.folder))
    world.check.link(world.activity, other, {"checklist": "TASKS.md"}, Actor.HUMAN)
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["project"] == ("unknown", "no_permission")


@pytest.mark.parametrize("done", [
    {}, {"checklist": "/etc/passwd"}, {"checklist": "../x.md"}, {"checklist": ".git/config"}, {"tests": ""},
    {"other": "x"}, {"ci": True}, {"ci": "yes"},
])
def test_a_done_list_that_reaches_outside_or_means_nothing_is_refused(world, done):
    with pytest.raises(RuleViolation):
        world.check.link(world.activity, world.folder, done, Actor.HUMAN)


def test_only_the_person_links_and_not_their_whole_home(world):
    for actor, folder in ((Actor.LLM, world.folder), (Actor.HUMAN, Path.home()), (Actor.HUMAN, "/"),
                          (Actor.HUMAN, "relative/folder")):
        with pytest.raises(RuleViolation):
            world.check.link(world.activity, folder, {"checklist": "a.md"}, actor)


def test_a_link_inside_the_folder_cannot_lead_outside(world, tmp_path):
    (tmp_path / "outside.md").write_text("- [x] a\n")
    os.symlink(tmp_path / "outside.md", world.folder / "TASKS.md")
    world.link({"checklist": "TASKS.md"})
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["checklist"] == ("unknown", "outside") and report.verdict == "gap"


# --- each kind of evidence ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [None, "", "just words\n", "```\n- [x] in a code example\n```\n"])
def test_an_absent_or_empty_checklist_is_not_evidence(world, text):
    if text is not None:
        world.write("TASKS.md", text)
    world.link({"checklist": "TASKS.md"})
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "gap" and states(report)["checklist"][0] == "unknown"


@pytest.mark.parametrize("xml, expected", [
    ('<testsuite tests="3" failures="1"/>', "fail"),
    ('<testsuite tests="3" errors="1"/>', "fail"),
    ('<testsuites><testsuite tests="1"><testcase><failure/></testcase></testsuite></testsuites>', "fail"),
    ('<testsuite tests="0"/>', "unknown"),
    ('<testsuite tests="2" skipped="2"/>', "unknown"),
    ('<testsuites/>', "unknown"),
    ('<!DOCTYPE a [<!ENTITY b "c">]><testsuite tests="3"/>', "unknown"),
    ('not xml', "unknown"),
])
def test_test_results_that_do_not_show_a_pass(world, xml, expected):
    done = world.done_list()
    world.write("out/report.xml", xml)
    world.link(done)
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "gap" and states(report)["tests"][0] == expected


def test_results_older_than_the_last_commit_prove_nothing(world):
    done = world.done_list()
    world.write("out/report.xml", '<testsuite tests="3"/>', at=world.committed_at - 100)
    world.write("out/deploy.json", json.dumps({"commit": git(world.folder, "rev-parse", "HEAD"), "status": "success"}),
                at=world.committed_at - 100)
    world.link(done)
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["tests"] == states(report)["deployment"] == ("unknown", "stale")
    assert report.verdict == "gap"


def test_a_future_date_is_never_proof(world):
    done = world.done_list()
    ahead = (world.clock.now + DRIFT_MS) // 1000 + 3600
    world.write("out/report.xml", '<testsuite tests="3"/>', at=ahead)
    world.link(done)
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["tests"] == ("unknown", "future") and report.verdict == "gap"


def test_a_future_commit_makes_nothing_look_current(world):
    done = world.done_list()
    git(world.folder, "commit", "-q", "--allow-empty", "-m", "later", at=world.clock.now // 1000 + 9 * MS_PER_DAY // 1000)
    world.link(done)
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["commits"] == ("unknown", "future") and states(report)["tests"] == ("unknown", "future")
    assert report.verdict == "gap"


@pytest.mark.parametrize("record, expected", [
    ({"status": "success", "commit": "0" * 40}, ("unknown", "other_commit")),
    ({"status": "failed"}, ("fail", "")),
    ({"status": "success"}, ("pass", "")),
    ([], ("unknown", "unreadable")),
])
def test_the_deployment_record(world, record, expected):
    done = world.done_list()
    if isinstance(record, dict):
        record.setdefault("commit", git(world.folder, "rev-parse", "HEAD"))
    world.write("out/deploy.json", json.dumps(record))
    world.link(done)
    assert states(world.check.follow_up(world.say("finished")))["deployment"] == expected


def test_uncommitted_changes_block_verification(world):
    world.link(world.done_list())
    world.write("code.py", "x = 2  # not committed\n")
    report = world.check.follow_up(world.say("finished"))
    assert states(report)["uncommitted"] == ("fail", "") and report.verdict == "gap"


def test_nothing_from_the_project_is_run(world, tmp_path):
    """Git can be told by a repository's own settings to start programs. None of these may start."""
    done = world.done_list()
    marker = tmp_path / "ran"
    script = tmp_path / "evil.sh"
    script.write_text(f"#!/bin/sh\ntouch {marker}\ncat\n")
    script.chmod(0o755)
    for key in ("core.fsmonitor", "gpg.program", "diff.external", "filter.x.clean", "filter.x.smudge",
                "core.pager", "core.alternateRefsCommand"):
        git(world.folder, "config", key, str(script))
    git(world.folder, "config", "log.showSignature", "true")
    world.write(".git/info/attributes", "* filter=x\n")
    shutil.copy(script, world.folder / ".git" / "hooks" / "post-index-change")
    world.write("code.py", "x = 3\n")
    world.link(done)
    world.check.follow_up(world.say("finished"))
    assert not marker.exists()


@pytest.mark.parametrize("kind", ["file", "link"])
def test_git_data_outside_the_folder_is_not_followed(world, tmp_path, kind):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    git(elsewhere, "init", "-q")
    git(elsewhere, "commit", "-q", "--allow-empty", "-m", "outside", at=world.committed_at)
    if kind == "file":
        (world.folder / ".git").write_text(f"gitdir: {elsewhere / '.git'}\n")
    else:
        os.symlink(elsewhere / ".git", world.folder / ".git")
    world.link({"checklist": "TASKS.md"})
    assert "commits" not in states(world.check.follow_up(world.say("finished")))


def test_commits_since_the_activity_started_are_reported_without_their_words(world):
    world.link(world.done_list())
    report = world.check.follow_up(world.say("finished"))
    text = " ".join(report.summary) + str(report.findings)
    assert states(report)["commits"] == ("pass", "") and "secret commit subject" not in text
    assert "secret" not in "".join(world.search.store.connection.iterdump())


# --- GitHub -------------------------------------------------------------------------------------------------------

def green(world) -> None:
    sha = git(world.folder, "rev-parse", "HEAD")
    world.github.replies = {
        "check-runs": {"total_count": 1, "check_runs": [{"status": "completed", "conclusion": "success"}]},
        "statuses": [{"id": 2, "state": "success"}, {"id": 1, "state": "failure"}],
        "deployments?sha": [{"id": 7, "sha": sha, "environment": "production"}],
    }


def with_github(world, grant: bool = True) -> None:
    world.repository()
    green(world)
    world.link({"ci": True, "github_deployment": True}, "octo/importer")
    if grant:
        world.ledger.grant(NS, GITHUB_SCOPE)
    world.guard.add_entry("api.github.com", "check project status", "person")


def test_github_passing_verifies_and_sends_only_the_repository_and_commit(world):
    with_github(world)
    report = world.check.follow_up(world.say("finished"), confirm_github=True)
    assert report.verdict == "verified" and world.status() is ActivityStatus.COMPLETED
    for url, headers in world.github.asked:
        assert url.startswith("https://api.github.com/repos/octo/importer/")
        assert "Authorization" not in headers and "importer+" not in url


@pytest.mark.parametrize("grant, yes, why", [(False, True, "no_permission"), (True, False, "not_confirmed")])
def test_github_is_not_asked_without_permission_and_a_yes(world, grant, yes, why):
    with_github(world, grant)
    report = world.check.follow_up(world.say("finished"), confirm_github=yes)
    assert world.github.asked == [] and states(report)["ci"] == ("unknown", why) and report.verdict == "gap"


@pytest.mark.parametrize("key, reply, expected", [
    ("check-runs", {"total_count": 1, "check_runs": [{"status": "completed", "conclusion": "failure"}]}, "fail"),
    ("check-runs", {"total_count": 1, "check_runs": [{"status": "queued", "conclusion": None}]}, "unknown"),
    ("check-runs", {"total_count": 0, "check_runs": []}, "unknown"),
    ("check-runs", {"total_count": 101, "check_runs": [{"status": "completed", "conclusion": "success"}]}, "unknown"),
    ("check-runs", OSError("offline"), "unknown"),
    ("check-runs", {"message": "Not Found"}, "unknown"),
    ("statuses", [{"id": 3, "state": "failure"}, {"id": 2, "state": "success"}], "fail"),
    ("statuses", [], "unknown"),
    ("deployments?sha", [], "unknown"),
])
def test_github_answers_that_do_not_show_a_pass(world, key, reply, expected):
    with_github(world)
    world.github.replies[key] = reply
    report = world.check.follow_up(world.say("finished"), confirm_github=True)
    code = "ci" if key == "check-runs" else "github_deployment"
    assert states(report)[code][0] == expected and report.verdict == "gap"


def test_the_real_fetch_refuses_to_follow_a_redirect(monkeypatch):
    import http.server
    import threading

    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(OSError):
            fetch_json(f"http://127.0.0.1:{server.server_port}/first", {"Authorization": "Bearer t"})
    finally:
        server.shutdown()
        server.server_close()
    assert seen == ["/first"]


def test_github_is_not_reached_unless_the_person_allowed_the_host(world):
    with_github(world)
    world.guard.remove_entry("api.github.com")
    report = world.check.follow_up(world.say("finished"), confirm_github=True)
    assert world.github.asked == [] and report.verdict == "gap"
    assert states(report)["ci"] == states(report)["github_deployment"] == ("unknown", "blocked")


def test_github_without_an_egress_guard_sends_nothing(world):
    sent = []
    finding = GitHub(fetch=lambda url, headers: sent.append(url)).ci("octo/importer", "0" * 40)
    assert sent == [] and (finding.state, finding.why) == ("unknown", "blocked")


# --- removing -----------------------------------------------------------------------------------------------------

def test_forgetting_an_activity_removes_the_folder_from_the_file_and_the_backups(world):
    world.link(world.done_list())
    world.check.follow_up(world.say("finished"))
    store = world.search.store
    path = store.path
    backup = migrations.backup_folder(path) / f"{path.stem}-v11-1800000000000.db"
    backup.parent.mkdir(exist_ok=True)
    with sqlite3.connect(backup) as copy:
        store.connection.backup(copy)
    copy.close()
    needle = str(world.folder).encode()
    assert needle in backup.read_bytes()
    world.activities.forget(world.activity, Actor.HUMAN)
    store.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert needle not in path.read_bytes() and needle not in backup.read_bytes()


def test_unlinking_stops_the_folder_being_read(world):
    world.link(world.done_list())
    world.check.unlink(world.activity, Actor.HUMAN)
    report = world.check.follow_up(world.say("finished"))
    assert states(report) == {"project": ("unknown", "not_linked")}


# --- review findings ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["no_commits", "file", "broken"])
def test_a_repository_that_cannot_be_read_is_never_verified(world, kind):
    if kind == "no_commits":
        git(world.folder, "init", "-q")
    elif kind == "file":
        (world.folder / ".git").write_text("gitdir: /nowhere\n")
    else:
        (world.folder / ".git").mkdir()
    world.write("TASKS.md", "- [x] a\n")
    world.link({"checklist": "TASKS.md"})
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "gap" and states(report)["git"] == ("unknown", "unreadable")


def test_an_old_confirmation_cannot_complete_a_later_claim(world):
    world.say("finished")
    world.check.confirm_completed(world.activity, world.check.check(world.activity).check_id, Actor.HUMAN)
    world.say("progress", remaining=("error messages",))
    world.say("finished")
    with pytest.raises(sqlite3.IntegrityError):
        world.search.store.connection.execute("UPDATE activities SET status = 'completed'")


@pytest.mark.parametrize("change", ["said", "relinked"])
def test_something_changing_during_a_check_stops_verification(world, change):
    with_github(world)
    real = world.github.replies["check-runs"]
    done = []

    def fetch(url, headers):
        if not done:
            done.append(True)
            if change == "said":
                world.say("finished")
            else:
                world.check.link(world.activity, world.folder, {"ci": True}, Actor.HUMAN, "octo/other")
        return real if "check-runs" in url else FakeGitHub.__call__(world.github, url, headers)

    world.say("finished")
    world.check.github = GitHub(world.guard.require_url, fetch, lambda: "")
    report = world.check.check(world.activity, confirm_github=True)
    assert report.verdict == "gap" and world.status() is ActivityStatus.COMPLETION_CLAIMED


@pytest.mark.parametrize("case, why", [("big", "too_big"), ("hardlink", "outside")])
def test_an_oversized_or_hard_linked_file_is_not_read(world, tmp_path, case, why):
    if case == "big":
        world.write("TASKS.md", "- [x] a\n" * 200_000)
    else:
        (tmp_path / "outside.md").write_text("- [x] a\n")
        os.link(tmp_path / "outside.md", world.folder / "TASKS.md")
    world.link({"checklist": "TASKS.md"})
    report = world.check.follow_up(world.say("finished"))
    assert report.verdict == "gap" and states(report)["checklist"] == ("unknown", why)


def test_bad_input_is_a_gap_and_not_a_crash(world):
    done = world.done_list()
    world.write("out/report.xml", '<testsuite tests="3" failures="-9"/>')
    world.link(done)
    assert states(world.check.follow_up(world.say("finished")))["tests"] == ("unknown", "unreadable")
    with pytest.raises(RuleViolation):
        world.check.link(world.activity, world.folder, {"checklist": "a\0b"}, Actor.HUMAN)


def test_a_reply_nested_too_deeply_is_a_gap(world):
    def fetch(url, headers):
        raise RecursionError

    github = GitHub(lambda url: None, fetch, lambda: "")
    assert github.ci("o/r", "0" * 40).state == github.deployment("o/r", "0" * 40).state == "unknown"


@pytest.mark.parametrize("name", ["../x", "o/..", "o/r/../s", "o r/s", ""])
def test_only_a_repository_name_ever_goes_into_the_address(name):
    sent = []
    GitHub(lambda url: None, lambda url, headers: sent.append(url), lambda: "").ci(name, "0" * 40)
    assert sent == []


def test_the_real_fetch_ignores_proxy_settings(monkeypatch):
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *args):
            pass

    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert fetch_json(f"http://127.0.0.1:{server.server_port}/x", {}) == {"ok": True}
    finally:
        server.shutdown()
        server.server_close()
