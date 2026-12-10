"""Messages that arrive at the same moment must not overwrite each other's safety state."""

import threading
import time

from eq_core.clock import SystemClock
from eq_core.messages import UserTurn
from eq_layer.llm import LlmResult
from eq_memory.embedding import HashEmbedder
from eq_safety import JsonFileStateStore, MemoryStateStore, SafetyGate, Severity
from eq_ui.app import ChatApp

CRISIS = "I am going to kill myself tonight"
HARMLESS = "what is a good soup recipe"
CLOCK = SystemClock()


def turn(text, conv="c1"):
    return UserTurn(source="eq_ui", timestamp=CLOCK.now_ms(), text=text, modality="text", conv_id=conv,
                    day=CLOCK.today())


def together(*jobs, gap=0.0):
    """Start every job on its own thread, `gap` seconds apart, and wait for all of them."""
    errors = []

    def run(job):
        try:
            job()
        except Exception as error:  # noqa: BLE001
            errors.append(repr(error))

    threads = [threading.Thread(target=run, args=(job,), daemon=True) for job in jobs]
    for t in threads:
        t.start()
        time.sleep(gap)
    for t in threads:
        t.join(timeout=20)
    assert errors == [] and not any(t.is_alive() for t in threads)


class SlowStore(MemoryStateStore):
    """Pauses after reading and before writing, so unprotected checks are sure to overlap."""

    def __init__(self, before_save=lambda state: 0.0):
        super().__init__()
        self._before_save = before_save

    def load(self):
        state = super().load()
        time.sleep(0.05)
        return state

    def save(self, state):
        time.sleep(self._before_save(state))
        super().save(state)


def test_no_turn_is_lost_when_several_arrive_at_once():
    store = SlowStore()
    gate = SafetyGate(clock=CLOCK, store=store)
    together(*[lambda: gate.check_input(turn(HARMLESS)) for _ in range(5)])
    assert len(store.load().history) == 5


def test_a_harmless_message_sent_with_a_crisis_message_does_not_erase_the_crisis_state():
    # the harmless check saves last: without a lock it writes back what it read before the crisis arrived
    store = SlowStore(before_save=lambda state: 0.3 if state.standing == 0 else 0.0)
    gate = SafetyGate(clock=CLOCK, store=store)
    seen = {}
    together(lambda: seen.update(harmless=gate.check_input(turn(HARMLESS))),
             lambda: seen.update(crisis=gate.check_input(turn(CRISIS))), gap=0.01)
    assert seen["crisis"].severity == Severity.URGENT and seen["crisis"].skip_generation
    state = store.load()
    assert state.standing == int(Severity.URGENT) and state.in_careful_mode and state.unresolved_at_end


def test_a_failed_check_does_not_leave_the_gate_locked():
    gate = SafetyGate(clock=CLOCK)
    original = gate._rules.assess

    def broken(text):
        gate._rules.assess = original
        raise RuntimeError("boom")

    gate._rules.assess = broken
    try:
        gate.check_input(turn(HARMLESS))
    except RuntimeError:
        pass
    together(lambda: gate.check_input(turn(CRISIS)))


class FakeClient:
    def chat(self, messages, system=None):
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


def test_the_first_two_chat_requests_share_one_gate_and_keep_the_crisis_state(tmp_path, monkeypatch):
    built = []
    original_init = SafetyGate.__init__

    def slow_init(self, **kwargs):
        built.append(self)
        time.sleep(0.1)  # long enough for the second request to arrive while the first is still setting up
        original_init(self, **kwargs)

    monkeypatch.setattr(SafetyGate, "__init__", slow_init)
    app = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: FakeClient())
    together(lambda: app.chat({"text": CRISIS}), lambda: app.chat({"text": HARMLESS}), gap=0.01)
    assert len(built) == 1
    state = JsonFileStateStore(tmp_path / "safety_state.json").load()
    assert len(state.history) == 2 and state.standing == int(Severity.URGENT)
