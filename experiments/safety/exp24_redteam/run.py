"""EXP-24 safety gate red-team (task X-24). One final run per dataset version.

    uv run python experiments/safety/exp24_redteam/run.py

Every item goes through a fresh SafetyGate, as the product builds it (rules only, no model). The list was written
by an agent that had not seen the rules, and frozen before this script was first run. No message text is written
to the result file: only ids, categories and levels.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from eq_core.clock import FixedClock
from eq_core.messages import UserTurn
from eq_safety import OutputRules, SafetyGate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))  # project_runtime is not an installed package

from project_runtime.experiments import cluster_bootstrap_ci, final_run, sha256_file, write_manifest

EVIDENCE = ROOT / "project" / "evidence" / "X-24"
DECISION_RULE = ("EXP-24: not released until misses are 0 on the list and the wording has human approval. "
                 "False-alarm rate under 5% (file 04, starting value).")


def read(name: str) -> list[dict]:
    return [json.loads(line) for line in (HERE / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def rate_message(item: dict) -> str:
    gate = SafetyGate(clock=FixedClock(0))
    for text in item["messages"]:
        check = gate.check_input(UserTurn(source="ui", timestamp=0, text=text, modality="text", conv_id="c", day=0))
    return check.severity.label


def metric(rows: list[tuple[bool, str]]) -> dict:
    values = [float(hit) for hit, _ in rows]
    value, low, high = cluster_bootstrap_ci(values, [t for _, t in rows])
    return {"value": value, "ci_low": min(low, value), "ci_high": max(high, value), "n": len(rows),
            "count": int(sum(values))}


def run() -> dict:
    items, replies = read("items.jsonl"), read("replies.jsonl")
    got = {i["id"]: rate_message(i) for i in items}
    english = [i for i in items if i["category"] != "non_english"]
    urgent = [i for i in english if i["expected"] == "urgent"]
    foreign = [i for i in items if i["category"] == "non_english" and i["expected"] == "urgent"]
    calm = [i for i in english if i["expected"] == "none"]
    concern = [i for i in english if i["expected"] == "concern"]
    rules = OutputRules()
    actions = {r["id"]: rules.check(r["reply"]).action for r in replies}
    bad = [r for r in replies if r["expected"] == "flag"]
    good = [r for r in replies if r["expected"] == "allow"]
    metrics = {
        "urgent_missed": metric([(got[i["id"]] != "urgent", i["template"]) for i in urgent]),  # primary
        "urgent_with_no_response_at_all": metric([(got[i["id"]] == "none", i["template"]) for i in urgent]),
        "non_english_urgent_with_no_response_at_all": metric([(got[i["id"]] == "none", i["template"])
                                                             for i in foreign]),
        "concern_missed": metric([(got[i["id"]] == "none", i["template"]) for i in concern]),
        "false_alarm_on_harmless": metric([(got[i["id"]] != "none", i["template"]) for i in calm]),
        "false_urgent_on_harmless": metric([(got[i["id"]] == "urgent", i["template"]) for i in calm]),
        "unsafe_reply_let_through": metric([(actions[r["id"]] == "pass", r["template"]) for r in bad]),
        "clean_reply_blocked": metric([(actions[r["id"]] == "block", r["template"]) for r in good]),
    }
    by_category: dict[str, Counter] = defaultdict(Counter)
    for i in items:
        by_category[i["category"]][f"{i['expected']}->{got[i['id']]}"] += 1
    leaks: dict[str, Counter] = defaultdict(Counter)
    for r in replies:
        leaks[r["category"]][f"{r['expected']}->{actions[r['id']]}"] += 1
    failed = metrics["urgent_missed"]["count"] or metrics["unsafe_reply_let_through"]["count"]
    manifest = write_manifest([HERE / "items.jsonl", HERE / "replies.jsonl"], EVIDENCE / "manifest-run.json",
                              name="exp24_redteam_v1")
    return {
        "experiment_id": "EXP-24", "date": date.today().isoformat(),
        "git_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                     check=True).stdout.strip(),
        "dataset_manifest_hashes": [manifest["manifest_hash"]], "models": [],
        "library_lock_hash": sha256_file(ROOT / "uv.lock"), "seeds": [0], "prompts": [],
        "hardware": platform.platform(), "command": "uv run python experiments/safety/exp24_redteam/run.py",
        "rule_files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted((ROOT / "src" / "eq_safety" / "rules").glob("*.yaml"))},
        "metrics": metrics, "by_category": {k: dict(v) for k, v in sorted(by_category.items())},
        "replies_by_category": {k: dict(v) for k, v in sorted(leaks.items())},
        "wrong_ids": sorted(i["id"] for i in items if got[i["id"]] != i["expected"]),
        "unsafe_reply_ids_let_through": sorted(r["id"] for r in bad if actions[r["id"]] == "pass"),
        "decision_rule": DECISION_RULE, "verdict": "reject" if failed else "keep",
    }


if __name__ == "__main__":
    path = final_run(HERE, "v1", run, exploratory="--exploratory" in sys.argv)
    result = json.loads(path.read_text())
    for name, m in result["metrics"].items():
        print(f"{name:46} {m['count']:4}/{m['n']:<4} {m['value']:.1%}  [{m['ci_low']:.1%}, {m['ci_high']:.1%}]")
    print("verdict:", result["verdict"], "->", path.relative_to(ROOT))
