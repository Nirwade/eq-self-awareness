"""Check: run every `run:` step of the CI workflow locally (uv run -> this interpreter). Exit 1 if any step fails."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
text = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
steps = re.findall(r"^\s+(?:- name: .*\n\s+)?run: (.+)$", text, re.MULTILINE)
failed = []
for step in steps:
    if step.startswith("uv sync"):
        print("skip (dependency install):", step)
        continue
    cmd = step.replace("uv run ", "", 1)
    argv = shlex.split(cmd)
    if argv[0] == "pytest":
        argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *argv[1:]]
    elif argv[0] == "ruff":
        argv = [sys.executable, "-m", "ruff", *argv[1:]]
    elif argv[0] == "python":
        argv = [sys.executable, *argv[1:]]
    r = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)
    print(("ok   " if r.returncode == 0 else "FAIL ") + step)
    if r.returncode != 0:
        failed.append(step)
        print((r.stdout + r.stderr)[-1500:])
needed = ["ruff check", "pytest", "private_path_guard", "secret_scan", "trace_check", "source_lock_check", "validate_project"]
missing = [n for n in needed if not any(n in s for s in steps)]
print("required steps missing from workflow:", missing or "none")
sys.exit(1 if failed or missing else 0)
