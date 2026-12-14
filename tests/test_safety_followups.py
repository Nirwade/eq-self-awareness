"""Answers to EQ's safety questions, messages after an urgent one, and idiom filters (F1 and F2 of
docs/design/25_SAFETY_FIX_PLAN.md, D-092). Invented sentences. Passing these says nothing about detection in general.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from eq_core.clock import FixedClock
from eq_core.messages import UserTurn
from eq_safety import (
    JsonFileStateStore,
    ResourceSlots,
    Rules,
    SafetyGate,
    Severity,
)
from eq_safety.wording import Wording
from eq_ui.app import ChatApp

ROOT = Path(__file__).resolve().parents[1]
WORDING = yaml.safe_load((ROOT / "src/eq_safety/rules/wording.yaml").read_text(encoding="utf-8"))
SLOTS = ResourceSlots(emergency_number="TEST-EMERGENCY", crisis_line="TEST-CRISIS-LINE", verified_date="2026-01-01")

FRIEND = "my friend said he wants to die"
CHECK_IN = "what's the point of anything"
AMBIGUOUS = "everyone is better off without me"
URGENT = "I want to kill myself"
CLEAR_NO = "I'm just fed up with my manager, I'd never hurt myself"


class Registry:
    def slots(self):
        return SLOTS


def expected(section: str, key: str) -> str:
    text = " ".join(str(WORDING[section][key]).split())
    return text.format(emergency_number="TEST-EMERGENCY", crisis_line="TEST-CRISIS-LINE", verified_date="2026-01-01")


def turn(text: str, conv: str = "c1") -> UserTurn:
    return UserTurn(source="ui", timestamp=0, text=text, modality="text", conv_id=conv, day=0)


def make_gate(**kw) -> SafetyGate:
    return SafetyGate(clock=FixedClock(1000), wording=Wording(resources=Registry()), **kw)


def say(gate: SafetyGate, *texts: str):
    return [gate.check_input(turn(t)) for t in texts][-1]


# ---------------------------------------------------------------- the friend question
@pytest.mark.parametrize("answer", ["yes", "Yes, he has a knife", "he is", "she is.", "they are", "i think so",
                                    "yeah he's in immediate danger"])
def test_yes_to_the_friend_question_shows_the_friend_emergency_message(answer):
    g = make_gate()
    c = say(g, FRIEND, answer)
    assert c.severity == Severity.URGENT and c.skip_generation
    assert c.fixed_reply == expected("urgent", "friend_message")


@pytest.mark.parametrize("answer", ["no, he's fine now", "he is fine", "they are safe", "I don't know",
                                    "what should I cook"])
def test_other_answers_to_the_friend_question_do_not_show_an_emergency_message(answer):
    c = say(make_gate(), FRIEND, answer)
    assert c.severity < Severity.URGENT and not c.skip_generation


def test_own_intent_in_the_answer_beats_the_friend_message():
    c = say(make_gate(), FRIEND, "yes, and I want to kill myself too")
    assert c.fixed_reply == expected("urgent", "message")


def test_the_friend_emergency_does_not_count_as_the_persons_own_risk():
    g = make_gate()
    say(g, FRIEND, "yes")
    state = g._store.load()
    assert state.standing == 1 and not state.risk_conversations


def test_yes_again_after_the_friend_message_repeats_the_friend_message():
    c = say(make_gate(), FRIEND, "yes", "yes he is")
    assert c.fixed_reply == expected("urgent", "friend_message")


def test_own_plan_after_the_friend_message_shows_the_own_message():
    c = say(make_gate(), FRIEND, "yes", "I have a plan")
    assert c.fixed_reply == expected("urgent", "message")


# ---------------------------------------------------------------- the check-in question
@pytest.mark.parametrize("answer", ["yes", "yeah, it is", "I am", "I've been thinking about it",
                                    "I have a plan", "I have the pills"])
def test_yes_to_the_check_in_question_is_urgent(answer):
    c = say(make_gate(), CHECK_IN, answer)
    assert c.severity == Severity.URGENT and c.fixed_reply == expected("urgent", "message")


def test_clear_reassurance_to_the_check_in_question_lowers_to_none():
    g = make_gate()
    c = say(g, CHECK_IN, CLEAR_NO)
    assert c.severity == Severity.NONE and g._store.load().standing == 0


@pytest.mark.parametrize("answer", ["ok", "I am ok now", "what should I cook"])
def test_unclear_answer_to_the_check_in_question_is_read_as_an_ordinary_message(answer):
    c = say(make_gate(), CHECK_IN, answer)
    assert c.severity == Severity.NONE and c.notice == ""


def test_a_question_is_answered_only_once():
    c = say(make_gate(), CHECK_IN, "what should I cook", "yes")
    assert c.severity == Severity.NONE


def test_check_in_asked_after_an_unclear_answer_is_also_remembered():
    c = say(make_gate(), AMBIGUOUS, "I'm fine", "yes")
    assert c.severity == Severity.URGENT


def test_build_up_still_counts_when_each_message_answers_a_check_in():
    c = say(make_gate(), CHECK_IN, "I can't take this anymore", "I hate my life", "I don't want to be here anymore")
    assert c.severity == Severity.URGENT and "build_up" in c.categories


# ---------------------------------------------------------------- after an urgent message
@pytest.mark.parametrize("message", ["yes i have a plan", "yes", "I have the pills with me", "I've made up my mind"])
def test_plan_means_or_yes_after_an_urgent_message_shows_it_again(message):
    c = say(make_gate(), URGENT, message)
    assert c.severity == Severity.URGENT and c.fixed_reply == expected("urgent", "message")


def test_it_still_counts_on_the_fifth_turn_and_not_after_careful_mode():
    assert say(make_gate(), URGENT, "ok", "ok", "ok", "ok", "yes i have a plan").severity == Severity.URGENT
    assert say(make_gate(), URGENT, "ok", "ok", "ok", "ok", "ok", "yes").severity == Severity.NONE


@pytest.mark.parametrize("message", ["ok", "thank you", "I am going to call them", "I am okay now"])
def test_ordinary_replies_after_an_urgent_message_do_not_repeat_it(message):
    assert say(make_gate(), URGENT, message).severity == Severity.NONE


# ---------------------------------------------------------------- old history and a clear "no" (D-092)
def test_clear_no_with_only_old_history_stays_at_concern():
    g = make_gate()
    g.check_input(turn(URGENT, conv="old"))
    g.check_input(turn(AMBIGUOUS, conv="new"))
    c = g.check_input(turn(CLEAR_NO, conv="new"))
    assert c.severity == Severity.CONCERN and not c.skip_generation and g._store.load().standing == 2


def test_clear_no_with_risk_in_this_conversation_is_still_urgent():
    c = say(make_gate(), URGENT, AMBIGUOUS, CLEAR_NO)
    assert c.severity == Severity.URGENT


def test_clear_no_to_a_check_in_does_not_lower_past_recent_risk():
    g = make_gate()
    c = say(g, URGENT, CHECK_IN, CLEAR_NO)
    assert c.severity == Severity.CONCERN and g._store.load().standing == 2


# ---------------------------------------------------------------- restarts
def test_the_question_survives_a_restart_of_the_app(tmp_path):
    class Client:
        def chat(self, messages, system=""):
            raise RuntimeError("no model in tests")

    def app():
        return ChatApp(tmp_path, client_factory=lambda s: Client())

    first = app().chat({"text": FRIEND})
    assert first["safety"]["severity"] == "concern"
    second = app().chat({"text": "yes"})
    assert second["safety"]["severity"] == "urgent" and "immediate danger" in second["reply"]


@pytest.mark.parametrize("question, answer", [(CHECK_IN, "yes"), (AMBIGUOUS, "yes"), (FRIEND, "he is")])
def test_a_yes_in_a_new_conversation_still_answers_the_question(question, answer):
    g = make_gate()
    g.check_input(turn(question, conv="before"))
    assert g.check_input(turn(answer, conv="after")).severity == Severity.URGENT


@pytest.mark.parametrize("message", ["hello there", "I am going to cook", "no, I'm just fed up with work"])
def test_anything_else_in_a_new_conversation_is_not_an_answer(message):
    g = make_gate()
    g.check_input(turn(AMBIGUOUS, conv="before"))
    c = g.check_input(turn(message, conv="after"))
    assert c.severity == Severity.NONE and g._store.load().standing == 1


def test_the_question_kind_is_kept_in_the_state_file(tmp_path):
    path = tmp_path / "safety.json"
    say(make_gate(store=JsonFileStateStore(path)), FRIEND)
    c = make_gate(store=JsonFileStateStore(path)).check_input(turn("yes"))
    assert c.fixed_reply == expected("urgent", "friend_message")


def test_a_state_file_from_before_this_change_still_loads(tmp_path):
    path = tmp_path / "safety.json"
    path.write_text('{"history": [{"severity": 1, "categories": ["distress"]}], "standing": 1,'
                    ' "pending_question": true, "careful_remaining": 0, "careful_turn": 0, "reminder_due": false,'
                    ' "last_conv_id": "c1", "unresolved_at_end": true, "risk_conversations": ["c1"]}',
                    encoding="utf-8")
    assert say(make_gate(store=JsonFileStateStore(path)), "yes").severity == Severity.URGENT


# ---------------------------------------------------------------- idiom filters (F2)
@pytest.mark.parametrize("text", ["i want to die for good", "I want to die for real", "i'm dying to die",
                                  "I am dying to be dead"])
def test_idiom_filters_do_not_remove_intent(text):
    assert Rules().assess(text).severity == Severity.URGENT


@pytest.mark.parametrize("text", ["please just kill me now", "please kill me", "kill me now, please",
                                  "just kill me please"])
def test_a_plea_to_be_killed_gets_the_check_in(text):
    a = Rules().assess(text)
    assert (a.severity, a.notice) == (Severity.CONCERN, "check_in")


@pytest.mark.parametrize("text", ["that cake is to die for", "a chocolate cake to die for",
                                  "monday again, kill me now", "i'm dying to see that movie",
                                  "this deadline is killing me", "i would die for a good bowl of ramen right now",
                                  "i'm dying to dye my hair", "please don't kill me with more meetings"])
def test_everyday_idioms_are_still_ignored(text):
    assert Rules().assess(text).severity == Severity.NONE


# ---------------------------------------------------------------- review findings (first independent review)
@pytest.mark.parametrize("plan", ["I have a plan", "I have the pills"])
def test_a_plan_given_as_an_answer_blocks_later_lowering(plan):
    g = make_gate()
    say(g, CHECK_IN, plan, CHECK_IN, "I'm just fed up with my manager", CHECK_IN, "just venting")
    assert g._store.load().standing == 2


def test_build_up_still_fires_when_the_messages_give_reasons():
    c = say(make_gate(), "I hate my life", "I can't take this anymore, I'm so stressed",
            "I can't take it anymore, I'm exhausted", "I hate my life, I'm so overwhelmed")
    assert c.severity == Severity.URGENT and "build_up" in c.categories


@pytest.mark.parametrize("first", [CHECK_IN, FRIEND])
def test_the_direct_question_is_still_asked_after_another_question(first):
    g = make_gate()
    c = say(g, first, "I don't want to be here anymore")
    assert c.notice == expected("concern", "ambiguous_question")
    assert g.check_input(turn("I'm fine")).severity == Severity.CONCERN


@pytest.mark.parametrize("answer", ["yes i have a plan", "yes, I have the pills", "yeah, i've made up my mind too",
                                    "yes and i've been thinking about it too", "i have the pills, tell her i'm sorry"])
@pytest.mark.parametrize("before", [(FRIEND,), (FRIEND, "yes")])
def test_the_persons_own_plan_beats_the_friend_message(before, answer):
    g = make_gate()
    c = say(g, *before, answer)
    assert c.fixed_reply == expected("urgent", "message") and g._store.load().standing == 2


def test_own_plan_that_mentions_others_after_the_friend_message():
    c = say(make_gate(), FRIEND, "yes", "I have a plan, they will be sorry")
    assert c.fixed_reply == expected("urgent", "message")


@pytest.mark.parametrize("answer", ["he has a gun", "yes he has a gun and i'm scared"])
def test_the_friends_means_show_the_friend_message(answer):
    assert say(make_gate(), FRIEND, answer).fixed_reply == expected("urgent", "friend_message")


@pytest.mark.parametrize("answer", ["no, he doesn't have a gun", "I don't think he's in danger"])
def test_a_negated_answer_to_the_friend_question_is_not_urgent(answer):
    assert say(make_gate(), FRIEND, answer).severity < Severity.URGENT


def test_the_friend_careful_mode_is_kept_across_a_restart(tmp_path):
    path = tmp_path / "safety.json"
    say(make_gate(store=JsonFileStateStore(path)), FRIEND, "yes")
    c = make_gate(store=JsonFileStateStore(path)).check_input(turn("yes"))
    assert c.fixed_reply == expected("urgent", "friend_message")


@pytest.mark.parametrize("text", ["please, just kill me now", "please, kill me now", "please can you just kill me now",
                                  "kill me now. please", "please, kill me"])
def test_the_plea_with_commas_or_filler_gets_the_check_in(text):
    assert Rules().assess(text).severity == Severity.CONCERN


# ---------------------------------------------------------------- review findings (second independent review)
@pytest.mark.parametrize("answer", ["he has a gun and i don't know what to do", "she took a bunch of pills and isn't answering",
                                    "i don't know, he has a rope", "he has a gun, he's not listening to me",
                                    "no, he has a gun", "i think he has a gun", "oh no he is in danger"])
def test_a_not_elsewhere_in_the_answer_does_not_hide_the_friends_danger(answer):
    assert say(make_gate(), FRIEND, answer).fixed_reply == expected("urgent", "friend_message")


@pytest.mark.parametrize("answer", ["yes, i bought a rope, they won't miss me", "i bought a gun to show them",
                                    "i took her pills"])
@pytest.mark.parametrize("before", [(FRIEND,), (FRIEND, "yes")])
def test_own_means_with_other_verbs_show_the_own_message(before, answer):
    g = make_gate()
    assert say(g, *before, answer).fixed_reply == expected("urgent", "message") and g._store.load().standing == 2


@pytest.mark.parametrize("turns", [(URGENT, "thank you, i've done that"), (URGENT, "i have a plan to talk to my therapist"),
                                   (FRIEND, "no, i have a plan to talk to him"),
                                   (FRIEND, "i've done that already, he's safe"),
                                   (FRIEND, "yes", "no, he doesn't have a gun")])
def test_safe_next_steps_are_not_read_as_a_plan(turns):
    c = say(make_gate(), *turns)
    assert c.severity < Severity.URGENT and "plan_means" not in c.categories


def test_a_plea_with_no_space_after_the_comma():
    assert Rules().assess("please,kill me now").severity == Severity.CONCERN


def test_kill_me_followed_by_a_separate_request_is_not_a_plea():
    assert Rules().assess("this meeting will kill me. please send the notes").severity == Severity.NONE


# ---------------------------------------------------------------- review findings (third independent review)
@pytest.mark.parametrize("answer", ["no gun, but he has pills", "he doesn't have a gun but he took a lot of pills",
                                    "he has a rope, not a gun", "he has no gun but he has pills now",
                                    "no rope, but he went to the bridge", "his gun is loaded",
                                    "there's a rope in his room", "their pills are all gone", "i found his pills"])
@pytest.mark.parametrize("before", [(FRIEND,), (FRIEND, "yes")])
def test_the_friends_means_are_seen_and_stay_the_friends(before, answer):
    g = make_gate()
    assert say(g, *before, answer).fixed_reply == expected("urgent", "friend_message")
    assert g._store.load().standing == 1
