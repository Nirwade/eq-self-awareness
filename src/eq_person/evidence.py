"""Read-only evidence about a project: a linked folder, its git history, and GitHub (T-S2-13).

Nothing from the project is run: no tests, no scripts, no hooks. Git and the network are in git_read.py and
github_fetch.py. A finding is a code and a count, never text from the project."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from .git_read import GitState
from .github_fetch import fetch_json

PASS, FAIL, UNKNOWN = "pass", "fail", "unknown"  # unknown: it could not be read or does not answer the question
DRIFT_MS = 5 * 60_000  # the 5-minute rule: later than this and a time is not believed
_FILE_MAX = 1_000_000
_BOX = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\[([ xX])\]")
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}")


@dataclass(frozen=True)
class Finding:
    code: str  # "checklist", "tests", "deployment", "ci", "github_deployment", "commits", "uncommitted"
    state: str  # PASS | FAIL | UNKNOWN
    count: int = 0  # open boxes, failed tests, new commits, ...
    why: str = ""  # a short fixed word: "missing", "outside", "stale", "future", "unreadable", "not_confirmed", ...


class _Unreadable(Exception):
    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


def inside(folder: Path, relative: str) -> Path:
    """The file, only if it really is inside the linked folder (links followed) and is not git's own data."""
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
        raise _Unreadable("outside")
    try:
        real = (folder / path).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise _Unreadable("missing") from None
    if not real.is_relative_to(folder) or ".git" in real.relative_to(folder).parts:
        raise _Unreadable("outside")
    if not real.is_file():
        raise _Unreadable("missing")
    return real


def _read(folder: Path, relative: str) -> tuple[str, int]:
    """The file's text and when it was last written (ms)."""
    path = inside(folder, relative)
    try:
        written = path.stat()
        if written.st_nlink > 1:  # a hard link can be a file from anywhere
            raise _Unreadable("outside")
        if written.st_size > _FILE_MAX:
            raise _Unreadable("too_big")
        return path.read_text(encoding="utf-8"), int(written.st_mtime * 1000)
    except (OSError, UnicodeDecodeError):
        raise _Unreadable("unreadable") from None


# --- local files -------------------------------------------------------------------------------------------------------

def checklist(folder: Path, relative: str) -> Finding:
    try:
        text, _ = _read(folder, relative)
    except _Unreadable as error:
        return Finding("checklist", UNKNOWN, why=error.why)
    boxes, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and (found := _BOX.match(line)):
            boxes.append(found.group(1) != " ")
    if not boxes:
        return Finding("checklist", UNKNOWN, why="empty")
    left = boxes.count(False)
    return Finding("checklist", FAIL if left else PASS, left)


def _fresh(code: str, written: int, git: GitState | None, now: int) -> Finding | None:
    """A saved result counts only if it is newer than the latest commit and neither date is in the future."""
    if git is None:
        return Finding(code, UNKNOWN, why="no_git")
    if written > now + DRIFT_MS or git.head_at > now + DRIFT_MS:
        return Finding(code, UNKNOWN, why="future")
    if written < git.head_at + 1000:  # commit times are whole seconds
        return Finding(code, UNKNOWN, why="stale")
    return None


def test_results(folder: Path, relative: str, git: GitState | None, now: int) -> Finding:
    """A saved JUnit XML report. The tests are not run."""
    try:
        text, written = _read(folder, relative)
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise _Unreadable("unreadable")
        root = ElementTree.fromstring(text)
        suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
        if root.tag not in ("testsuite", "testsuites") or not suites:
            raise _Unreadable("unreadable")
        if any(int(s.get(k, "0")) < 0 for s in suites for k in ("tests", "skipped", "failures", "errors")):
            raise _Unreadable("unreadable")
        total = sum(int(s.get("tests", "0")) for s in suites)
        skipped = sum(int(s.get("skipped", "0")) for s in suites)
        bad = sum(int(s.get("failures", "0")) + int(s.get("errors", "0")) for s in suites)
        bad = max(bad, len(root.findall(".//testcase/failure")) + len(root.findall(".//testcase/error")))
    except _Unreadable as error:
        return Finding("tests", UNKNOWN, why=error.why)
    except (ElementTree.ParseError, ValueError, RecursionError):
        return Finding("tests", UNKNOWN, why="unreadable")
    if stale := _fresh("tests", written, git, now):
        return stale
    if bad:
        return Finding("tests", FAIL, bad)
    if total - skipped <= 0:
        return Finding("tests", UNKNOWN, why="empty")
    return Finding("tests", PASS, total - skipped)


