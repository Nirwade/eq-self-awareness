"""EXP-04 record: the frozen files are unchanged, the data is what the card says, and the verdict follows from
the saved predictions. No model is loaded here."""

import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from eq_eval import actions_v2
from eq_eval.action_metrics import score

HERE = Path("experiments/write_path/exp04_fresh")


def module(name):
    spec = importlib.util.spec_from_file_location(f"exp04_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    path = list(sys.path)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = path
    return mod


def rows():
    return [json.loads(x) for x in (HERE / "dataset_v3.jsonl").read_text(encoding="utf-8").splitlines()]


def result():
    return json.loads((HERE / "result-v3.json").read_text(encoding="utf-8"))


def test_frozen_files_are_unchanged_and_are_what_was_run():
    frozen = json.loads((HERE / "frozen.json").read_text(encoding="utf-8"))["files"]
    assert {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in frozen} == frozen
    assert result()["frozen"] == frozen


def test_dataset_is_reproducible_and_meets_the_card():
    generator = module("generate_v3")
    assert generator.render(generator.build()) == (HERE / "dataset_v3.jsonl").read_text(encoding="utf-8")
    data = rows()
    labels = Counter(e["label"] for e in data)
    assert len(data) >= 500 and labels["delete"] >= 150 and len({e["template_id"] for e in data}) >= 40


def test_no_fact_type_or_wording_is_reused_from_v2():
    generator = module("generate_v3")
    assert not {s.key for s in generator.SPECS} & {s.key for s in actions_v2.SPECS}
    names = ("NEUTRAL", "ADD_CUED", "UPDATE_CUED", "REPLACE_DELETE", "ELLIPTICAL", "DELETE", "DELETE_BARE",
             "NONE_FORGET_TALK", "NONE_QUESTION", "NONE_GENERIC")
    old = {w for n in names for w in getattr(actions_v2, n)} - {"{Q}", "{S}"}
    assert not old & {w for n in names for w in getattr(generator, n)}


def test_scores_and_verdict_follow_from_the_predictions():
    r, truth = result(), [e["label"] for e in rows()]
    run = module("run")
    for name, predicted in r["predictions"].items():
        again = score(truth, predicted)
        assert {k: r["metrics"][name][k] for k in again} == again
    b4, both, c2 = (r["predictions"][n] for n in ("B4", "B4 + signals", "C2"))
    assert c2 == ["delete" if a == "delete" else s for a, s in zip(b4, both, strict=True)]
    assert r["verdict"] == ("pass" if run.passed(r["metrics"]["C2"]) else "fail") == "fail"
    assert r["classifier_to_use"] is None
    assert all(m["recall"]["delete"] < 0.98 for m in r["metrics"].values())


@pytest.mark.parametrize(("f1", "delete", "expected"),
                         [(0.80, 0.98, True), (0.7999, 1.0, False), (0.95, 0.9799, False)])
def test_the_decision_rule_needs_both(f1, delete, expected):
    assert module("run").passed({"macro_f1": f1, "recall": {"delete": delete}}) is expected


def test_the_report_and_decision_log_quote_the_result():
    metrics = result()["metrics"]
    report = (HERE / "report.md").read_text(encoding="utf-8")
    for name, m in metrics.items():
        line = next(x for x in report.splitlines() if x.startswith(f"| {name} |"))
        for key in (m["macro_f1"], m["recall"]["delete"], m["false_delete_rate"], m["lost_update_rate"]):
            assert f"{key:.3f}" in line
    log = Path("docs/context/claude/DECISION_LOG.md").read_text(encoding="utf-8")
    entry = log[log.index("### D-094"):]
    c2 = metrics["C2"]
    assert f"{c2['macro_f1']:.3f}" in entry and f"{c2['recall']['delete']:.3f}" in entry


def test_the_run_cannot_be_repeated():
    with pytest.raises(SystemExit, match="runs once"):
        module("run").main()
