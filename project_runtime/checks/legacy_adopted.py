"""Check: every legacy task exists, is completed and is verified by fresh runner evidence."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from project_runtime.manager import TaskManager

m = TaskManager(ROOT)
tasks = {k: v for k, v in m.all().items() if k.startswith("T-LEG-")}
expected = {f"T-LEG-{i:02d}" for i in range(1, 14)}
problems = [f"{t} missing" for t in sorted(expected - set(tasks))]
problems += [f"{k} is {v['status']}, verified={m.is_verified(v)}" for k, v in sorted(tasks.items()) if not m.is_verified(v)]
print(f"legacy tasks: {len(tasks)}; problems: {problems or 'none'}")
sys.exit(1 if problems else 0)
