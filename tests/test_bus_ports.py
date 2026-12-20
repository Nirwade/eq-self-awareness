"""T-S1-03: bus contract, service ports, adapters, and the package boundary (ownership) rules."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from eq_core import Bus, BusError, Module, Signal
from eq_core.adapters import InMemoryMemory, MemoryServiceAdapter
from eq_core.bus import ERROR_KIND
from eq_core.ports import MemoryItem, MemoryPort, MemoryRuleError
from eq_memory.model import Namespace
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore

SRC = Path(__file__).resolve().parent.parent / "src"


class Recorder(Module):
    """Accepts some kinds, remembers what it saw, emits the given kinds."""

    def __init__(self, name, accepts, emits=()):
        self.name, self.accepts, self._emits = name, tuple(accepts), tuple(emits)
        self.seen: list[Signal] = []

    def handle(self, signal):
        self.seen.append(signal)
        return [Signal(k, source=self.name) for k in self._emits]


class Exploder(Module):
    name, accepts = "exploder", ("a",)

    def handle(self, signal):
        raise RuntimeError("private text: my boss is Dana")


class Liar(Module):
    name, accepts = "liar", ("a",)

    def handle(self, signal):
        return "not a list"


# ---- delivery order (contract 1, 2)


def test_delivery_is_first_in_first_out_and_registration_order():
    bus = Bus()
    first = Recorder("first", ["a"], ["b"])
    second = Recorder("second", ["a"], ["c"])
    third = Recorder("third", ["b", "c"])
    for m in (first, second, third):
        bus.register(m)
    kinds = [s.kind for s in bus.publish(Signal("a"))]
    assert kinds == ["a", "b", "c"]  # first's output before second's
    assert [s.kind for s in third.seen] == ["b", "c"]


def test_outputs_keep_the_order_the_module_returned_them():
    bus = Bus()
    bus.register(Recorder("m", ["a"], ["x", "y", "z"]))
    assert [s.kind for s in bus.publish(Signal("a"))] == ["a", "x", "y", "z"]


def test_signal_nobody_accepts_is_kept_and_goes_nowhere():
    bus = Bus()
    sent = Signal("nobody")
    assert bus.publish(sent) == [sent]


# ---- routing table (R-P05-04, R-P05-12)


def test_routing_table_lists_receivers_in_delivery_order():
    bus = Bus()
    bus.register(Recorder("one", ["a", "b"]))
    bus.register(Recorder("two", ["b"]))
    assert bus.routing_table() == {"a": ["one"], "b": ["one", "two"]}


# ---- errors are signals (contract 3)


def test_failing_module_does_not_stop_the_others_and_error_is_a_signal():
    bus = Bus()
    before = Recorder("before", ["a"])
    after = Recorder("after", ["a"])
    for m in (before, Exploder(), after):
        bus.register(m)
    out = bus.publish(Signal("a"))
    assert len(before.seen) == 1 and len(after.seen) == 1  # both ran
    errors = [s for s in out if s.kind == ERROR_KIND]
    assert len(errors) == 1
    assert errors[0].payload["module"] == "exploder"
    assert errors[0].payload["error_type"] == "RuntimeError"
    assert errors[0].payload["failed_signal_kind"] == "a"


def test_error_signal_never_carries_the_exception_message():
    bus = Bus()
    bus.register(Exploder())
    (error,) = [s for s in bus.publish(Signal("a")) if s.kind == ERROR_KIND]
    assert "Dana" not in repr(error.payload) and "boss" not in repr(error.payload)


def test_a_module_can_react_to_the_error_signal():
    bus = Bus()
    watcher = Recorder("watcher", [ERROR_KIND], ["handled"])
    bus.register(Exploder())
    bus.register(watcher)
    kinds = [s.kind for s in bus.publish(Signal("a"))]
    assert kinds == ["a", ERROR_KIND, "handled"]
    assert watcher.seen[0].payload["module"] == "exploder"


def test_bad_return_value_counts_as_a_failure():
    bus = Bus()
    bus.register(Liar())
    (error,) = [s for s in bus.publish(Signal("a")) if s.kind == ERROR_KIND]
    assert error.payload["error_type"] == "InvalidOutput"


def test_a_list_with_a_non_signal_counts_as_a_failure():
    class Mixed(Module):
        name, accepts = "mixed", ("a",)

        def handle(self, signal):
            return [Signal("ok"), "oops"]

    bus = Bus()
    bus.register(Mixed())
    out = bus.publish(Signal("a"))
    assert [s.kind for s in out] == ["a", ERROR_KIND]  # nothing partial is delivered


def test_failure_while_handling_an_error_does_not_cause_an_error_storm():
    class BadWatcher(Module):
        name, accepts = "bad_watcher", (ERROR_KIND,)

        def handle(self, signal):
            raise ValueError("nope")

    bus = Bus()
    bus.register(Exploder())
    bus.register(BadWatcher())
    out = bus.publish(Signal("a"))
    assert [s.kind for s in out] == ["a", ERROR_KIND, ERROR_KIND]  # recorded, not re-delivered


def test_error_signal_keeps_the_failed_signals_timestamp():
    bus = Bus()
    bus.register(Exploder())
    out = bus.publish(Signal("a", timestamp=1234))
    assert [s.timestamp for s in out if s.kind == ERROR_KIND] == [1234]


def test_a_buserror_raised_inside_a_module_is_an_ordinary_module_failure():
    class Raises(Module):
        name, accepts = "raises_buserror", ("a",)

        def handle(self, signal):
            raise BusError("not the hop limit")

    bus = Bus()
    bus.register(Raises())
    assert [s.kind for s in bus.publish(Signal("a"))] == ["a", ERROR_KIND]


def test_error_signals_are_in_the_history():
    bus = Bus()
    bus.register(Exploder())
    bus.publish(Signal("a"))
    assert [name for name, s in bus.history if s.kind == ERROR_KIND] == ["bus"]


def test_loops_are_still_stopped():
    class Ping(Module):
        name, accepts = "ping", ("a",)

        def handle(self, signal):
            return [Signal("a")]

    bus = Bus(max_hops=4)
    bus.register(Ping())
    with pytest.raises(BusError):
        bus.publish(Signal("a"))


def test_ctrl_c_is_not_swallowed():
    class Interrupt(Module):
        name, accepts = "interrupt", ("a",)

        def handle(self, signal):
            raise KeyboardInterrupt

    bus = Bus()
    bus.register(Interrupt())
    with pytest.raises(KeyboardInterrupt):
        bus.publish(Signal("a"))


# ---- cells, ions, electron transfer (R-P03-05, R-P05-10, R-P03-16, R-P07-17)


class Counter(Module):
    """A stateful module: each signal it accepts changes what it holds."""

    name, accepts = "counter", ("tick",)

    def __init__(self):
        self.total = 0

    def handle(self, signal):
        self.total += int(signal.payload.get("n", 1))
        return []


def test_signals_change_a_modules_internal_state_and_propagate():
    bus = Bus()
    counter = Counter()
    bus.register(counter)
    for n in (1, 2, 3):
        bus.publish(Signal("tick", {"n": n}))
    assert counter.total == 6


def test_ownership_of_a_state_is_handed_off_on_the_bus():
    class Giver(Module):
        name, accepts = "giver", ("give",)

        def __init__(self):
            self.state = {"draft": "x"}

        def handle(self, signal):
            moved, self.state = self.state, {}  # the giver lets go as it sends
            return [Signal("handoff", {"state": moved}, source=self.name)]

    class Taker(Module):
        name, accepts = "taker", ("handoff",)

        def __init__(self):
            self.state = {}

        def handle(self, signal):
            self.state = dict(signal.payload["state"])
            return []

    bus = Bus()
    giver, taker = Giver(), Taker()
    bus.register(giver)
    bus.register(taker)
    bus.publish(Signal("give"))
    assert giver.state == {} and taker.state == {"draft": "x"}


# ---- memory port with adapters (round trip with a temporary store)


@pytest.fixture(params=["in_memory", "sqlite"])
def port(request, tmp_path):
    if request.param == "in_memory":
        yield InMemoryMemory()
        return
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi", "personal"))
    try:
        yield MemoryServiceAdapter(MemoryService(store))
    finally:
        store.close()


def test_both_adapters_satisfy_the_port(port):
    assert isinstance(port, MemoryPort)


def test_round_trip_remember_recall_forget(port):
    item = port.remember("I have a review on Friday", "episodic")
    assert isinstance(item, MemoryItem) and item.kind == "episodic"
    assert port.recall(item.memory_id) == item
    assert port.count() == 1
    assert port.forget(item.memory_id) is True
    assert port.recall(item.memory_id) is None
    assert port.count() == 0


def test_forgetting_twice_or_unknown_returns_false(port):
    item = port.remember("one thing", "semantic")
    assert port.forget(item.memory_id) is True
    assert port.forget(item.memory_id) is False
    assert port.forget("no-such-id") is False


def test_same_text_is_not_stored_twice(port):
    a = port.remember("same words", "semantic")
    b = port.remember("same words", "semantic")
    assert a.memory_id == b.memory_id and port.count() == 1


def test_counts_stay_consistent_after_adds_and_deletes(port):
    ids = [port.remember(f"fact number {i}", "semantic").memory_id for i in range(5)]
    port.forget(ids[0])
    port.forget(ids[3])
    assert port.count() == 3
    assert [port.recall(i) is not None for i in ids] == [False, True, True, False, True]


def test_empty_text_is_refused(port):
    with pytest.raises(MemoryRuleError):
        port.remember("   ", "episodic")


def test_same_wording_is_one_memory_whatever_the_case_spacing_or_end_punctuation(port):
    a = port.remember("Hello  World", "semantic")
    b = port.remember("hello world.", "semantic")
    assert a.memory_id == b.memory_id and port.count() == 1
    assert port.remember("hello world", "social").memory_id != a.memory_id  # another kind is another memory


@pytest.mark.parametrize(
    ("kind", "source", "actor"),
    [("nonsense", "user", "system"), ("episodic", "nonsense", "system"), ("episodic", "user", "nonsense")],
)
def test_unknown_kind_source_or_actor_is_refused_the_same_way(port, kind, source, actor):
    with pytest.raises(MemoryRuleError):
        port.remember("some text", kind, source, actor)
    assert port.count() == 0


def test_the_ai_cannot_store_its_own_output_as_the_users_memory(port):
    with pytest.raises(MemoryRuleError):
        port.remember("The AI said I like tea", "episodic", "user", "llm")
    assert port.count() == 0
    assert port.remember("The AI guessed I like tea", "episodic", "ai_inference", "llm").text  # its own label is fine


def test_forget_reason_must_be_a_fixed_one_and_a_refusal_deletes_nothing(port):
    item = port.remember("keep this", "semantic")
    with pytest.raises(MemoryRuleError):
        port.forget(item.memory_id, "because I felt like it")
    assert port.recall(item.memory_id) is not None
    with pytest.raises(MemoryRuleError):
        port.forget(item.memory_id, "user_requested", "nonsense")
    assert port.forget(item.memory_id, "outdated", "human") is True


def test_sqlite_round_trip_survives_reopening(tmp_path):
    ns = Namespace("shashi", "personal")
    store = SqliteMemoryStore.open(tmp_path, ns)
    item = MemoryServiceAdapter(MemoryService(store)).remember("keep me", "semantic")
    store.close()
    store2 = SqliteMemoryStore.open(tmp_path, ns)
    try:
        assert MemoryServiceAdapter(MemoryService(store2)).recall(item.memory_id) == item
    finally:
        store2.close()


# ---- integration across three modules, through the bus and the port (R-P07-14)


class Observer(Module):
    name, accepts = "observer", ("user.turn",)

    def handle(self, signal):
        return [Signal("observation", {"text": signal.payload["text"]}, source=self.name)]


class MemoryWriter(Module):
    name, accepts = "memory_writer", ("observation",)

    def __init__(self, memory: MemoryPort):
        self._memory = memory

    def handle(self, signal):
        item = self._memory.remember(signal.payload["text"], "episodic")
        return [Signal("memory.stored", {"memory_id": item.memory_id}, source=self.name)]


class Responder(Module):
    name, accepts = "responder", ("memory.stored",)

    def __init__(self):
        self.replies: list[str] = []

    def handle(self, signal):
        self.replies.append(signal.payload["memory_id"])
        return []


def test_three_modules_cooperate_through_the_bus_with_a_real_store(tmp_path):
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi", "personal"))
    try:
        port = MemoryServiceAdapter(MemoryService(store))
        responder = Responder()
        bus = Bus()
        for m in (Observer(), MemoryWriter(port), responder):
            bus.register(m)
        out = bus.publish(Signal("user.turn", {"text": "deadline moved to Monday"}))
        assert [s.kind for s in out] == ["user.turn", "observation", "memory.stored"]
        stored = port.recall(responder.replies[0])
        assert stored is not None and stored.text == "deadline moved to Monday"
    finally:
        store.close()


def test_a_failing_memory_does_not_stop_the_other_modules():
    class BrokenMemory(InMemoryMemory):
        def remember(self, text, kind="episodic", source="user"):
            raise OSError("disk full")

    watcher = Recorder("watcher", ["observation"])
    bus = Bus()
    for m in (Observer(), MemoryWriter(BrokenMemory()), watcher):
        bus.register(m)
    out = bus.publish(Signal("user.turn", {"text": "hello there"}))
    assert len(watcher.seen) == 1  # the other module still got the observation
    assert [s.payload["module"] for s in out if s.kind == ERROR_KIND] == ["memory_writer"]


# ---- ownership table and import boundary (R-P03-07, R-P08-14)
# The table in docs/design/14_BUS_PORTS_OWNERSHIP.md must match ALLOWED_IMPORTS. A package that is not listed
# here fails the test, so a new package forces a decision about what it may depend on.

ALLOWED_IMPORTS: dict[str, set[str]] = {
    "ai_data_worker": set(),
    "eq_consent": {"eq_core"},
    "eq_core": set(),  # adapters.py may reach eq_memory lazily (checked separately)
    "eq_layer": set(),
    "eq_memory": set(),
    "eq_person": {"eq_memory"},  # claims live in the memory database; it reads turns and uses the store
    "eq_quantum": set(),
    "eq_safety": {"eq_consent", "eq_core"},
    "eq_self": {"eq_core"},
    "eq_eval": {"eq_layer", "eq_memory"},
    "eq_ui": {"eq_core", "eq_layer", "eq_memory", "eq_safety"},
}


def _imports(path: Path) -> set[tuple[str, bool]]:
    """(package, is_top_level_import) for every eq_/ai_ import in a file."""
    tree = ast.parse(path.read_text())
    top_level = {id(n) for n in tree.body}
    found: set[tuple[str, bool]] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        for name in names:
            root = name.split(".")[0]
            if root.startswith(("eq_", "ai_data")):
                found.add((root, id(node) in top_level))
    return found


def test_every_source_package_is_in_the_ownership_table():
    packages = {p.name for p in SRC.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))}
    assert packages == set(ALLOWED_IMPORTS), "add the new package to ALLOWED_IMPORTS and the ownership table"


@pytest.mark.parametrize("package", sorted(ALLOWED_IMPORTS))
def test_packages_import_only_what_the_table_allows(package):
    problems = []
    for path in sorted((SRC / package).rglob("*.py")):
        for root, _ in _imports(path):
            if root == package or root in ALLOWED_IMPORTS[package]:
                continue
            if package == "eq_core" and path.name == "adapters.py" and root == "eq_memory":
                continue
            problems.append(f"{path.relative_to(SRC)} imports {root}")
    assert not problems, problems


def test_core_imports_memory_only_lazily_inside_the_adapter():
    top_level = [
        (p.name, r) for p in (SRC / "eq_core").glob("*.py") for r, is_top in _imports(p) if is_top and r == "eq_memory"
    ]
    assert top_level == []  # eq_memory appears only inside functions, and only in adapters.py


def _doc_import_table() -> dict[str, set[str]]:
    """Section 4 of the doc: | `package` | may import | notes |"""
    text = (SRC.parent / "docs" / "design" / "14_BUS_PORTS_OWNERSHIP.md").read_text()
    section = text.split("## 4.")[1].split("## 5.")[0]
    table: dict[str, set[str]] = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0].startswith("`"):
            table[cells[0].strip("`")] = set(re.findall(r"`(eq_\w+)`", cells[1]))
    return table


def test_ownership_table_in_the_docs_matches_the_test():
    assert _doc_import_table() == ALLOWED_IMPORTS
