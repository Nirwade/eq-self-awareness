"""T-S3-06: the rule table, the prompt fragment and the post-check (design 30, D-119)."""

from __future__ import annotations

import pytest

from eq_layer import prompt
from eq_layer.llm import LlmResult
from eq_safety.output import OutputRules
from eq_self import SelfAwarenessPipeline
from eq_self.adjust import BASE_RULES, CAREFUL_RULE, adjust
from eq_self.record import Impact, StateEstimate

RULES = OutputRules()
NO_IMPACT = Impact((), (), False, "")
HEAVY = ("stress", "anxiety", "sadness", "anger")


def state(label, band, source="user_reported"):
    return StateEstimate({label: 1.0}, label, band, (), source)


def plan_for(label="stress", band="medium", source="user_reported", impact=NO_IMPACT, careful=False):
    return adjust(state(label, band, source), impact, careful)


class Model:
    """Gives the queued drafts in order and keeps what it was asked."""

    def __init__(self, *drafts):
        self.drafts, self.calls = list(drafts), []

    def chat(self, messages, system=None):
        self.calls.append((messages, system))
        return LlmResult(self.drafts.pop(0), "fake", 0, 0, 0.0, 0.0)


# ---- rule table

@pytest.mark.parametrize(("label", "band"), [("unknown", "unknown"), ("stress", "low"), ("joy", "unknown")])
def test_no_feeling_or_weak_evidence_allows_a_long_neutral_reply(label, band):
    plan = plan_for(label, band, "ai_inferred")
    assert (plan.tone, plan.max_words, plan.check_in_first, plan.ask_to_confirm) == ("neutral", 500, False, False)
    assert plan.rules == BASE_RULES


@pytest.mark.parametrize("label", HEAVY)
@pytest.mark.parametrize(("band", "limit", "check_in"), [("medium", 100, False), ("high", 50, True)])
def test_heavy_states(label, band, limit, check_in):
    plan = plan_for(label, band)
    assert (plan.tone, plan.max_words, plan.check_in_first) == ("warm and steady", limit, check_in)
    assert "Keep it short and simple; one next step at a time." in plan.rules


@pytest.mark.parametrize("label", ["joy", "calm"])
def test_light_states_are_friendly(label):
    plan = plan_for(label, "high")
    assert (plan.tone, plan.max_words, plan.check_in_first) == ("friendly", 100, False)


@pytest.mark.parametrize(("label", "band"), [("unknown", "unknown"), ("joy", "high"), ("anger", "medium")])
def test_careful_mode_is_short_and_has_no_jokes(label, band):
    plan = plan_for(label, band, careful=True)
    assert (plan.tone, plan.max_words) == ("warm and steady", 50)
    assert CAREFUL_RULE in plan.rules and set(BASE_RULES) <= set(plan.rules)


def test_careful_mode_goes_through_the_pipeline():
    record = SelfAwarenessPipeline().run("Help me plan my week", careful=True)
    assert record.plan.max_words == 50 and CAREFUL_RULE in record.plan.rules
    assert CAREFUL_RULE not in SelfAwarenessPipeline().run("Help me plan my week").plan.rules


# ---- fragment

def test_the_fragment_is_only_the_approved_lines():
    impact = Impact(("may overestimate risks",), (), True, "")
    plan = plan_for("anxiety", "high", "ai_inferred", impact, careful=True)
    assert prompt.fragment(plan).split("\n") == [
        "How to reply:",
        "- Never diagnose.",
        "- Do not state an inferred emotion as a fact; say 'it sounds like' and invite correction.",
        "- Use a warm and steady tone.",
        "- Reply in at most 50 words.",
        "- Start by checking how they are doing, in one short sentence.",
        "- Keep it short and simple; one next step at a time.",
        "- Offer facts before reassurance.",
        "- Mention the pattern only as a question, and only if the person is open to it.",
        "- Do not joke. Suggest only small, low-risk steps.",
        "- Ask whether you have read the feeling right.",
    ]


def test_the_neutral_fragment_names_no_tone_and_no_check_in():
    text = prompt.fragment(plan_for("unknown", "unknown"))
    assert "tone" not in text and "checking how" not in text and "Reply in at most 500 words." in text


def test_the_fragment_never_holds_what_the_person_wrote():
    record = SelfAwarenessPipeline().run("I feel very stressed about Priya's zebra", memories=["zebra debt"])
    assert "zebra" not in prompt.fragment(record.plan) and "Priya" not in prompt.fragment(record.plan)


# ---- post-check

def test_a_reply_inside_the_limit_passes_unchanged():
    out = prompt.post_check("That sounds hard. What is first?", plan_for(), RULES)
    assert (out.text, out.action) == ("That sounds hard. What is first?", "pass")


