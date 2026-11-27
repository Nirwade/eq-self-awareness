"""Known defects of the eq_core / eq_self prototype (docs/design/12_PROTOTYPE_AUDIT.md), kept as expected-failure
tests so they stay visible. `strict=True`: when a fix lands the test XPASSes, the suite fails, and the marker
must be removed so the test becomes an ordinary passing test."""

import math

import pytest

from eq_core import Bus, Distribution, Signal
from eq_self import SelfAwarenessPipeline, evaluate
from eq_self.record import PastEstimate


def run(text):
    return SelfAwarenessPipeline().run(text).state


@pytest.mark.xfail(strict=True, reason="D1: another person's feeling is counted as the user's (spec 09 section 2.2, T-S3-02)")
def test_third_person_feelings_are_not_the_users():
    assert run("my colleague is very stressed about the deadline").label == "unknown"


@pytest.mark.xfail(strict=True, reason="D2: negation scope crosses 'but' and drops the anger (spec 09 section 2.4, T-S3-02)")
def test_negation_ends_at_the_clause_boundary():
    assert run("I am not sad but angry").label == "anger"


@pytest.mark.xfail(strict=True, reason="D3: 'down' without a licensing word reads as sadness (spec 09 section 2.3, T-S3-02)")
def test_ambiguous_words_need_a_licence():
    assert run("please write it down for me").label == "unknown"


@pytest.mark.xfail(strict=True, reason="D4: quoted speech is treated as the user's own report (spec 09 section 2.1, T-S3-02)")
def test_quoted_speech_is_not_a_self_report():
    assert run('he said "I\'m so anxious"').label == "unknown"


@pytest.mark.xfail(strict=True, reason="D5: 'deadline' is a cause, not an emotion cue (spec 09 section 2.3, T-S3-02)")
def test_a_cause_word_alone_is_not_an_emotion():
    assert run("the deadline is tomorrow").label == "unknown"


@pytest.mark.xfail(strict=True, reason="D6: 'fine' hides distress and reads as calm (spec 09 section 2.3, T-S3-02)")
def test_masking_words_do_not_make_a_confident_calm():
    s = run("I feel fine, just tired")
    assert s.label == "unknown" or s.band == "low"


@pytest.mark.xfail(strict=True, reason="D8: Distribution accepts NaN and crashes on empty input with zero unknown mass (spec 09 section 1, T-S1-01)")
def test_distribution_rejects_invalid_input_with_a_clear_error():
    with pytest.raises(ValueError):
        Distribution.from_scores({"a": math.nan})
    with pytest.raises(ValueError):
        Distribution.from_scores({}, unknown_mass=0.0)


@pytest.mark.xfail(strict=True, reason="D9: signals have no id, so links cannot refer to them (T-S1-01)")
def test_signals_have_ids():
    assert hasattr(Signal("x"), "id")


@pytest.mark.xfail(strict=True, reason="D10: bus history grows without bound (T-S1-03)")
def test_bus_history_is_bounded():
    p = SelfAwarenessPipeline()
    for _ in range(40):
        p.run("I feel stressed")
    assert len(p.bus.history) <= 100
    assert isinstance(p.bus, Bus)


@pytest.mark.xfail(strict=True, reason="D14: AI-inferred history counts as evidence of a pattern (spec 09 section 9, T-S3-05)")
def test_ai_inferred_history_alone_does_not_make_a_pattern():
    history = (PastEstimate("stress", 1, "ai_inferred"), PastEstimate("stress", 2, "ai_inferred"))
    assert evaluate.is_pattern("stress", history, today=3) is False


@pytest.mark.xfail(strict=True, reason="D15: repeating a word inflates its score (spec 09 section 2.5, T-S3-03)")
def test_repeating_one_word_does_not_inflate_certainty():
    once = run("stressed").probs["stress"]
    thrice = run("stressed stressed stressed").probs["stress"]
    assert thrice <= once * 1.2
