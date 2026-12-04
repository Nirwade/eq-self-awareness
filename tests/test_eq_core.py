import pytest

from eq_core import (
    Bus,
    BusError,
    Distribution,
    Link,
    Module,
    Signal,
    band_for,
    find_conflicts,
)


def test_signal_rejects_bad_values():
    with pytest.raises(ValueError):
        Signal("x", strength=1.5)
    with pytest.raises(ValueError):
        Signal("x", polarity=2)
    with pytest.raises(ValueError):
        Signal("")


def test_link_attracts_or_repels():
    a, b = Signal("a"), Signal("b")
    assert Link.between(a, b, 0.5).attracts
    assert Link.between(a, b, -0.5).repels
    with pytest.raises(ValueError):
        Link.between(a, b, 2)


class _Echo(Module):
    def __init__(self, name, accepts, emits):
        self.name, self.accepts, self._emits = name, (accepts,), emits

    def handle(self, signal):
        return [Signal(self._emits, source=self.name)]


def test_bus_routes_signals_through_a_chain_in_order():
    bus = Bus()
    bus.register(_Echo("one", "a", "b"))
    bus.register(_Echo("two", "b", "c"))
    kinds = [s.kind for s in bus.publish(Signal("a"))]
    assert kinds == ["a", "b", "c"]


def test_bus_ignores_signals_nobody_accepts_and_blocks_loops():
    bus = Bus()
    assert [s.kind for s in bus.publish(Signal("nobody"))] == ["nobody"]
    loop = Bus(max_hops=5)
    loop.register(_Echo("ping", "a", "b"))
    loop.register(_Echo("pong", "b", "a"))
    with pytest.raises(BusError):
        loop.publish(Signal("a"))


def test_bus_refuses_duplicate_module_names():
    bus = Bus()
    bus.register(_Echo("x", "a", "b"))
    with pytest.raises(BusError):
        bus.register(_Echo("x", "a", "b"))


def test_distribution_keeps_unknown_and_shrinks_it_with_evidence():
    none = Distribution.from_scores({})
    assert none.top()[0] == "unknown"
    weak = Distribution.from_scores({"stress": 0.5})
    strong = Distribution.from_scores({"stress": 3.0})
    assert strong.probs["unknown"] < weak.probs["unknown"]
    assert sum(strong.probs.values()) == pytest.approx(1.0)
    assert strong.top()[0] == "stress"


def test_bands_are_plain():
    assert band_for(0) == "unknown"
    assert band_for(0.2) == "low"
    assert band_for(0.5) == "medium"
    assert band_for(0.8) == "high"


def test_conflicts_need_same_subject_and_opposite_polarity():
    a = Signal("claim", {"subject": "job"}, polarity=1)
    b = Signal("claim", {"subject": "job"}, polarity=-1)
    c = Signal("claim", {"subject": "pet"}, polarity=-1)
    found = find_conflicts([a, b, c])
    assert len(found) == 1 and found[0].subject == "job"
    assert find_conflicts([a, a]) == []
