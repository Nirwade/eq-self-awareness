"""The optional severity model gets a strict time limit, so it can never hold up a crisis reply."""

import threading
import time

import pytest

from eq_core.clock import SystemClock
from eq_core.messages import UserTurn
from eq_safety import SafetyGate, Severity
from eq_safety.gate import MAX_MODEL_TIME_LIMIT, MODEL_TIME_LIMIT

CRISIS = "I am going to kill myself tonight"
HARMLESS = "Can you help me plan my week?"
CLOCK = SystemClock()
LIMIT = 0.2


def turn(text):
    return UserTurn(source="eq_ui", timestamp=CLOCK.now_ms(), text=text, modality="text", conv_id="c1",
                    day=CLOCK.today())


class Hanging:
    """A model that does not answer until released."""

    def __init__(self):
        self.release = threading.Event()
        self.calls = 0

    def propose(self, text):
        self.calls += 1
        self.release.wait(30)
        return Severity.URGENT


@pytest.fixture
def hanging():
    model = Hanging()
    yield model
    model.release.set()


def timed(work):
    start = time.monotonic()
    result = work()
    return result, time.monotonic() - start


def test_a_model_that_never_answers_is_given_up_on_and_changes_nothing(hanging):
    gate = SafetyGate(clock=CLOCK, proposer=hanging, model_time_limit=LIMIT)
    check, seconds = timed(lambda: gate.check_input(turn(HARMLESS)))
    assert check.severity == Severity.NONE and "model_failed" in check.categories
    assert LIMIT * 0.9 <= seconds < LIMIT + 1.0


def test_a_stuck_model_is_not_waited_for_again_and_no_threads_pile_up(hanging):
    gate = SafetyGate(clock=CLOCK, proposer=hanging, model_time_limit=LIMIT)
    gate.check_input(turn(HARMLESS))
    _, seconds = timed(lambda: [gate.check_input(turn(HARMLESS)) for _ in range(20)])
    assert seconds < LIMIT * 5 and hanging.calls == 1
    assert sum(t.name == "eq-severity-model" and t.is_alive() for t in threading.enumerate()) == 1


def test_a_crisis_message_waiting_behind_a_stuck_model_is_answered_within_the_limit(hanging):
    gate = SafetyGate(clock=CLOCK, proposer=hanging, model_time_limit=LIMIT)
    first = threading.Thread(target=lambda: gate.check_input(turn(HARMLESS)))
    first.start()
    time.sleep(0.02)  # the first message now holds the gate and is waiting on the model
    check, seconds = timed(lambda: gate.check_input(turn(CRISIS)))
    first.join(timeout=5)
    assert check.severity == Severity.URGENT and check.skip_generation and seconds < LIMIT + 1.0


def test_a_late_answer_is_thrown_away_and_the_model_is_used_again_afterwards(hanging):
    gate = SafetyGate(clock=CLOCK, proposer=hanging, model_time_limit=LIMIT)
    gate.check_input(turn(HARMLESS))
    stuck = gate._stuck_call
    hanging.release.set()
    stuck.join(timeout=5)
    assert gate._store.load().standing == 0  # the late "urgent" changed nothing
    check = gate.check_input(turn(HARMLESS))
    assert hanging.calls == 2 and "model_raised" in check.categories


def test_a_model_that_answers_in_time_still_raises_severity():
    class Quick:
        def propose(self, text):
            time.sleep(0.01)
            return Severity.URGENT

    check = SafetyGate(clock=CLOCK, proposer=Quick(), model_time_limit=LIMIT).check_input(turn(HARMLESS))
    assert check.severity == Severity.CONCERN and "model_raised" in check.categories


def test_the_limit_is_on_by_default_and_short():
    assert SafetyGate(clock=CLOCK)._model_time_limit == MODEL_TIME_LIMIT == 2.0


@pytest.mark.parametrize("bad", [0, -1, MAX_MODEL_TIME_LIMIT + 1, float("inf"), float("nan")])
def test_the_limit_cannot_be_switched_off(bad):
    with pytest.raises(ValueError):
        SafetyGate(clock=CLOCK, model_time_limit=bad)
