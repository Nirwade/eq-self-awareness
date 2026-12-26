"""X-03: the experiment's counting matches the real person model, and its timelines are what PLAN.md says."""

from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Namespace, NotFound, TurnRole
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import ClaimStatus, Layer, PersonModel
from eq_person.model import DAY_MS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "person" / "exp03_pattern"))
import sim
import stray

T0 = 1_800_000_000_000


def real(tmp_path, events: list[sim.Evidence]) -> tuple[int | None, bool]:
    """Feed a timeline to the shipped PersonModel: (first promotion day, closed after promotion)."""
    now = [T0]
    search = MemorySearch.open(tmp_path, Namespace("synthetic"), HashEmbedder(), "exact")
    turns = TurnLog(search.store, lambda: now[0])
    model = PersonModel(search.store, lambda: now[0])
    promoted, ever, closed = None, set(), False
    for i, e in enumerate(events):
        now[0] = T0 + e.day * DAY_MS
        turns.add_turn("c", TurnRole.USER, "synthetic", turn_id=f"t{i}", at=now[0])
        if e.polarity is sim.Polarity.SUPPORT:
            claim = model.observe("state", "tense", e.source, turn_id=f"t{i}")
        else:
            try:
                claim = model.contradict("state", "tense", e.source, turn_id=f"t{i}")
            except NotFound:
                continue
        asked = model.pattern_question()  # D-104 came after EXP-03: someone who always says yes gets the measured rule
        if asked is not None:
            confirmed = model.confirm(asked.claim_id, Actor.HUMAN)
            claim = confirmed if confirmed.claim_id == claim.claim_id else claim
        if claim.layer is not Layer.CURRENT:
            ever.add(claim.claim_id)
            promoted = e.day if promoted is None else promoted
        if claim.status is ClaimStatus.SUPERSEDED and claim.claim_id in ever:
            closed = True
    search.close()
    return promoted, closed


@pytest.mark.parametrize("kind", sim.MAIN_TYPES + sim.SENSITIVITY_TYPES)
def test_beta_rule_matches_the_shipped_person_model(tmp_path, kind):
    beta = next(r for r in sim.CARD_RULES if r.name == "beta")
    for i, events in enumerate(sim.timelines(kind, 7, 6)):
        folder = tmp_path / str(i)
        folder.mkdir()
        outcome = sim.run(events, beta)
        assert real(folder, events) == (outcome.promoted_day, outcome.closed_after_promotion), i


def test_timelines_repeat_for_a_seed_and_differ_between_seeds():
    assert sim.timelines("habit", 1, 5) == sim.timelines("habit", 1, 5)
    assert sim.timelines("habit", 1, 5) != sim.timelines("habit", 2, 5)


def test_a_quiet_bad_week_has_no_contradictions_and_fading_stops():
    assert all(e.polarity is sim.Polarity.SUPPORT for t in sim.timelines("bad_week_quiet", 1, 50) for e in t)
    fading = sim.timelines("fading", 1, 200)
    supports = [e.day for t in fading for e in t if e.polarity is sim.Polarity.SUPPORT]
    assert sum(d >= 45 for d in supports) < 0.1 * len(supports)


def test_rules_count_distinct_days_and_spans():
    say = lambda *days: [sim.Evidence(d, sim.Polarity.SUPPORT, sim.SourceType.USER_STATED) for d in days]
    rules = {r.name: r for r in sim.CARD_RULES + sim.WIDENED_RULES}
    assert sim.run(say(0, 0, 0), rules["days3"]).promoted_day is None
    assert sim.run(say(0, 1, 2), rules["days3"]).promoted_day == 2
    assert sim.run(say(0, 1, 2), rules["days5"]).promoted_day is None
    assert sim.run(say(0, 1, 2), rules["none"]).promoted_day is None
    assert sim.run(say(0, 1, 2), rules["beta_d3_s14"]).promoted_day is None
    assert sim.run(say(0, 1, 2, 14), rules["beta_d3_s14"]).promoted_day == 14


def test_the_addendum_at_the_planned_stray_rate_makes_the_same_timelines():
    for kind in ("bad_week", "habit", "fading"):
        a, b = random.Random(5), random.Random(5)
        assert [sim.timeline(kind, a) for _ in range(30)] == [stray.timeline(kind, b, 0.02) for _ in range(30)]
