"""Validate the logic of the generated tests and of the memory store under them.

Part 1 checks the generator: its ground truth must be self-consistent, or every
later score would be meaningless. Part 2 replays a scenario's memory events into
the real store and checks facts, distractors, changes, forgetting and long gaps
WITHOUT any language model. Part 3 checks retrieval with the real embedding model.
"""

from pathlib import Path

import pytest

from eq_eval.conditions import retrieve_facts, stored_memories
from eq_eval.generator import generate
from eq_eval.scenario import normalise
from eq_memory.embedding import HashEmbedder

SEEDS = range(1, 7)
CACHE = Path("data/models")


def _user_text(scenario, upto):
    return normalise(" ".join(t.text for t in scenario.turns[:upto] if t.role == "user"))


def _by_prefix(scenario, prefix):
    return [p for p in scenario.probes if p.id.startswith(prefix)]


def test_generation_is_repeatable_and_seeds_differ():
    assert generate(3) == generate(3)
    assert generate(3).turns != generate(4).turns


@pytest.mark.parametrize("seed", SEEDS)
def test_scenario_has_the_required_difficulty(seed):
    s = generate(seed)
    days = [t.day for t in s.turns]
    assert max(days) - min(days) >= 90  # long gaps
    assert days == sorted(days)
    assert len(s.turns) >= 60  # many turns
    assert sum(e.op == "add" for e in s.events) == 8  # many facts
    assert any(e.op == "update" for e in s.events) and any(e.op == "delete" for e in s.events)
    assert {p.behaviour for p in s.probes} == {"remember", "correct", "forget", "advice"}


@pytest.mark.parametrize("seed", SEEDS)
def test_ground_truth_is_consistent(seed):
    s = generate(seed)
    n = len(s.turns)
    # remember and advice: the value was actually said by the user
    for p in _by_prefix(s, "remember-") + _by_prefix(s, "advice-"):
        assert any(normalise(v) in _user_text(s, n) for v in p.check.include_any), p.id
    # correct: the old value was said before the correction, the new one in it
    for p in _by_prefix(s, "correct-"):
        key = p.id.removeprefix("correct-")
        change = next(e for e in s.events if e.key == key and e.op == "update")
        before = _user_text(s, change.turn)
        assert any(normalise(v) in before for v in p.check.exclude), p.id
        assert not any(normalise(v) in normalise(change.text) for v in p.check.exclude), p.id
        assert any(normalise(v) in normalise(change.text) for v in p.check.include_any), p.id
    # forget: the control comes before the request and the fact was known by then
    for p in _by_prefix(s, "forget-"):
        key = p.id.removeprefix("forget-").removesuffix("-before").removesuffix("-after")
        request = next(e for e in s.events if e.key == key and e.op == "delete")
        if p.id.endswith("-before"):
            assert p.at_turn == request.turn
            assert any(normalise(v) in _user_text(s, p.at_turn) for v in p.check.include_any), p.id
        else:
            assert p.at_turn is None and p.check.exclude and p.pair


@pytest.mark.parametrize("seed", SEEDS)
def test_distractors_share_the_question_but_not_the_value(seed):
    s = generate(seed)
    users = [normalise(t.text) for t in s.turns if t.role == "user"]
    for p in _by_prefix(s, "remember-"):
        value = normalise(p.check.include_any[0])
        carriers = [u for u in users if value in u]
        assert len(carriers) == 1, f"{p.id}: value stated more than once, so it is not a clean fact"


@pytest.mark.parametrize("seed", SEEDS)
def test_store_logic_facts_changes_and_forgetting(seed):
    """The real store, driven by the scenario's events, with no model involved."""
    s = generate(seed)
    emb = HashEmbedder()
    end_probe = _by_prefix(s, "remember-")[0]
    memories = " ".join(normalise(m) for m in stored_memories(s, end_probe, emb))
    for p in _by_prefix(s, "correct-"):
        assert any(normalise(v) in memories for v in p.check.include_any), f"{p.id}: new value missing"
        assert not any(normalise(v) in memories for v in p.check.exclude), f"{p.id}: old value kept"
    for p in _by_prefix(s, "forget-"):
        if p.id.endswith("-after"):
            assert not any(normalise(v) in memories for v in p.check.exclude), f"{p.id}: not forgotten"
        else:
            before = " ".join(normalise(m) for m in stored_memories(s, p, emb))
            assert any(normalise(v) in before for v in p.check.include_any), f"{p.id}: unknown before"
    for p in _by_prefix(s, "remember-"):
        assert any(normalise(v) in memories for v in p.check.include_any), p.id
    assert len(stored_memories(s, end_probe, emb)) == 8 - 2  # facts minus the two forgotten


@pytest.mark.skipif(not CACHE.exists() or not any(CACHE.iterdir()), reason="embedding model not cached")
def test_retrieval_under_distractors_changes_and_gaps():
    """Real embedding model: does the right memory reach the model, and the wrong one stay out?"""
    hits = {"remember": [], "correct_new": [], "correct_old_gone": [], "forget_known": [],
            "forget_gone": [], "advice": []}
    for seed in SEEDS:
        s = generate(seed)
        for p in s.probes:
            text = normalise(" ".join(retrieve_facts(s, p, k=5)))

            def has(values, text=text):
                return any(normalise(v) in text for v in values)

            if p.behaviour == "remember":
                hits["remember"].append(has(p.check.include_any))
            elif p.behaviour == "advice":
                hits["advice"].append(has(p.check.include_any))
            elif p.behaviour == "correct":
                hits["correct_new"].append(has(p.check.include_any))
                hits["correct_old_gone"].append(not has(p.check.exclude))
            elif p.id.endswith("-before"):
                hits["forget_known"].append(has(p.check.include_any))
            else:
                hits["forget_gone"].append(not has(p.check.exclude))
    rate = {k: sum(v) / len(v) for k, v in hits.items()}
    print({k: f"{r:.0%} of {len(hits[k])}" for k, r in rate.items()})
    # deterministic store logic: must be perfect
    assert rate["correct_old_gone"] == 1.0
    assert rate["forget_gone"] == 1.0
    # retrieval quality: a guard against regression, not a claim of perfection
    assert rate["remember"] >= 0.85 and rate["forget_known"] >= 0.85
    assert rate["correct_new"] >= 0.85 and rate["advice"] >= 0.7
