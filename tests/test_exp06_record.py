"""The record of EXP-06 is complete and says what its own rows say (the experiment itself is not rerun here)."""

import hashlib
import json
from pathlib import Path

import pytest

from project_runtime.experiments import validate_result

HERE = Path(__file__).resolve().parents[1] / "experiments" / "memory" / "exp06_delete"
POINTS = {"inside_transaction", "database", "vector_index", "backups", "mid_backup_wipe", "sweep"}


def load(version):
    return json.loads((HERE / f"result-{version}.json").read_text())


@pytest.mark.parametrize("version", ["v1", "v2", "v3", "v4", "v5"])
def test_each_result_is_well_formed_and_its_verdict_follows_its_rows(version):
    result = load(version)
    assert validate_result(result) == []
    assert result["verdict"] == ("keep" if all(r["passed"] for r in result["rows"]) else "reject")
    for row in result["rows"]:
        assert row["passed"] == (not row["residual"] and all(row["checks"].values())), row["case"]


def test_the_deciding_run_covers_the_card():
    rows = load("v5")["rows"]
    assert len(rows) == len({r["case"] for r in rows}) == 126
    assert {(r["mode"], r["backend"]) for r in rows if r["arm"] == "activity"} == {
        (m, b) for m in ("memory_forget", "direct", "keep", "question") for b in ("turbovec", "exact")}
    assert {r["point"] for r in rows if r["arm"] == "activity_crash"} == POINTS
    assert sum(r["arm"] == "matrix" for r in rows) >= 50
    assert {(r["point"], r["backend"]) for r in rows if r["arm"] == "crash"} == {
        (p, b) for p in POINTS for b in ("turbovec", "exact")}
    assert {r["removal"] for r in rows if r["arm"] == "turn"} == {"erase", "conversation", "expire", "redact"}
    assert all(r["passed"] and not r["residual"] for r in rows)


def test_the_cases_are_the_ones_in_the_manifest():
    manifest = json.loads((HERE / "manifest.json").read_text())
    digest = hashlib.sha256((HERE / "items.jsonl").read_bytes()).hexdigest()
    assert [f["sha256"] for f in manifest["files"]] == [digest]
    assert load("v5")["dataset_manifest_hashes"] == [manifest["manifest_hash"]]
    assert [json.loads(line)["case"] for line in (HERE / "items.jsonl").read_text().splitlines()] == [
        r["case"] for r in load("v5")["rows"]]


def test_the_failed_first_run_is_kept():
    failed = [r for r in load("v1")["rows"] if not r["passed"]]
    assert load("v1")["verdict"] == "reject" and {r["arm"] for r in failed} == {"turn"}


def test_the_decision_and_report_are_there():
    assert "result-v5.json" in (HERE / "decision.md").read_text()
    assert "do **not exist yet**" in (HERE / "report.md").read_text()
