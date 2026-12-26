"""The record of EXP-05 is complete and says what its own rows say (the models are not rerun here)."""

import hashlib
import importlib.util
import json
from pathlib import Path

from project_runtime.experiments import validate_result

HERE = Path(__file__).resolve().parents[1] / "experiments" / "memory" / "exp05_dups"


def load(name):
    spec = importlib.util.spec_from_file_location(f"exp05_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RUN = load("run")
RESULT = json.loads((HERE / "result-v1.json").read_text())
PAIRS = [json.loads(line) for line in (HERE / "pairs.jsonl").read_text().splitlines()]


def entry(wrong_near=0, update=0.0, overall=0.0):
    return {"wrong_merge_near": {"count": wrong_near}, "wrong_merge_update": {"value": update},
            "wrong_merge": {"value": overall}}


def test_the_pairs_are_the_frozen_ones_and_the_splits_do_not_share_a_family():
    manifest = json.loads((HERE / "manifest.json").read_text())
    assert manifest["files"][0]["sha256"] == hashlib.sha256((HERE / "pairs.jsonl").read_bytes()).hexdigest()
    assert RESULT["dataset_manifest_hashes"] == [manifest["manifest_hash"]]
    generate = load("generate")
    assert generate.pairs(generate.VAL, "val") + generate.pairs(generate.TEST, "test") == PAIRS
    test = [p for p in PAIRS if p["split"] == "test"]
    assert len(test) >= 400 and sum(p["label"] == "near" for p in test) >= 150
    assert not {p["family"] for p in test} & {p["family"] for p in PAIRS if p["split"] == "val"}


def test_the_result_is_well_formed_and_its_numbers_follow_its_rows():
    assert validate_result(RESULT) == []
    assert [{k: r[k] for k in PAIRS[0]} for r in RESULT["rows"]] == PAIRS
    for split, name in (("val", "validation"), ("test", "test")):
        assert RUN.table([r for r in RESULT["rows"] if r["split"] == split]) == RESULT[name]
    assert (RESULT["threshold"], RESULT["verdict"]) == RUN.decide(RESULT["validation"], RESULT["test"])


def test_a_pair_merges_only_when_close_and_implied_both_ways():
    row = {"cosine": 0.93, "entail_ab": 0.9, "entail_ba": 0.69}
    assert not RUN.merged(row, 0.92, True) and RUN.merged(row, 0.92, False)
    assert not RUN.merged(row, 0.96, False)
    assert RUN.merged({**row, "entail_ba": 0.7}, 0.92, True)


def test_one_merged_decoy_or_two_merged_updates_in_a_hundred_is_not_acceptable():
    assert RUN.acceptable(entry())
    assert not RUN.acceptable(entry(wrong_near=1))
    assert not RUN.acceptable(entry(update=0.02))
    assert not RUN.acceptable(entry(overall=0.02))


def test_the_threshold_comes_from_validation_and_test_only_confirms_it():
    bad, good = entry(wrong_near=1), entry()
    val = {"nli@0.88": bad, "nli@0.92": good, "nli@0.96": good}
    assert RUN.decide(val, {"nli@0.92": good}) == (0.92, "keep")
    assert RUN.decide(val, {"nli@0.92": bad, "nli@0.96": good}) == (0.92, "reject")
    assert RUN.decide(dict.fromkeys(val, bad), {}) == (None, "reject")


def test_the_report_and_decision_are_there():
    assert "result-v1.json" in (HERE / "decision.md").read_text()
    assert "synthetic" in (HERE / "report.md").read_text()
