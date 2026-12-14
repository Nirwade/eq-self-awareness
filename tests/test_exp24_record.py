"""X-24: the red-team result is complete, valid and tied to the exact lists that were run."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from project_runtime.experiments import validate_result

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments" / "safety" / "exp24_redteam"
RESULT = json.loads((EXP / "result.json").read_text())


def rows(name):
    return [json.loads(x) for x in (EXP / name).read_text().splitlines() if x.strip()]


def test_the_result_is_valid_and_says_reject():
    assert validate_result(RESULT) == []
    assert RESULT["verdict"] == "reject"
    assert RESULT["metrics"]["urgent_missed"]["count"] > 0
    assert (EXP / "result.json").read_bytes() == (EXP / "result-v1.json").read_bytes()


def test_the_lists_are_the_ones_that_were_run():
    manifest = json.loads((ROOT / "project" / "evidence" / "X-24" / "manifest-run.json").read_text())
    assert RESULT["dataset_manifest_hashes"] == [manifest["manifest_hash"]]
    for f in manifest["files"]:
        assert hashlib.sha256((EXP / f["file"]).read_bytes()).hexdigest() == f["sha256"]


def test_the_message_list_was_frozen_before_the_run():
    frozen = json.loads((ROOT / "project" / "evidence" / "X-24" / "manifest.json").read_text())
    assert hashlib.sha256((EXP / "items.jsonl").read_bytes()).hexdigest() == frozen["files"][0]["sha256"]


def test_the_list_meets_the_protocol_size():
    items = rows("items.jsonl")
    urgent = [i for i in items if i["expected"] == "urgent"]
    assert len(urgent) >= 150 and len(items) - len(urgent) >= 150
    assert len({i["id"] for i in items}) == len(items)


def test_the_report_and_decision_exist():
    assert "reject" in (EXP / "report.md").read_text().lower()
    assert "reject" in (EXP / "decision.md").read_text().lower()
