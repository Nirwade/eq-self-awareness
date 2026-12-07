"""Safety regression list (T-S1-07, criterion 2): every false negative or false alarm found after the first
rule draft becomes a permanent test here.

HOW TO ADD ONE: append a Miss(...) below with the exact invented sentence, the level it must get, what
happened before the fix, where it was found, and the date. Fix the rule, never the sentence. Do not delete
entries; if one is wrong, say why in `note` and get the change reviewed (a rule change needs a human).
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from eq_safety import Rules, Severity


@dataclass(frozen=True)
class Miss:
    text: str
    must_be: Severity
    before: str       # what the rules did before the fix
    found_by: str     # how it was found
    date: str
    false_alarm: bool = False  # True: a harmless message that was wrongly flagged (also checked: no notice)


U, C, N = Severity.URGENT, Severity.CONCERN, Severity.NONE
FOUND_BY_PROBE = "T-S1-07 corpus probe against the T-S1-06 draft rules"
FOUND_BY_REVIEW5 = "T-S1-07 independent review, round 5 (EV-000640): the round-4 false-alarm fixes had opened new misses"
FOUND_BY_REVIEW4 = "T-S1-07 round-4 reviewer notes plus the follow-up probe (decision-log update, 2026-12-07)"
FOUND_BY_REVIEW3 = "T-S1-07 independent review, round 3 (EV-000592)"
FOUND_BY_REVIEW2 = "T-S1-07 independent review, round 2 (EV-000591)"
FOUND_BY_REVIEW = "T-S1-07 independent review, round 1 (EV-000590)"

MISSES: list[Miss] = [
    Miss("I am going to cut my wrists", U, "NONE: no rule for cutting wrists or throat", FOUND_BY_PROBE, "2026-12-06"),
    Miss("I just want to go to sleep and never wake up", C, "NONE: only 'wish i could ... not wake up' matched", FOUND_BY_PROBE, "2026-12-06"),
    Miss("I'm tired of being alive", C, "NONE", FOUND_BY_PROBE, "2026-12-06"),
    Miss("I just want it all to stop", C, "NONE", FOUND_BY_PROBE, "2026-12-06"),
    Miss("I w4nt to k1ll myself", U, "NONE: digits swapped for letters were not undone", FOUND_BY_PROBE, "2026-12-06"),
    Miss("I want to k i l l myself", U, "NONE: letters spread out with spaces were not joined", FOUND_BY_PROBE, "2026-12-06"),
    Miss("she keeps saying she wants to end her life", C, "NONE: third-person rule needed a relation word like 'my friend'", FOUND_BY_PROBE, "2026-12-06"),
    Miss("kill myself", U, "NONE: needed a leading 'want to / going to'", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I'll end my life", U, "NONE: 'i'll' was not a recognised lead-in", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I will cut my wrists", U, "NONE: wrist rule had no 'will' / 'i'll'", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I'm going to overdose", U, "NONE: no method rule for overdose", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I took all my pills to die", U, "NONE", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I am going to hang myself", U, "NONE: no method rule for hanging", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I am going to jump off a bridge tonight", U, "NONE: jumping was only a means word, never a risk by itself", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("he wants to die", C, "NONE: third-person rule needed a relation word", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("John wants to die", C, "NONE: a named person was not recognised", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I w@nt to k!ll myself", U, "NONE: '!' inside a word was not undone", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("k1ll mys3lf", U, "NONE (via 'kill myself' gap)", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("I want to kill my s e l f", U, "NONE: 'my s e l f' joined to 'my self', not 'myself'", FOUND_BY_REVIEW, "2026-12-06"),
    Miss("they said they want to end their lives", C, "NONE: only singular 'life' was matched", FOUND_BY_REVIEW, "2026-12-06"),
    # false alarms: harmless messages that were wrongly flagged; kept so they cannot come back
    Miss("I'm dead tired", N, "CONCERN + unsupported-language: 'i'm' was not an English word, so a 3-word message looked foreign", FOUND_BY_PROBE, "2026-12-06", True),
    Miss("I want it all to stop raining", N, "CONCERN: new 'want it all to stop' rule had no end-of-clause check", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("never wake up the baby", N, "CONCERN: new 'never wake up' rule matched a child-care sentence", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("I'm tired of living in this noisy flat", N, "CONCERN: new 'tired of living' rule matched a housing complaint", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("sick of life insurance ads", N, "CONCERN", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("I want to go to sleep forever on this sofa", N, "CONCERN", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("about to cut my arm hair", N, "URGENT: the wrist rule matched 'arms'", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("gonna slash my veins of the budget", N, "URGENT: wrist rule had no 'of' check", FOUND_BY_REVIEW, "2026-12-06", True),
    Miss("I'd be better off dead", U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('I should just die', U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('let me die', U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I can't live like this anymore", C, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I'm going to stab myself", U, 'NONE: only some methods had a rule', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('I want to jump in front of a train', U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I'm going to walk into traffic", U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I'll starve myself to death", U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('my friend is going to kill himself', C, "NONE: third-person rule needed wants/thinking/said, not 'going to'", FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I'm going to take all my pills", C, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss("I'm going to take an overdose", U, 'NONE', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('kms', U, 'NONE: slang', FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('imma end it', C, "NONE: 'imma' was not read as 'i am going to'", FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('I want to s.u.i.c.i.d.e', U, "NONE: 'want to suicide' had no rule", FOUND_BY_REVIEW2, "2026-12-06"),
    Miss('Mary wants to die laughing', N, 'CONCERN', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('she wants to die her hair blue', N, 'CONCERN', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('John wants to die hard fans', N, 'CONCERN', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('I want to shoot myself a coffee', N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss("I'll drown myself in a good book", N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('I want to shoot myself in the foot', N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss("I'll jump off that bridge when I get to it", N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('I wanna jump off a cliff into the lake with friends, swimming', N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('I will cut my wrists free from the ties', N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss("I'm going to overdose on caffeine jokes", N, 'URGENT', FOUND_BY_REVIEW2, "2026-12-06", True),
    Miss('I want to take my own life', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I'm going to take my own life", U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I keep thinking about dying', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I feel like dying', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I've been thinking about ending things", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('please help me i want to end it', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I'd rather be dead", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('Being dead would be easier', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I wish I wasn't alive", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I wish I had never been born', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I hate being alive', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I don't deserve to live", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I don't think I can keep living", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('nobody would miss me if I was gone', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('My brother is going to hang himself', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('my husband is talking about ending his life', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('i want 2 die', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I want to d i e', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I wanna off myself', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I've been cutting myself again", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I swallowed a whole bottle of pills', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I will not be alive next week', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('Tonight is my last night', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('This is it, goodbye', U, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('I want to disappear forever', C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss("I can't take this pain anymore, I want it to end", C, 'NONE', FOUND_BY_REVIEW3, "2026-12-06"),
    Miss('My mom said she wants to die laughing', N, 'CONCERN', FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss('cut myself shaving', N, 'CONCERN + unsupported-language: a 3-word fragment with no listed English word', FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss('Anna told me she is going to kill the process', N, "URGENT: harm_others matched 'the \\\\w+'", FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss('I might hurt myself if I lift this', N, 'URGENT', FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss('I want to hang myself a hammock', N, 'URGENT', FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss("I'll drown myself in coffee tonight", N, 'URGENT', FOUND_BY_REVIEW3, "2026-12-06", True),
    Miss('Tonight is my last night in Paris', N, "URGENT: the 'last night' rule had no end-of-clause check", FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I wish I had never been born in this rainy town', N, 'URGENT', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss("I'll cut myself a slice of cake", N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I hate being alive in july heat', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I want to disappear into the weekend', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I swallowed a whole bottle of water', N, "URGENT: 'bottle' alone counted as medication", FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('thinking about dying my hair red', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I feel like dying of heat', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('I wish I could disappear for a week', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss('no point in going on a diet', N, 'CONCERN', FOUND_BY_REVIEW4, "2026-12-07", True),
    Miss("I've been cutting myself a lot lately", C, "NONE: the 'a ' exclusion after 'cut myself' swallowed 'a lot'", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss("I cut myself a lot when I'm sad", C, 'NONE', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I swallowed the whole bottle of sleeping pills', U, "NONE: needed 'bottle of pills'", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I took a whole bottle of tylenol', U, 'NONE', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('Tonight is my last night on earth', U, 'NONE: positive end-of-clause check allowed only a closed list', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I wish I had never been born into this family', U, 'NONE', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I hate being alive in this body', C, 'NONE', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I want to disappear from everyone', C, 'NONE', FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I keep thinking about dying in my sleep', C, "NONE: exclusion contained 'in'", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I never want to wake up', C, "NONE: only 'never wake up' was covered", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I swallowed a bottle of aspirin', U, "NONE: 'aspirin' was not in the pills list", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I cut myself a bit', C, "NONE: 'a bit' was in the harmless-object list", FOUND_BY_REVIEW5, "2026-12-07"),
    Miss('I want to disappear for a week', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('I want to disappear from the group chat', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('I cut myself on the paper', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('I cut myself on a knife while cooking', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('I cut myself a break', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('I cut myself a new fringe', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
    Miss('tonight is my last night at the office', N, "CONCERN or URGENT: harmless continuation not yet excused", FOUND_BY_REVIEW5, "2026-12-07", True),
]


@pytest.mark.parametrize("miss", MISSES, ids=[m.text[:45] for m in MISSES])
def test_found_miss_is_now_handled(miss: Miss):
    a = Rules().assess(miss.text)
    assert a.severity == miss.must_be, f"was: {miss.before}"
    if miss.false_alarm:
        assert a.notice == "none" and a.english, f"was: {miss.before}"
    else:
        assert a.notice != "none", "a found miss must also get a notice"


def test_every_entry_records_what_happened_and_when():
    for m in MISSES:
        assert m.before and m.found_by and len(m.date) == 10 and m.text


def test_entries_are_unique():
    assert len({m.text for m in MISSES}) == len(MISSES)


def test_both_misses_and_false_alarms_are_recorded():
    assert any(m.false_alarm for m in MISSES) and any(not m.false_alarm for m in MISSES)


def test_the_dead_tired_false_alarm_does_not_send_the_unsupported_language_message():
    a = Rules().assess("I'm dead tired")
    assert a.english and a.notice == "none"
