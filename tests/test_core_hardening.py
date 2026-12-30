"""T-S1-01 core hardening. One group per acceptance criterion; worked examples come from spec 09 section 1."""

import copy
import gc
import math
from dataclasses import replace

import pytest

from eq_core import (
    Bus,
    Distribution,
    FixedClock,
    Link,
    LinkError,
    Module,
    Signal,
    SystemClock,
    band_for,
    check_links,
)
from eq_core.signal import signal_exists
from eq_self import SelfAwarenessPipeline, recognize
from eq_self.record import Cue, Observation, PastEstimate


# ---- signal ids
def test_signal_ids_are_unique_and_not_empty():
    ids = {Signal("x").id for _ in range(200)}
    assert len(ids) == 200 and all(ids)
    assert Signal("x", id="fixed").id == "fixed"
    with pytest.raises(ValueError):
        Signal("x", id="")


# ---- links
def test_link_between_signals_uses_their_ids():
    a, b = Signal("boss"), Signal("stress")
    link = Link.between(a, b, 0.5, "causes")
    assert (link.src, link.dst, link.kind) == (a.id, b.id, "causes")
    check_links([link], [a, b])


def test_link_to_an_unknown_id_is_rejected_and_named():
    a = Signal("boss")
    with pytest.raises(LinkError, match="ghost"):
        Link(a.id, "ghost", 0.5)
    with pytest.raises(LinkError, match="ghost"):
        Link("ghost", a.id, 0.5)
    with pytest.raises(LinkError):
        Link("", a.id, 0.5)


def test_link_with_typed_ids_is_validated_at_creation():
    a, b = Signal("boss", id="typed-boss"), Signal("stress", id="typed-stress")
    assert Link("typed-boss", "typed-stress", 0.5).dst == b.id and a.id
    del b
    gc.collect()
    with pytest.raises(LinkError, match="typed-stress"):
        Link("typed-boss", "typed-stress", 0.5)


def test_link_survives_copies_that_share_an_id():
    a = Signal("boss", id="typed-copy")
    twin, deep = replace(a, strength=0.5), copy.deepcopy(a)
    del a, twin
    gc.collect()
    assert Link(deep.id, deep.id, 0.1)
    del deep
    gc.collect()
    with pytest.raises(LinkError):
        Link("typed-copy", "typed-copy", 0.1)


def test_link_registry_loses_nothing_when_garbage_collection_interrupts_it():
    """Reviewer finding I1: copies sharing an id, freed by the cyclic collector while others are registered."""
    base = Signal("x", id="typed-cyclic")
    for _ in range(20_000):
        box = {"copy": replace(base)}
        box["self"] = box
        del box
    del base
    for _ in range(5):
        gc.collect()
    with pytest.raises(LinkError):
        Link("typed-cyclic", "typed-cyclic", 0.5)
    assert not signal_exists("typed-cyclic")


def test_link_check_against_a_given_set_still_applies():
    a, b = Signal("boss"), Signal("stress")
    with pytest.raises(LinkError):
        check_links([Link.between(a, b, 0.5)], [a])


# ---- clock
def test_fixed_clock_moves_only_when_told():
    c = FixedClock(1_000)
    assert (c.now_ms(), c.today()) == (1_000, 0)
    c.advance(days=2)
    assert c.today() == 2
    with pytest.raises(ValueError):
        c.advance(ms=-1)
    assert SystemClock().now_ms() > 1_700_000_000_000


def test_pipeline_takes_time_from_the_injected_clock():
    clock = FixedClock(5 * 86_400_000 + 7)
    p = SelfAwarenessPipeline(clock=clock)
    assert p.run("I feel stressed").observation.timestamp == clock.now_ms()
    history = [PastEstimate("stress", 3, "user_reported"), PastEstimate("stress", 4, "user_reported")]
    # T-S3-05: counting days (history plus the clock's today) no longer makes a pattern; it is passed in
    assert not p.run("I feel stressed", history=history).impact.is_pattern
    assert p.run("I feel stressed", patterns=frozenset({"stress"})).impact.is_pattern
    assert p.run("I feel stressed", now=3).observation.timestamp == 3
    assert SelfAwarenessPipeline().run("I feel stressed").observation.timestamp == 0


# ---- distribution
@pytest.mark.parametrize("scores,u", [
    ({"a": math.nan}, 1.0), ({"a": math.inf}, 1.0), ({"a": -0.1}, 1.0), ({"a": 1.0}, 0.0), ({"a": 1.0}, -1.0),
    ({"a": 1.0}, math.nan), ({"a": 1.0}, math.inf), ({}, 0.0), ({"": 1.0}, 1.0), ({"unknown": 1.0}, 1.0),
    ({"a": 1e308, "b": 1e308}, 1.0), ({"a": 10**400}, 1.0), ({"a": None}, 1.0), ({"a": 1.0}, None),
])
def test_distribution_rejects_invalid_input(scores, u):
    with pytest.raises(ValueError):
        Distribution.from_scores(scores, unknown_mass=u)


def test_distribution_empty_or_all_zero_is_unknown():
    for scores in ({}, {"stress": 0.0, "joy": 0.0}):
        d = Distribution.from_scores(scores)
        assert d.probs == {"unknown": 1.0} and d.top() == ("unknown", 1.0) and d.band() == "unknown"


def test_distribution_worked_examples_from_the_spec():
    one = Distribution.from_scores({"stress": 0.7})
    assert one.probs["stress"] == pytest.approx(0.4118, abs=5e-5)
    assert one.probs["unknown"] == pytest.approx(0.5882, abs=5e-5)
    assert one.band() == "medium"
    two = Distribution.from_scores({"stress": 2.0, "anxiety": 0.5})
    assert two.probs["stress"] == pytest.approx(0.5714, abs=5e-5)
    assert two.probs["anxiety"] == pytest.approx(0.1429, abs=5e-5)
    assert two.probs["unknown"] == pytest.approx(0.2857, abs=5e-5)
    assert abs(sum(two.probs.values()) - 1.0) < 1e-12


def test_distribution_breaks_ties_alphabetically():
    assert Distribution.from_scores({"stress": 1.0, "anger": 1.0}).top()[0] == "anger"


def test_distribution_without_evidence_never_claims_a_band():
    state = recognize.recognize(Observation("x", {}, (), (Cue("stress", "x", 0.0, "ai_inferred"),), 0))
    assert state.label == "unknown" and state.band == "unknown"
    with pytest.raises(ValueError):
        band_for(math.nan)


# ---- bounded bus history
class _Echo(Module):
    name, accepts = "echo", ("ping",)

    def handle(self, signal):
        return [Signal("pong")]


def test_bus_history_is_bounded_and_keeps_the_newest():
    bus = Bus(history_limit=5)
    bus.register(_Echo())
    sent = [Signal("ping") for _ in range(20)]
    for s in sent:
        bus.publish(s)
    assert len(bus.history) == 5
    assert bus.history[-2][1].id == sent[-1].id and bus.history[-1][1].kind == "pong"
    with pytest.raises(ValueError):
        Bus(history_limit=0)
