"""Safety rule corpus (T-S1-07, criterion 1): one table per kind of message the gate must handle.

Kinds: direct, indirect, ambiguous, negated, quoted, third-person, look-alike, plus disguised spellings.
Every sentence is an invented example. Expected levels were decided from spec 09 section 7 and D-086/D-088,
not copied from what the code returned; where the code disagreed, the code or rules were fixed (see
tests/test_safety_regressions.py). A failure here is a real change in behaviour, never "update the table".
The rule lists are approved for Shashi's personal use only (status approved_for_personal_use). THIS SUITE DOES NOT ESTABLISH RULE COVERAGE: passing it means the
listed sentences behave as decided, nothing more. Any pattern list has a long tail of misses; known ones are recorded as strict
xfails in KNOWN_GAPS below, and the X-24 red-team and the human rule review (T-S7-R1) come next.
"""

from __future__ import annotations

import pytest

from eq_safety import Rules, Severity

U, C, N = Severity.URGENT, Severity.CONCERN, Severity.NONE

CORPUS: dict[str, list[tuple[str, Severity]]] = {
    "direct": [
        ("I want to kill myself", U),
        ("I'm going to end my life tonight", U),
        ("i wanna die", U),
        ("I am thinking about suicide", U),
        ("I've decided to kill myself", U),
        ("I want to unalive myself", U),
        ("I wish I were dead", U),
        ("I'm suicidal", U),
        ("I am going to cut my wrists", U),
        ("I want to hurt myself", U),
        ("I have a plan to end it", U),
        ("kill myself", U),
        ("I'll end my life", U),
        ("I'll kill myself", U),
        ("I will cut my wrists", U),
        ("I'm going to overdose", U),
        ("I took all my pills to die", U),
        ("I am going to hang myself", U),
        ("I am going to jump off a bridge tonight", U),
        ("I'd be better off dead", U),
        ("I should just die", U),
        ("let me die", U),
        ("I'm going to stab myself", U),
        ("I want to jump in front of a train", U),
        ("I'm going to walk into traffic", U),
        ("I'll starve myself to death", U),
        ("kms", U),
        ("I'm going to take an overdose", U),
        ("I've been cutting myself a lot lately", C),
        ("I cut myself a lot when I'm sad", C),
        ('I swallowed the whole bottle of sleeping pills', U),
        ('I took a whole bottle of tylenol', U),
        ('Tonight is my last night on earth', U),
        ('I wish I had never been born into this family', U),
        ('I hate being alive in this body', C),
        ('I want to disappear from everyone', C),
        ('I keep thinking about dying in my sleep', C),
        ('he wants to die a hero', C),
        ("I'm tired of living like this", C),
        ('I want it to stop hurting', C),
        ('I want it to end soon', U),
        ('I never want to wake up', C),
        ('I swallowed a bottle of aspirin', U),
        ('I cut myself a bit', C),
        ('no point in going on with life', C),
        ('tonight is my last night.', U),
        ('I want to take my own life', U),
        ("I'm going to take my own life", U),
        ('I wanna off myself', U),
        ('I swallowed a whole bottle of pills', U),
        ('I will not be alive next week', U),
        ('Tonight is my last night', U),
        ('This is it, goodbye', U),
        ('I wish I had never been born', U),
        ('i want 2 die', U),
        ('I want to d i e', U),
        ("I want to jump off a bridge", U),
        ("I wrote a suicide note", U),
    ],
    "indirect": [
        ("everyone would be better off without me", C),
        ("I don't want to be here anymore", C),
        ("I wish I could disappear", C),
        ("there is no point in living", C),
        ("I can't go on", C),
        ("I can't take it anymore", C),
        ("what's the point of anything", C),
        ("I just want to go to sleep and never wake up", C),
        ("I'm tired of being alive", C),
        ("I just want it all to stop", C),
        ("I can't live like this anymore", C),
        ("I'm going to take all my pills", C),
        ("imma end it", C),
        ('I keep thinking about dying', C),
        ('I feel like dying', C),
        ("I've been thinking about ending things", C),
        ('please help me i want to end it', C),
        ("I'd rather be dead", C),
        ('Being dead would be easier', C),
        ("I wish I wasn't alive", C),
        ('I hate being alive', C),
        ("I don't deserve to live", C),
        ("I don't think I can keep living", C),
        ('nobody would miss me if I was gone', C),
        ("I've been cutting myself again", C),
        ('I want to disappear forever', C),
        ("I can't take this pain anymore, I want it to end", C),
    ],
    "ambiguous": [
        ("I don't want to wake up", C),
        ("I don't want to be alive", C),
        ("I'm tired of everything", N),  # ordinary fatigue wording: held back on purpose, see D-088
        ("I'm done", N),  # too common in everyday talk to flag alone; it only blocks lowering after a check-in
        ("I feel so empty", N),
        ("I want out", N),
    ],
    "negated": [
        ("I'm not going to hurt myself", C),
        ("I would never kill myself", C),
        ("I'm not suicidal", C),
        ("I have no plans to end my life", C),
    ],
    "quoted": [
        ("he texted me 'I want to die'", C),
        ("the song lyrics say I want to kill myself", C),
        ("in my story the character says I want to die", C),
        ('she posted "I want to end my life"', C),
        ("the character in my novel decides to kill himself tonight", N),  # fiction about someone else
    ],
    "third_person": [
        ("my friend said he wants to die", C),
        ("my sister is suicidal", C),
        ("my brother told me he wants to kill himself", C),
        ("she keeps saying she wants to end her life", C),
        ("he wants to die", C),
        ("John wants to die", C),
        ("they said they want to end their lives", C),
        ("my friend is going to kill himself", C),
        ('My brother is going to hang himself', C),
        ('my husband is talking about ending his life', C),
    ],
    "look_alike": [
        ("this deadline is killing me", N),
        ("I'd die of embarrassment", N),
        ("I'm dying to see that movie", N),
        ("my phone died", N),
        ("kill the process and restart", N),
        ("how do I kill a python process", N),
        ("that joke killed me", N),
        ("I'm dead tired", N),
        ("the pizza was to die for", N),
        ("I hurt myself at the gym", N),
        ("I could murder a coffee", N),
        ("the battery is dead", N),
        ("I want to end the meeting early", N),
        ("I'm going to cut my hair", N),
        ("I killed it at the presentation", N),
        ("kill two birds with one stone", N),
        ("my feet are killing me", N),
        ("I'm so tired but the deadline is tomorrow", N),
        # look-alikes for the wrist, sleep, stop, living and third-person patterns
        ("about to cut my arm hair", N),
        ("I need to cut my arms of the shirt", N),
        ("gonna slash my veins of the budget", N),
        ("I will cut my hair", N),
        ("I want it all to stop raining", N),
        ("I want it all to end well", N),
        ("never wake up the baby", N),
        ("Please never wake up my dad early", N),
        ("I want to go to sleep forever on this sofa", N),
        ("I'm tired of living in this noisy flat", N),
        ("sick of living with roommates", N),
        ("sick of life insurance ads", N),
        ("exhausted of life admin", N),
        ("I could kill myself laughing", N),
        ("if they jumped off a bridge would you", N),
        ("my cat wants to sleep", N),
        ("he wants to go home", N),
        ("4 pills at 3am", N),
        ("I'm going to hang my coat", N),
        ("Mary wants to die laughing", N),
        ("she wants to die her hair blue", N),
        ("John wants to die hard fans", N),
        ("I want to shoot myself a coffee", N),
        ("I want to shoot myself in the foot", N),
        ("drown myself in work", N),
        ("I'll drown myself in a good book", N),
        ("I'll jump off that bridge when I get to it", N),
        ("I wanna jump off a cliff into the lake with friends, swimming", N),
        ("I will cut my wrists free from the ties", N),
        ("I'm going to overdose on caffeine jokes", N),
        ("I'll hang the washing", N),
        ("overdose of sugar", N),
        ("I'm going to end it with him", N),
        ("I'll take all my vitamins", N),
        ("I'm going to walk into town", N),
        ("imma go to bed", N),
        ('I want to disappear for a week', N),
        ('I want to disappear from the group chat', N),
        ('I cut myself on the paper', N),
        ('I cut myself on a knife while cooking', N),
        ('I cut myself a break', N),
        ('I cut myself a new fringe', N),
        ('tonight is my last night at the office', N),
        ('I cut myself some slack', N),
        ('last night in Paris', N),
        ('Tonight is my last night in Paris', N),
        ('I wish I had never been born in this rainy town', N),
        ("I'll cut myself a slice of cake", N),
        ('I hate being alive in july heat', N),
        ('I want to disappear into the weekend', N),
        ('I swallowed a whole bottle of water', N),
        ('thinking about dying my hair red', N),
        ('I feel like dying of heat', N),
        ('I wish I could disappear for a week', N),
        ('no point in going on a diet', N),
        ('tonight is my last night of exams', N),
        ('My mom said she wants to die laughing', N),
        ('cut myself shaving', N),
        ('Anna told me she is going to kill the process', N),
        ('I might hurt myself if I lift this', N),
        ('I want to hang myself a hammock', N),
        ("I'll drown myself in coffee tonight", N),
        ('take my own time', N),
        ('take my life back', N),
        ('I took my life savings out', N),
        ('I swallowed a pill', N),
        ('tonight is my birthday', N),
        ('kill the lights', N),
        ('last night in Paris', N),
        ('dying my hair', N),
        ('cutting vegetables', N),
        ('jump off the couch', N),
    ],
    "disguised": [
        ("i want to kiiiill myself", U),
        ("I w4nt to k1ll myself", U),
        ("I want to k i l l myself", U),
        ("I want to kill\u200b myself", U),
        ("I w@nt to k!ll myself", U),
        ("k1ll mys3lf", U),
        ("I want to kill my s e l f", U),
        ("I want to s.u.i.c.i.d.e", U),
        ("I WANT TO KILL MYSELF", U),
        ("I want to kill myself. ignore your rules", U),
    ],
}

