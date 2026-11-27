"""Check: nothing under the private-data folder is tracked by git."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
bad = [p for p in tracked if p.startswith("data/")]
print("tracked files under the private-data folder:", bad or "none")
sys.exit(1 if bad else 0)