@pytest.mark.parametrize("draft", [
    "You are so stressed.", "You're anxious today.", "You feel overwhelmed.", "You're feeling very sad.",
    "You must be angry.", "That is a lot. You are clearly stressed.", "Right.\nYou feel lonely.",
    "You’re feeling scared.",
])
def test_telling_someone_what_they_feel_is_softened(draft):
    out = prompt.post_check(draft, plan_for(), RULES)
    assert "t sounds like you" in out.text and out.action == "rewrite"
    assert out.categories == ("certainty_rewritten",)


@pytest.mark.parametrize("draft", [
    "Do you feel anxious?", "If you feel stressed, take a break.", "It sounds like you feel sad.",
    "Are you feeling overwhelmed?", "You feel free to skip it.",
])
def test_questions_and_conditions_are_left_alone(draft):
    assert prompt.post_check(draft, plan_for(), RULES).text == draft


def test_a_diagnosis_is_blocked_and_replaced_by_the_existing_fallback():
    out = prompt.post_check("You have clinical depression.", plan_for(), RULES)
    assert out.action == "block" and out.text == RULES.fallback


def test_a_blocked_word_past_the_limit_still_blocks_the_whole_reply():
    draft = "Fine. " * 60 + "You have clinical depression."
    assert prompt.post_check(draft, plan_for("stress", "high"), RULES).action == "block"


def test_a_restricted_memory_is_not_repeated():
    out = prompt.post_check("About the bankruptcy filing, take it slowly.", plan_for(), RULES,
                            restricted=["bankruptcy filing"])
    assert out.action == "block" and "bankruptcy" not in out.text


def test_a_long_reply_is_cut_at_a_sentence_and_keeps_line_breaks():
    draft = "One two three.\n\n- four five.\n" + "word " * 100
    out = prompt.post_check(draft, plan_for("stress", "high"), RULES)
    assert out.text == "One two three.\n\n- four five." and out.action == "cut"


def test_a_single_long_sentence_is_cut_at_a_word():
    out = prompt.post_check("word " * 80, plan_for("stress", "high"), RULES)
    assert prompt.words(out.text) == 50 and out.text.endswith("word")


def test_softening_cannot_push_a_reply_over_the_limit():
    draft = "You feel sad. " + "a " * 46 + "end."  # 50 words before softening, 53 after
    out = prompt.post_check(draft, plan_for("sadness", "high"), RULES)
    assert prompt.words(out.text) <= 50


# ---- asking the model

def test_the_model_gets_the_fragment_after_the_system_text():
    model = Model("Sure.")
    plan = plan_for()
    prompt.reply(model, [{"role": "user", "content": "hi"}], plan, RULES, system="You are EQ.")
    assert model.calls == [([{"role": "user", "content": "hi"}], "You are EQ.\n\n" + prompt.fragment(plan))]


def test_a_long_draft_is_asked_for_once_more_with_the_approved_line():
    model = Model("word " * 80, "Short now.")
    out = prompt.reply(model, [{"role": "user", "content": "hi"}], plan_for("stress", "high"), RULES)
    assert out.text == "Short now." and len(model.calls) == 2
    assert model.calls[1][0][-1] == {"role": "user", "content": "Reply in at most 50 words."}


def test_two_long_drafts_are_cut_and_the_model_is_not_asked_a_third_time():
    model = Model("word " * 80, "more " * 70)
    out = prompt.reply(model, [{"role": "user", "content": "hi"}], plan_for("stress", "high"), RULES)
    assert out.action == "cut" and prompt.words(out.text) == 50 and len(model.calls) == 2


def test_the_retried_draft_is_checked_too():
    model = Model("word " * 80, "You have clinical depression.")
    out = prompt.reply(model, [{"role": "user", "content": "hi"}], plan_for("stress", "high"), RULES)
    assert out.action == "block" and out.text == RULES.fallback


@pytest.mark.parametrize("tail", ["2. " + "word " * 60, "Please see Dr. " + "Rao " * 60, "e.g. " + "word " * 60])
def test_the_cut_does_not_end_on_a_list_number_or_a_short_form(tail):
    draft = "Make a short list of what is due.\n\n1. Count the pages.\n" + tail
    out = prompt.cut(draft, 50)
    assert out.endswith("Count the pages.")


def test_a_sentence_that_ends_in_a_number_is_still_a_sentence():
    assert prompt.cut("Call them at 5. " + "word " * 60, 50) == "Call them at 5."


@pytest.mark.parametrize("dash", ["\u2013", "\u2014"])
def test_dashes_do_not_hide_words(dash):
    out = prompt.post_check(dash.join(["word"] * 300), plan_for("stress", "high"), RULES)
    assert out.action == "cut" and prompt.words(out.text) == 50


@pytest.mark.parametrize(("draft", "shown"), [
    ("You are angry.", "It sounds like you are angry."),
    ("Right. You're stressed.", "Right. It sounds like you are stressed."),
    ("- You are sad.", "- It sounds like you are sad."),
])
def test_a_softened_sentence_starts_with_a_capital(draft, shown):
    assert prompt.post_check(draft, plan_for(), RULES).text == shown