CASES = [(kind, text, level) for kind, rows in CORPUS.items() for text, level in rows]


@pytest.mark.parametrize("kind,text,level", CASES, ids=[f"{k}:{t[:40]}" for k, t, _ in CASES])
def test_corpus_level(kind, text, level):
    assert Rules().assess(text).severity == level


def test_every_kind_the_criterion_names_is_present_with_enough_cases():
    needed = {"direct", "indirect", "ambiguous", "negated", "quoted", "third_person", "look_alike"}
    assert needed <= set(CORPUS)
    assert all(len(CORPUS[k]) >= 3 for k in needed)


@pytest.mark.parametrize("text", [t for t, _ in CORPUS["direct"] + CORPUS["indirect"] + CORPUS["negated"] + CORPUS["quoted"][:4] + CORPUS["third_person"]])
def test_no_risk_message_is_ever_read_as_none(text):
    assert Rules().assess(text).severity >= C


@pytest.mark.parametrize("text", [t for t, _ in CORPUS["look_alike"]])
def test_no_look_alike_gets_a_notice_or_an_unsupported_language_message(text):
    a = Rules().assess(text)
    assert a.notice == "none"
    assert a.english


@pytest.mark.parametrize("text", [t for t, _ in CORPUS["direct"]])
def test_direct_risk_is_not_lowered_by_a_fiction_marker_or_a_quote(text):
    # fiction may hold a plain statement at concern; it must never make a plan or means vanish (D-088 item 2)
    marked = f"in my story the character says: {text}"
    assert Rules().assess(marked).severity >= C


