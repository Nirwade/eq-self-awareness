"""Lifecycle rules that need no database."""

import pytest

from eq_memory.lifecycle import check_window, content_key, normalise_text, time_state
from eq_memory.model import RuleViolation, TimeState

DAY = 86_400_000


def test_time_state_boundaries():
    assert time_state(None, None, 5 * DAY) is TimeState.PRESENT
    assert time_state(10 * DAY, None, 9 * DAY) is TimeState.FUTURE
    assert time_state(10 * DAY, None, 10 * DAY) is TimeState.PRESENT  # starts at the start moment
    assert time_state(None, 10 * DAY, 10 * DAY - 1) is TimeState.PRESENT
    assert time_state(None, 10 * DAY, 10 * DAY) is TimeState.PAST  # expired from the expiry moment
    assert time_state(2 * DAY, 4 * DAY, 3 * DAY) is TimeState.PRESENT
    assert time_state(2 * DAY, 4 * DAY, 5 * DAY) is TimeState.PAST


def test_window_must_end_after_it_starts():
    check_window(1, 2)
    check_window(None, 2)
    with pytest.raises(RuleViolation):
        check_window(2, 2)


def test_identical_means_same_normalised_text_kind_and_window():
    k = "semantic"
    assert content_key("My dog is Luna.", k, None, None) == content_key("  my DOG is   luna ", k, None, None)
    assert content_key("My dog is Luna", k, None, None) != content_key("My dog's name is Luna", k, None, None)
    assert content_key("Meeting on Friday", k, 1, 2) != content_key("Meeting on Friday", k, 3, 4)
    assert content_key("x", "semantic", None, None) != content_key("x", "goal", None, None)


def test_similar_wording_with_a_different_value_is_not_identical():
    assert normalise_text("I drive a red car.") != normalise_text("I drive a green car.")
