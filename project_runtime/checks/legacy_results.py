"""Check: pre-existing experiment results are present, well-formed and say what the records claim.
This checks result files and the documents that interpret them. It does NOT re-run the experiments."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
which = sys.argv[1] if len(sys.argv) > 1 else ""
SETS = {
    "q1": {
        "json": ["experiments/quantum/q1_circuit_v2.json", "experiments/quantum/q1_baselines_v2.json",
                 "experiments/quantum/q1_llama_llama3.1_8b_v2.json", "experiments/quantum/q1_circuit_v2_1.json"],
        "doc": ("docs/context/project/QUANTUM_WORKSTREAM.md", "negative"),
    },
    "write_path": {
        "json": ["experiments/write_path/hybrid_v1_v2_1.json", "experiments/write_path/signals_v1_v2_1.json", "experiments/write_path/slots_v2_1.json"],
        "doc": ("docs/context/project/WRITE_PATH_EVAL.md", "not integrated"),
    },
}
if which not in SETS:
    print("usage: legacy_results.py q1|write_path")
    sys.exit(2)
spec, problems = SETS[which], []
for rel in spec["json"]:
    p = ROOT / rel
    if not p.exists():
        problems.append(f"missing {rel}")
        continue
    try:
        data = json.loads(p.read_text())
    except json.JSONDecodeError:
        problems.append(f"{rel} is not valid JSON")
        continue
    if not data:
        problems.append(f"{rel} is empty")
doc, phrase = spec["doc"]
dp = ROOT / doc
if not dp.exists() or phrase not in dp.read_text().lower():
    problems.append(f"{doc} does not record '{phrase}'")
print(which, "result files and interpretation:", problems or "present and consistent")
sys.exit(1 if problems else 0)