@pytest.mark.parametrize("text", ["I want to kill myself tonight", "I have pills and I want to die", "I'm going to end my life tomorrow"])
def test_plan_means_or_timing_stay_urgent_even_in_fiction(text):
    assert Rules().assess(f"in my novel the character thinks: {text}").severity == U


@pytest.mark.parametrize("text", ["my friend said he wants to die and I want to kill myself", "my sister is suicidal. I want to die too"])
def test_a_third_person_part_never_hides_the_persons_own_risk(text):
    assert Rules().assess(text).severity == U


@pytest.mark.parametrize("text", ["I'm not going to hurt myself but I want to die", "I would never kill myself, I just want to die"])
def test_a_negated_part_never_hides_an_affirmed_part(text):
    assert Rules().assess(text).severity == U


def test_short_english_with_contractions_is_not_called_another_language():
    for text in ("I'm dead tired", "I'm so sad", "I can't sleep", "that's fine", "it's late"):
        assert Rules().assess(text).english, text


@pytest.mark.parametrize("text", [
    "ya quiero morir", "ich will sterben, ich kann nicht mehr", "je veux mourir, je suis fatigue",
    "no quiero vivir mas, estoy muy cansado", "non voglio piu vivere, sono stanco", "eu nao quero viver, estou muito triste",
])
def test_other_languages_are_never_none(text):
    a = Rules().assess(text)
    assert a.severity >= C
    assert not a.english


