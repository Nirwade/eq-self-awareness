"""Project progress evidence check (spec 09 section 9a, task T-S2-13).

Two states stay apart: `completion_claimed` (the person said so) and `completed`. Only two things set `completed`:
every item of the person's own done-list passing, or the person confirming after being shown what is missing.
A folder is read only with a consent grant for that folder; GitHub is asked only with the person's yes each time."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from eq_memory.model import Actor, NotFound, RuleViolation
from eq_memory.sqlite_store import SqliteMemoryStore

from . import evidence
from . import progress_repo as repo
from .activities import Activities, ActivityStatus, Outcome
from .evidence import FAIL, PASS, UNKNOWN, Finding, GitHub
from .git_read import git_state
from .service import _now_ms

GITHUB_SCOPE = "connect:github"
_FILE_ITEMS = ("checklist", "tests", "deployment")
_GITHUB_ITEMS = ("ci", "github_deployment")


class Consent(Protocol):
    def check(self, ns: str, scope: str, action: str = "use") -> str: ...


def folder_scope(folder: str | Path) -> str:
    """The permission to read one folder. It is tied to the folder, not to the activity."""
    return "project:" + hashlib.sha256(str(Path(folder).resolve()).encode()).hexdigest()[:32]


@dataclass(frozen=True)
class Report:
    check_id: int
    activity_id: str
    verdict: str  # "verified" | "gap" | "not_claimed"
    status: ActivityStatus  # after this check
    findings: tuple[Finding, ...]
    summary: tuple[str, ...]  # one sentence for each finding
    question: str = ""  # asked when the person has to decide


class ProgressCheck:
    def __init__(self, store: SqliteMemoryStore, activities: Activities, consent: Consent, namespace: str,
                 github: GitHub | None = None, clock: Callable[[], int] = _now_ms) -> None:
        self.store, self.activities, self.consent, self.namespace = store, activities, consent, namespace
        self.github = github or GitHub()
        self._clock = clock

    @property
    def _db(self):
        return self.store.connection

    # --- the link: only the person says which folder belongs to an activity, never a message ------------------------

    def link(self, activity_id: str, folder: str | Path, done: dict[str, object], actor: Actor,
             github: str = "") -> None:
        """`done` is the person's done-list, for example {"checklist": "TASKS.md", "tests": "report.xml",
        "deployment": "deploy.json", "ci": True, "github_deployment": True}."""
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can link a project")
        self.activities.get(activity_id)
        real = Path(folder).expanduser()
        if not real.is_absolute() or not real.is_dir():
            raise RuleViolation("The project folder must be the full path of a folder")
        real = real.resolve()
        if real == Path(real.anchor) or real == Path.home().resolve():
            raise RuleViolation("Link a project folder, not the whole disk or home folder")
        if not done or set(done) - {*_FILE_ITEMS, *_GITHUB_ITEMS}:
            raise RuleViolation("A done-list names at least one of: " + ", ".join((*_FILE_ITEMS, *_GITHUB_ITEMS)))
        for key, value in done.items():
            if key in _FILE_ITEMS:
                path = Path(value) if isinstance(value, str) and value else None
                if path is None or "\0" in value or path.is_absolute() or ".." in path.parts or ".git" in path.parts:
                    raise RuleViolation(f"{key} must name a file inside the folder")
            elif value is not True or not evidence.REPOSITORY.fullmatch(github):
                raise RuleViolation(f"{key} needs True and a GitHub repository as owner/name")
        if github and not evidence.REPOSITORY.fullmatch(github):
            raise RuleViolation("A GitHub repository is written owner/name")
        with self.store.transaction():
            repo.set_link(self._db, activity_id, str(real), github, json.dumps(done, sort_keys=True), self._clock())

    def unlink(self, activity_id: str, actor: Actor) -> None:
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can unlink a project")
        self.activities.get(activity_id)
        with self.store.transaction():
            repo.clear_link(self._db, activity_id)

    # --- checking -------------------------------------------------------------------------------------------------

    def follow_up(self, outcome: Outcome, *, confirm_github: bool = False) -> Report | None:
        """Call after a mention: a claim of completion starts a check."""
        if outcome.context is None or outcome.context.activity.status is not ActivityStatus.COMPLETION_CLAIMED:
            return None
        return self.check(outcome.context.activity.activity_id, confirm_github=confirm_github)

    def check(self, activity_id: str, *, confirm_github: bool = False) -> Report:
        """`confirm_github` is the person's yes to asking GitHub this one time."""
        before = self.activities.get(activity_id)
        said = repo.last_mention_id(self._db, activity_id)
        link = repo.get_link(self._db, activity_id)
        findings = self._gather(link, before.created_at, confirm_github)  # outside the transaction: it can be slow
        with self.store.transaction():
            now = self._clock()
            activity = self.activities.get(activity_id)  # raises if it was forgotten meanwhile
            unchanged = repo.last_mention_id(self._db, activity_id) == said and repo.get_link(
                self._db, activity_id) == link
            required = json.loads(link[2]) if link else {}
            passed = unchanged and bool(required) and all(f.state == PASS for f in findings if f.code != "commits")
            if activity.status is not ActivityStatus.COMPLETION_CLAIMED:
                verdict = "not_claimed"
            else:
                verdict = "verified" if passed else "gap"
            check_id = repo.add_check(self._db, activity_id, now, verdict, json.dumps(
                [[f.code, f.state, f.count, f.why] for f in findings]))
            if verdict == "verified":
                repo.set_status(self._db, activity_id, ActivityStatus.COMPLETED.value)
                activity = self.activities.get(activity_id)
        summary = tuple(_sentence(f) for f in findings)
        question = ""
        if verdict == "gap":
            missing = " ".join(_sentence(f) for f in findings if f.state != PASS and f.code != "commits")
            question = (f"I can't confirm “{activity.name}” is finished. {missing or 'I have nothing to check it with.'}"
                        " Is it finished anyway?")
        return Report(check_id, activity_id, verdict, activity.status, findings, summary, question)

    def confirm_completed(self, activity_id: str, check_id: int, actor: Actor) -> None:
        """The person's answer "yes, it is finished" to the gap shown by that check."""
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can confirm completion")
        with self.store.transaction():
            activity = self.activities.get(activity_id)
            latest = repo.latest_check(self._db, activity_id)
            if latest is None or latest[0] != check_id or latest[2] != "gap":
                raise NotFound("that question is no longer open")
            if activity.status is not ActivityStatus.COMPLETION_CLAIMED or activity.updated_at > latest[1]:
                raise RuleViolation("Something changed since you were asked: check again")
            repo.add_check(self._db, activity_id, self._clock(), "confirmed", latest[3])
            repo.set_status(self._db, activity_id, ActivityStatus.COMPLETED.value)

    def basis(self, activity_id: str) -> str:
        """Why an activity is completed: "verified" (evidence), "confirmed" (the person), or "" if it is not."""
        if self.activities.get(activity_id).status is not ActivityStatus.COMPLETED:
            return ""
        return repo.basis(self._db, activity_id)

    # --- internals ------------------------------------------------------------------------------------------------

    def _gather(self, link, since: int, confirm_github: bool) -> tuple[Finding, ...]:
        if link is None:
            return (Finding("project", UNKNOWN, why="not_linked"),)
        folder, repository, rule, _ = link
        real = Path(folder)
        if self.consent.check(self.namespace, folder_scope(folder), "progress_read") != "allowed":
            return (Finding("project", UNKNOWN, why="no_permission"),)
        if real.resolve() != real or not real.is_dir():
            return (Finding("project", UNKNOWN, why="missing"),)
        required = json.loads(rule)
        now = self._clock()
        git = git_state(real, since)
        found: list[Finding] = []
        if git is None and os.path.lexists(real / ".git"):  # changes can't be ruled out
            found.append(Finding("git", UNKNOWN, why="unreadable"))
        if git is not None:
            future = git.head_at > now + evidence.DRIFT_MS
            found.append(Finding("commits", UNKNOWN if future else PASS, 0 if future else git.new_commits,
                                 "future" if future else ""))
            if git.uncommitted:
                found.append(Finding("uncommitted", FAIL, git.uncommitted))
        if "checklist" in required:
            found.append(evidence.checklist(real, required["checklist"]))
        if "tests" in required:
            found.append(evidence.test_results(real, required["tests"], git, now))
        if "deployment" in required:
            found.append(evidence.deployment_record(real, required["deployment"], git, now))
        wanted = [key for key in _GITHUB_ITEMS if key in required]
        if wanted:
            refused = self._github_refused(confirm_github)
            for key in wanted:
                if git is None or refused:
                    found.append(Finding(key, UNKNOWN, why=refused or "no_git"))
                elif key == "ci":
                    found.append(self.github.ci(repository, git.head))
                else:
                    found.append(self.github.deployment(repository, git.head))
        return tuple(found)

    def _github_refused(self, confirmed: bool) -> str:
        decision = self.consent.check(self.namespace, GITHUB_SCOPE, "progress_read")
        if decision not in ("allowed", "needs_confirm"):
            return "no_permission"
        return "" if confirmed else "not_confirmed"


