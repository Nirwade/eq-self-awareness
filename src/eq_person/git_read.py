"""Read a linked folder's git history (T-S2-13). Git is only asked to read, with the settings that could make it start
another program switched off."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


@dataclass(frozen=True)
class GitState:
    head: str
    head_at: int  # ms
    new_commits: int
    uncommitted: int


def git_state(folder: Path, since_ms: int) -> GitState | None:
    """None when the folder is not itself a repository, or git cannot read it."""
    git_dir = folder / ".git"
    if git_dir.is_symlink() or not git_dir.is_dir():  # a ".git" file or link would lead outside the folder
        return None
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1",
           "GIT_NO_REPLACE_OBJECTS": "1"}
    base = ["git", "--no-pager", f"--git-dir={git_dir}", f"--work-tree={folder}", "-c", "core.fsmonitor=false",
            "-c", f"core.hooksPath={os.devnull}", "-c", "log.showSignature=false", "-c", "protocol.allow=never"]

    def run(*args: str) -> str:
        return subprocess.run([*base, *args], cwd=folder, env=env, capture_output=True, text=True, timeout=20,
                              check=True).stdout

    try:
        head, seconds = run("log", "-1", "--no-show-signature", "--format=%H %ct").split()
        new = int(run("rev-list", "--count", f"--since={since_ms // 1000}", "HEAD").strip())
        # diff-index compares file times and sizes only; it never reads contents, so no filter program runs. A file
        # that was merely touched counts as changed: that errs towards asking.
        changed = len(run("diff-index", "--no-ext-diff", "--name-only", "--ignore-submodules=all", "HEAD").splitlines())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not _SHA.fullmatch(head):
        return None
    return GitState(head, int(seconds) * 1000, new, changed)
