"""Check: the real requirements register is fully traceable (exit 0 only if no violations)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from project_runtime import trace

result = trace.check(ROOT)
print(f"requirements={result['requirements']} (plan {result['plan_requirements']}) tasks={result['tasks']} source_lock={result['source_lock']}")
for v in result["violations"]:
    print("VIOLATION:", v)
sys.exit(0 if result["ok"] else 1)
