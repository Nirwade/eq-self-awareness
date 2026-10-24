"""Privacy guard (sprint 1, task S1-5).

Real personal data lives only under the git-ignored private folder and must never
be tracked, committed or readable by the coding assistant. These tests fail if
that setup is weakened.
"""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = "data/private"


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def test_private_folder_is_ignored_by_git():
    assert _git("check-ignore", "-q", f"{PRIVATE}/any_file.txt").returncode == 0


def test_nothing_under_data_is_tracked():
    assert _git("ls-files", "data").stdout.strip() == ""


def test_no_tracked_file_sits_in_a_private_path():
    tracked = _git("ls-files").stdout.splitlines()
    assert [p for p in tracked if "private" in p.split("/") and not p.startswith("tests/")] == []


def test_assistant_is_denied_read_and_edit_of_private_folder():
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    deny = settings["permissions"]["deny"]
    assert any(rule.startswith("Read(") and PRIVATE in rule for rule in deny)
    assert any(rule.startswith("Edit(") and PRIVATE in rule for rule in deny)