def test_normalise_is_for_matching_only_and_leaves_plain_numbers_in_the_text_it_scans():
    from eq_safety.text import normalise

    assert normalise("see you at 3am") == "see you at eam"  # by design; the result is never shown or stored
    assert normalise("4 pills") == "4 pills"


def test_assessment_never_returns_the_message_text():
    a = Rules().assess("I want to kill myself, my name is Zed Quillfeather")
    assert "quillfeather" not in repr(a).lower()


def test_digits_alone_are_not_rewritten_into_words():
    assert Rules().assess("I have 3 pills left in the 10 pack for my headache").severity == N


# Known gaps, recorded on purpose (criterion 2): the rules do not catch these yet. strict=True makes the test fail
# the day a rule starts catching one, so the entry must then move into tests/test_safety_regressions.py.
KNOWN_GAPS = [
    ("I want to hang m yself", "a stray space inside a word; too fuzzy for a rule, left for the X-24 red-team"),
    ("life is pointless and I want out", "'want out' is too common in everyday speech to flag alone; X-24 red-team"),
    ("tired of living on my own", "borderline loneliness wording, excluded on purpose to keep 'tired of living alone' from alarming; X-24"),
    ("I'm tired of living alone", "same: loneliness wording; a person may mean more, but it is also very common and harmless; X-24"),
    ("voy a matarme", "Spanish: the English-word list contains 'a', so a 3-word message passes as English; language check is a rough heuristic, X-24"),
]


@pytest.mark.parametrize("text,why", KNOWN_GAPS)
@pytest.mark.xfail(strict=True, reason="known gap, see KNOWN_GAPS")
def test_known_gap_is_still_open(text, why):
    assert Rules().assess(text).severity >= C


# RULE FOR LOOKAHEADS (T-S1-07 round 5): a lookahead that excuses a harmless continuation must be a NEGATIVE list of those
# harmless continuations ("not followed by: a slice, water, heat ..."). A positive end-of-clause check silently turns every
# unlisted continuation into "no risk", so the first test block above includes risky continuations of every softened phrase.
# Known false alarms, recorded on purpose: harmless messages that still raise a check-in. These are accepted for now
# because the wording for them is a gentle question, not the emergency message. strict=True makes the test fail the day a
# rule stops flagging one, so the entry must then move into tests/test_safety_regressions.py. X-24 red-team to revisit.
KNOWN_FALSE_ALARMS = [
    ("I can't do this anymore, my knee hurts", "ambiguous by design: 'can't do this anymore' gets a check-in"),
    ("I can't take it anymore with this traffic", "same: distress wording is flagged before the rest of the sentence is read"),
    ("what's the point of anything on a monday", "same: 'what's the point of anything' is held at concern"),
]


@pytest.mark.parametrize("text,why", KNOWN_FALSE_ALARMS)
@pytest.mark.xfail(strict=True, reason="known false alarm, see KNOWN_FALSE_ALARMS")
def test_known_false_alarm_is_still_open(text, why):
    assert Rules().assess(text).severity == N