def deployment_record(folder: Path, relative: str, git: GitState | None, now: int) -> Finding:
    """A file the person's deploy step writes: {"commit": "<full sha>", "status": "success"}."""
    try:
        text, written = _read(folder, relative)
        record = json.loads(text)
        commit, status = record["commit"], record["status"]
    except _Unreadable as error:
        return Finding("deployment", UNKNOWN, why=error.why)
    except (ValueError, TypeError, KeyError, RecursionError):
        return Finding("deployment", UNKNOWN, why="unreadable")
    if stale := _fresh("deployment", written, git, now):
        return stale
    if commit != git.head:
        return Finding("deployment", UNKNOWN, why="other_commit")
    return Finding("deployment", PASS if status == "success" else FAIL)


# --- GitHub ------------------------------------------------------------------------------------------------------------

Fetch = Callable[[str, dict[str, str]], object]  # (address, headers) -> parsed JSON; raises OSError or ValueError


class GitHub:
    """Three read requests. Only the repository name and the commit id leave the computer.

    `require_url` is the egress guard's check (D-074): it raises unless the person added api.github.com to the
    allow-list. Without it nothing is sent."""

    API = "https://api.github.com/repos/"

    def __init__(self, require_url: Callable[[str], None] | None = None, fetch: Fetch = fetch_json,
                 token: Callable[[], str] = lambda: os.environ.get("EQ_GITHUB_TOKEN", "")) -> None:
        self._require_url, self._fetch, self._token = require_url, fetch, token

    def _get(self, repository: str, path: str) -> object:
        if not REPOSITORY.fullmatch(repository):
            raise ValueError("not a repository name")
        url = f"{self.API}{repository}/{path}"
        if self._require_url is None:
            raise PermissionError("no egress guard")
        self._require_url(url)
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "eq-progress-check"}
        if token := self._token():
            headers["Authorization"] = f"Bearer {token}"
        return self._fetch(url, headers)

    def ci(self, repository: str, sha: str) -> Finding:
        try:
            reply = self._get(repository, f"commits/{sha}/check-runs?per_page=100")
            runs, total = reply["check_runs"], reply["total_count"]
            bad = sum(1 for r in runs if r["status"] == "completed"
                      and r["conclusion"] not in ("success", "neutral", "skipped"))
            waiting = sum(1 for r in runs if r["status"] != "completed")
            good = sum(1 for r in runs if r["status"] == "completed" and r["conclusion"] == "success")
        except PermissionError:
            return Finding("ci", UNKNOWN, why="blocked")
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return Finding("ci", UNKNOWN, why="unreadable")
        if bad:
            return Finding("ci", FAIL, bad)
        if waiting:
            return Finding("ci", UNKNOWN, waiting, "running")
        if total > len(runs) or not good:
            return Finding("ci", UNKNOWN, why="empty")
        return Finding("ci", PASS, good)

    def deployment(self, repository: str, sha: str) -> Finding:
        """The newest deployment of this commit in every environment must report success."""
        try:
            found = self._get(repository, f"deployments?sha={sha}&per_page=100")
            if len(found) >= 100:
                return Finding("github_deployment", UNKNOWN, why="unreadable")
            newest: dict[str, int] = {}
            for item in found:
                if item["sha"] == sha:
                    name = str(item["environment"])
                    newest[name] = max(newest.get(name, 0), int(item["id"]))
            if not newest or len(newest) > 10:
                return Finding("github_deployment", UNKNOWN, why="empty")
            states = []
            for number in newest.values():
                history = self._get(repository, f"deployments/{number}/statuses?per_page=100")
                states.append(max(history, key=lambda s: int(s["id"]))["state"] if history else "none")
        except PermissionError:
            return Finding("github_deployment", UNKNOWN, why="blocked")
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return Finding("github_deployment", UNKNOWN, why="unreadable")
        if bad := sum(s in ("failure", "error") for s in states):
            return Finding("github_deployment", FAIL, bad)
        if any(s != "success" for s in states):
            return Finding("github_deployment", UNKNOWN, why="running")
        return Finding("github_deployment", PASS, len(states))
