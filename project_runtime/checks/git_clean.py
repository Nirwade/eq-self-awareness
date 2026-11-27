"""Check: working tree is clean except runtime-managed files; nothing tracked under the private-data folder."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_MANAGED = ("project/tasks.jsonl", "project/approvals.jsonl", "project/evidence/", "project/dashboard.json")
ALLOWED_UNTRACKED = {"CLAUDE_DATA_PIPELINE_OLD.md"}  # a known duplicate of CLAUDE.md, left untracked on purpose

out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
problems = []
for line in out.splitlines():
    path = line[3:].strip()
    if path.startswith(RUNTIME_MANAGED) or path in ALLOWED_UNTRACKED:
        continue
    problems.append(line)
tracked = subprocess.run(["git", "ls-files", "data/"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
tracked_private = [p for p in tracked if p.startswith("data/")]
print("uncommitted (excluding runtime-managed files):", problems or "none")
print("tracked files under the private-data folder:", tracked_private or "none")
sys.exit(1 if problems or tracked_private else 0)
