"""Experiment toolkit (T-S0-13): manifests, cluster bootstrap, result schema, one-shot final run, blind sheet."""

import json
import statistics

import pytest

from project_runtime import experiments as ex


def good_result(**kw):
    base = {
        "experiment_id": "EXP-99", "date": "2026-11-27", "git_commit": "abc1234", "dataset_manifest_hashes": ["h1"],
        "models": [{"name": "llama3.1:8b", "digest": "sha256:deadbeef"}], "library_lock_hash": "l1", "seeds": [0],
        "prompts": ["p1"], "hardware": "M5", "command": "run", "decision_rule": "keep if better by 5 points",
        "metrics": {"f1": {"value": 0.8, "ci_low": 0.7, "ci_high": 0.9, "n": 300}}, "verdict": "keep",
    }
    base.update(kw)
    return base


def test_manifest_records_hashes_sizes_and_splits(tmp_path):
    a, b = tmp_path / "train.jsonl", tmp_path / "test.jsonl"
    a.write_text("x\n")
    b.write_text("yy\n")
    m = ex.write_manifest([a, b], tmp_path / "manifest.json", name="v1", splits={"train.jsonl": "train", "test.jsonl": "test"})
    by = {e["file"]: e for e in m["files"]}
    assert by["train.jsonl"]["sha256"] == ex.sha256_file(a) and by["test.jsonl"]["bytes"] == 3 and by["test.jsonl"]["split"] == "test"
    a.write_text("changed\n")
    again = ex.write_manifest([a, b], tmp_path / "m2.json", name="v1")
    assert again["manifest_hash"] != m["manifest_hash"]  # any change to the data changes the manifest hash


def test_cluster_bootstrap_matches_known_intervals():
    # 100 clusters, one 0/1 value each, half ones: the mean is 0.5 and its standard error is 0.05,
    # so a 95% interval is about 0.5 +/- 0.098.
    values = [1.0] * 50 + [0.0] * 50
    point, lo, hi = ex.cluster_bootstrap_ci(values, list(range(100)), seed=1)
    assert point == pytest.approx(0.5)
    assert 0.38 < lo < 0.43 and 0.57 < hi < 0.62
    # identical values give a zero-width interval
    p, lo, hi = ex.cluster_bootstrap_ci([0.3] * 40, [i % 8 for i in range(40)], seed=1)
    assert lo == hi == p == pytest.approx(0.3)


def test_clustering_widens_the_interval_when_rows_are_not_independent():
    rows = [1.0] * 25 + [0.0] * 25 + [1.0] * 25 + [0.0] * 25  # four templates of 25 rows each, perfectly alike within a template
    one_per_row = ex.cluster_bootstrap_ci(rows, list(range(100)), seed=2)
    by_template = ex.cluster_bootstrap_ci(rows, [i // 25 for i in range(100)], seed=2)
    assert (by_template[2] - by_template[1]) > 2 * (one_per_row[2] - one_per_row[1])


def test_bootstrap_is_reproducible_and_validates_input():
    v, c = [0.0, 1.0, 1.0, 0.0] * 5, list(range(20))
    assert ex.cluster_bootstrap_ci(v, c, seed=7) == ex.cluster_bootstrap_ci(v, c, seed=7)
    with pytest.raises(ValueError):
        ex.cluster_bootstrap_ci([1.0], [1, 2])
    assert ex.cluster_bootstrap_ci([1, 2, 3, 4], [0, 1, 2, 3], stat=statistics.median, seed=1)[0] == 2.5


def test_result_schema_accepts_a_good_result_and_names_every_problem():
    assert ex.validate_result(good_result()) == []
    bad = good_result(verdict="great", models=[{"name": "x"}], metrics={"f1": {"value": 0.95, "ci_low": 0.7, "ci_high": 0.9, "n": 5}})
    errs = ex.validate_result(bad)
    assert any("verdict" in e for e in errs) and any("digest" in e for e in errs) and any("outside its interval" in e for e in errs)
    incomplete = good_result()
    del incomplete["git_commit"]
    assert "missing git_commit" in ex.validate_result(incomplete)


def test_final_run_refuses_a_second_run_on_the_same_dataset_version(tmp_path):
    path = ex.final_run(tmp_path, "v3", good_result)
    assert path.name == "result-v3.json" and json.loads(path.read_text())["verdict"] == "keep"
    assert oct(path.stat().st_mode)[-3:] == "444"  # the result file is read-only
    with pytest.raises(FileExistsError):
        ex.final_run(tmp_path, "v3", good_result)
    ex.final_run(tmp_path, "v4", good_result)  # a new dataset version is allowed


def test_exploratory_runs_are_kept_apart_and_cannot_decide(tmp_path):
    ex.final_run(tmp_path, "v3", good_result)
    p = ex.final_run(tmp_path, "v3", good_result, exploratory=True)
    out = json.loads(p.read_text())
    assert p.name.startswith("exploratory-v3-") and out["verdict"] == "inconclusive" and out["exploratory"]
    assert (tmp_path / "result-v3.json").exists()


def test_final_run_rejects_an_invalid_result_and_leaves_no_file(tmp_path):
    with pytest.raises(ValueError):
        ex.final_run(tmp_path, "v1", lambda: {"experiment_id": "x"})
    assert not list(tmp_path.glob("result-*.json"))


def test_blind_sheet_hides_conditions_randomises_and_keeps_a_key():
    items = [{"id": f"s{i}", "prompt": "q", "answers": {"plain": f"plain {i}", "eq": f"eq {i}"}} for i in range(6)]
    rows, key = ex.blind_sheet(items, ["plain", "eq"], seed=3)
    assert len(rows) == 12 and set(key.values()) == {"plain", "eq"}
    assert not any(c in json.dumps(r) for r in rows for c in ("plain", "eq", "condition") if c in ("condition",))
    assert all(set(r) == {"row", "scenario", "prompt", "answer"} for r in rows)  # no condition field on the sheet
    by_row = {r["row"]: r["answer"] for r in rows}
    assert all(by_row[rid].startswith(cond) for rid, cond in key.items())  # the key decodes correctly
    orders = {tuple(key[f"s{i}-{a}"] for a in "AB") for i in range(6)}
    assert len(orders) == 2  # across scenarios the order is not always the same
    assert ex.blind_sheet(items, ["plain", "eq"], seed=3) == (rows, key)  # reproducible
