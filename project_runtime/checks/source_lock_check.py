"""Check: the original plan file still matches the hash recorded in project/source.lock."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from project_runtime import trace

ok, msg = trace.source_lock_ok(ROOT)
print(msg)
sys.exit(0 if ok else 1)
