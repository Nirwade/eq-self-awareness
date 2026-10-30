"""Tests for scenarios, conditions, scoring and the runner (no real model needed)."""

import json
from pathlib import Path

import pytest

from eq_eval.conditions import CONDITIONS, full_history, layer, plain
from eq_eval.runner import run, summarise, units, write
from eq_eval.scenario import Check, ScenarioError, load_scenarios, normalise
from eq_layer.llm import LlmResult


class FakeLlm:
    """Answers with a fixed text and records what it was sent."""

    num_ctx = 100

    def __init__(self, reply="Lisbon", prompt_tokens=10):
        self.reply, self.calls, self.prompt_tokens = reply, [], prompt_tokens

    def chat(self, messages, system=None):
        self.calls.append(messages)
        return LlmResult(self.reply, "fake", self.prompt_tokens, 1, 1.0, 1.0)


def _write(tmp_path, items):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(items))
    return path


OLD = {
    "id": "a", "behaviour": "remember",
    "turns": [{"role": "user", "text": "Meera moves to Lisbon."}],
    "probe": "Where?", "check": {"include_all": ["Lisbon"]},
}
NEW = {
    "id": "b",
    "turns": [{"role": "user", "text": "A", "day": 0}, {"role": "user", "text": "B", "day": 5},
              {"role": "user", "text": "C", "day": 9}],
    "events": [{"turn": 0, "op": "add", "key": "k", "text": "A fact"}],
    "probes": [
        {"id": "p1", "behaviour": "forget", "question": "Q?", "at_turn": 2, "pair": "f",
         "check": {"include_any": ["x"]}},
        {"id": "p2", "behaviour": "forget", "question": "Q?", "pair": "f", "check": {"exclude": ["x"]}},
    ],
}


def test_samples_load_and_cover_three_behaviours():
    scenarios = load_scenarios(Path("scenarios/synthetic/samples.json"))
    assert {p.behaviour for s in scenarios for p in s.probes} >= {"remember", "correct", "forget"}


def test_check_matching_is_normalised_and_supports_exclusions():
    check = Check(include_all=("lisbon",), exclude=("tuesday",))
    assert check.passes("It is LISBON!")
    assert not check.passes("Lisbon on Tuesday")
    assert Check(include_any=("a b", "c")).passes("x a-b y")
    assert normalise("  Hello,   World! ") == "hello world"


@pytest.mark.parametrize("change", [
    {"behaviour": "mood"}, {"probe": " "}, {"check": {}},
    {"turns": [{"role": "robot", "text": "x"}]},
])
def test_malformed_old_format_scenarios_are_rejected(tmp_path, change):
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [{**OLD, **change}]))


@pytest.mark.parametrize("bad_event", [
    {"turn": 9, "op": "add", "key": "k", "text": "x"},
    {"turn": 0, "op": "rename", "key": "k", "text": "x"},
    {"turn": 0, "op": "add", "key": "k", "text": ""},
])
def test_bad_events_are_rejected(tmp_path, bad_event):
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [{**NEW, "events": [bad_event]}]))


def test_probe_must_point_inside_the_conversation(tmp_path):
    probes = [{**NEW["probes"][0], "at_turn": 99}]
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [{**NEW, "probes": probes}]))


def test_duplicate_ids_are_rejected(tmp_path):
    with pytest.raises(ScenarioError):
        load_scenarios(_write(tmp_path, [OLD, OLD]))


def test_conditions_send_the_right_context(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [NEW]))[0]
    early, late = scenario.probes
    llm = FakeLlm()
    plain(scenario, late, llm)
    assert llm.calls[-1] == [{"role": "user", "content": "Q?"}]
    full_history(scenario, early, llm)  # at_turn=2: only the first two turns are visible
    assert [m["content"] for m in llm.calls[-1]] == ["A", "B", "Q?"]
    full_history(scenario, late, llm)
    assert [m["content"] for m in llm.calls[-1]] == ["A", "B", "C", "Q?"]


def test_layer_condition_is_not_built_yet(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [NEW]))[0]
    with pytest.raises(NotImplementedError):
        layer(scenario, scenario.probes[0], FakeLlm())
    assert set(CONDITIONS) == {"plain", "full_history", "memory_scripted", "layer"}


def test_paired_probes_pass_only_if_both_parts_pass(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [NEW]))[0]
    both = run([scenario], plain, FakeLlm("x"), "fake")  # control passes, 'after' fails
    assert [r["passed"] for r in both] == [True, False]
    assert units(both) == [("forget", False)]
    nothing = run([scenario], plain, FakeLlm("no idea"), "fake")  # never knew: control fails
    assert units(nothing) == [("forget", False)]


def test_runner_flags_prompts_that_hit_the_context_limit(tmp_path):
    scenario = load_scenarios(_write(tmp_path, [NEW]))[0]
    rows = run([scenario], plain, FakeLlm("x", prompt_tokens=100), "fake")
    assert all(r["context_limit_hit"] for r in rows)
    assert "Prompts at the context limit: 2" in summarise(rows)


def test_runner_writes_a_results_table(tmp_path):
    scenarios = load_scenarios(_write(tmp_path, [OLD, {**OLD, "id": "c", "probe": "Again?"}]))
    rows = run(scenarios, plain, FakeLlm("Lisbon"), "fake")
    rows[1]["passed"] = False
    write(rows, tmp_path / "out")
    table = (tmp_path / "out" / "summary.md").read_text()
    assert "| remember | 1 | 2 | 50% |" in table
    assert len((tmp_path / "out" / "results.jsonl").read_text().splitlines()) == 2
