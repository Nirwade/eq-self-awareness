import pytest

from eq_self import (
    SelfAwarenessPipeline,
    SelfRecord,
    adjust,
    analyze,
    evaluate,
    observe,
    recognize,
)
from eq_self.record import PastEstimate


# ---- Observe
def test_observe_finds_cues_and_marks_self_reports():
    obs = observe.observe("I feel very stressed about the deadline")
    states = {c.state for c in obs.cues}
    assert "stress" in states
    assert any(c.source == "user_reported" for c in obs.cues)


def test_observe_ignores_negated_emotions_and_rejects_empty_input():
    assert observe.observe("I am not stressed at all").cues == ()
    with pytest.raises(ValueError):
        observe.observe("   ")


def test_observe_keeps_context_and_memory():
    obs = observe.observe("hello", {"place": "home"}, ["likes tea"], now=5)
    assert obs.context == {"place": "home"} and obs.memories == ("likes tea",) and obs.timestamp == 5


# ---- Recognize
def test_recognize_unknown_when_no_evidence():
    state = recognize.recognize(observe.observe("what is the weather like"))
    assert state.label == "unknown" and state.band == "unknown" and state.source == "none"


def test_recognize_leading_state_has_evidence_and_probabilities_sum_to_one():
    state = recognize.recognize(observe.observe("I feel anxious and really worried"))
    assert state.label == "anxiety" and state.evidence
    assert sum(state.probs.values()) == pytest.approx(1.0)
    assert state.source == "user_reported"


def test_recognize_infers_without_self_report_and_is_less_sure():
    inferred = recognize.recognize(observe.observe("the deadline is tomorrow"))
    stated = recognize.recognize(observe.observe("I feel stressed about the deadline"))
    assert inferred.source == "ai_inferred"
    assert stated.probs["stress"] >= inferred.probs["stress"]


# ---- Analyze
def test_analyze_gives_hypotheses_with_evidence_never_for_unknown_state():
    obs = observe.observe("I feel stressed, my boss moved the deadline", memories=["slept badly this week, tired"])
    state = recognize.recognize(obs)
    causes = analyze.analyze(obs, state)
    names = {c.cause for c in causes}
    assert {"work", "sleep"} <= names
    assert all(c.evidence for c in causes)
    unknown = recognize.recognize(observe.observe("hello there"))
    assert analyze.analyze(observe.observe("hello there"), unknown) == ()


def test_analyze_single_hit_is_only_low_confidence():
    obs = observe.observe("I feel sad, rent is due")
    causes = analyze.analyze(obs, recognize.recognize(obs))
    assert causes[0].cause == "money" and causes[0].confidence == "low"


# ---- Evaluate
def _state(text):
    return recognize.recognize(observe.observe(text))


def test_evaluate_one_bad_day_is_not_a_pattern():
    impact = evaluate.evaluate(_state("I feel very stressed and overwhelmed"), (), today=10)
    assert not impact.is_pattern and impact.reasoning_risks


def test_evaluate_pattern_needs_separate_days_not_repeats_on_one_day():
    state = _state("I feel very stressed and overwhelmed")
    same_day = tuple(PastEstimate("stress", 10) for _ in range(5))
    assert not evaluate.evaluate(state, same_day, today=10).is_pattern
    three_days = (PastEstimate("stress", 8), PastEstimate("stress", 9))
    assert evaluate.evaluate(state, three_days, today=10).is_pattern


def test_evaluate_other_states_do_not_count_towards_a_pattern():
    state = _state("I feel very stressed and overwhelmed")
    history = (PastEstimate("joy", 1), PastEstimate("joy", 2), PastEstimate("joy", 3))
    assert not evaluate.evaluate(state, history, today=10).is_pattern


def test_evaluate_weak_evidence_says_so():
    impact = evaluate.evaluate(_state("what time is it"), ())
    assert impact.reasoning_risks == () and "Not enough" in impact.note
    assert not impact.is_pattern


# ---- Adjust
def test_adjust_always_forbids_diagnosis_and_unknown_gets_neutral_plan():
    state = _state("hello")
    plan = adjust.adjust(state, evaluate.evaluate(state, ()))
    assert plan.tone == "neutral" and "Never diagnose." in plan.rules and not plan.check_in_first


def test_adjust_heavy_high_state_is_short_and_checks_in():
    state = _state("I feel extremely stressed and totally overwhelmed, so much pressure")
    plan = adjust.adjust(state, evaluate.evaluate(state, ()))
    assert plan.max_words == 50 and plan.check_in_first and "Never diagnose." in plan.rules


def test_adjust_asks_to_confirm_a_guess_but_not_a_stated_feeling():
    guess = _state("the deadline and the pressure are heavy")
    stated = _state("I feel really stressed and overwhelmed")
    assert adjust.adjust(guess, evaluate.evaluate(guess, ())).ask_to_confirm
    assert not adjust.adjust(stated, evaluate.evaluate(stated, ())).ask_to_confirm


def test_stages_refuse_to_run_out_of_order():
    with pytest.raises(ValueError):
        recognize.run(SelfRecord())
    with pytest.raises(ValueError):
        analyze.run(SelfRecord())
    with pytest.raises(ValueError):
        evaluate.run(SelfRecord())
    with pytest.raises(ValueError):
        adjust.run(SelfRecord())


# ---- Pipeline
def test_pipeline_runs_all_five_stages_in_order():
    p = SelfAwarenessPipeline()
    rec = p.run("I feel very stressed, my boss moved the deadline", memories=["tired lately"], today=10)
    assert rec.observation and rec.state and rec.causes is not None and rec.impact and rec.plan
    assert [m for m, _ in p.bus.history][1:] == ["observe", "recognize", "analyze", "evaluate", "adjust"]


def test_pipeline_gives_same_answer_as_calling_the_modules_by_hand():
    text, mem = "I feel anxious about the doctor", ["pain last week"]
    piped = SelfAwarenessPipeline().run(text, memories=mem, today=3)
    r = SelfRecord()
    r = observe.run(r, text, None, mem, 0)
    r = recognize.run(r)
    r = analyze.run(r)
    r = evaluate.run(r, 3)
    r = adjust.run(r)
    assert piped == r


def test_pipeline_pattern_uses_history_and_unknown_input_is_safe():
    p = SelfAwarenessPipeline()
    hist = [PastEstimate("stress", 1), PastEstimate("stress", 5)]
    rec = p.run("I feel very stressed and overwhelmed", history=hist, today=9)
    assert rec.impact.is_pattern
    quiet = p.run("what time is it")
    assert quiet.state.label == "unknown" and quiet.plan.tone == "neutral"
    with pytest.raises(ValueError):
        p.run("")