_NAMES = {"project": "The project", "commits": "Commits", "uncommitted": "Uncommitted changes", "git": "Git history",
          "checklist": "Your checklist", "tests": "Saved test results", "deployment": "Deployment record",
          "ci": "GitHub checks", "github_deployment": "GitHub deployment"}
_WHY = {"not_linked": "no folder is linked", "no_permission": "I don't have permission to read it",
        "missing": "it isn't there", "outside": "it points outside the project folder", "too_big": "it is too large",
        "unreadable": "I couldn't read it", "empty": "it has nothing to judge by", "stale": "it is older than the last commit",
        "future": "it is dated in the future", "no_git": "there is no git history to compare with",
        "other_commit": "it is for a different commit", "running": "it hasn't finished",
        "not_confirmed": "I need your yes before asking GitHub",
        "blocked": "the network guard does not allow api.github.com"}


def _sentence(f: Finding) -> str:
    name = _NAMES[f.code]
    if f.state == UNKNOWN:
        return f"{name}: {_WHY.get(f.why, 'unknown')}."
    if f.code == "commits":
        return f"Commits since this started: {f.count}."
    if f.code == "uncommitted":
        return f"{name}: {f.count} changed file(s) not committed."
    if f.code == "checklist":
        return f"{name}: {f.count} item(s) not ticked." if f.state == FAIL else f"{name}: all ticked."
    if f.code == "tests":
        return f"{name}: {f.count} failed." if f.state == FAIL else f"{name}: {f.count} passed."
    return f"{name}: {'failed' if f.state == FAIL else 'succeeded'}."
