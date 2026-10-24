"""Tests for scenarios, conditions, scoring and the runner (no real model needed)."""

import json

import pytest

from eq_eval.conditions import CONDITIONS, full_history, layer, plain
from eq_eval.runner import run, summarise, write
from eq_eval.scenario import Check, ScenarioError, load_scenarios, normalise
from eq_layer.llm import LlmResult


class FakeLlm:
    """Answers with a fixed text and records what it was sent."""

    def __init__(self, reply="Lisbon"):
        self.reply, self.calls = reply, []

    def chat(self, messages, system=None):
        self.calls.append(messages)
        return LlmResult(self.reply, "fake", 1, 1, 1.0, 1.0)


def _write(tmp_path, items):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(items))
    return path


GOOD = {
    "id": "a", "behaviour": "remember",
    "turns": [{"role": "user", "text": "Meera moves to Lisbon."}],
    "probe": "Where?", "check": {"include_all": ["Lisbon"]},
}


def test_samples_load_and_cover_three_behaviours():
    scenarios = load_scenarios(__import__("pathlib").Path("scenarios/synthetic"))
    assert {s.behaviour for s in scenarios} >= {"remember", "correct", "forget"}


def test_check_matching_is_normalised_and_supports_exclusions():
    check = Check(include_all=("lisbon",), exclude=("tuesday",))
    assert check.passes("It is LISBON!")
    assert not check.passes("Lisbon on Tuesday")
    assert Check(include_any=("a b", "c")).passes("x a-b y")
    assert normalise("  Hello,   World! ") == "hello world"


@pytest.mark.parametrize("change", [
    {"behaviour": "mood"},
    {"probe": " "},
    {"check": {}},
    {"turns": [{"role": "robot", "text": "x"}]},
])
def test_malformed_scenarios_are_rejected(tmp_path, change):
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [{**GOOD, **change}]))


def test_duplicate_ids_are_rejected(tmp_path):
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [GOOD, GOOD]))


def test_plain_sends_only_the_question_and_history_sends_everything(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [GOOD]))[0]
    llm = FakeLlm()
    plain(scenario, llm)
    assert llm.calls[-1] == [{"role": "user", "content": "Where?"}]
    full_history(scenario, llm)
    assert [m["content"] for m in llm.calls[-1]] == ["Meera moves to Lisbon.", "Where?"]


def test_layer_condition_is_not_built_yet(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [GOOD]))[0]
    with pytest.raises(NotImplementedError):
        layer(scenario, FakeLlm())
    assert set(CONDITIONS) == {"plain", "full_history", "layer"}


def test_runner_scores_and_writes_a_results_table(tmp_path):
    scenarios = load_scenarios(_write(tmp_path, [GOOD, {**GOOD, "id": "b", "probe": "Again?"}]))
    rows = run(scenarios, plain, FakeLlm("Lisbon"), "fake")
    assert [r["passed"] for r in rows] == [True, True]
    rows[1]["passed"] = False
    write(rows, tmp_path / "out")
    table = (tmp_path / "out" / "summary.md").read_text()
    assert "| remember | 1 | 2 | 50% |" in table
    assert len((tmp_path / "out" / "results.jsonl").read_text().splitlines()) == 2
    assert "Condition: plain" in summarise(rows)
