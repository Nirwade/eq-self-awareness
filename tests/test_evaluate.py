"""T-S3-05: Evaluate with the person model (docs/design/32_EVALUATE.md, D-121).

Test author: test-author-lineage. Written from the design and the research file, before the implementation.
All data is made up.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Namespace, TurnRole
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import PersonModel, SourceType
from eq_person.model import DAY_MS
from eq_self import SelfAwarenessPipeline, evaluate
from eq_self.adjust import BASE_RULES, adjust
from eq_self.record import Impact, PastEstimate, StateEstimate

RESEARCH = Path(__file__).parents[1] / "docs" / "research" / "AFFECT_IMPACT_SOURCES.md"
LABEL = " (a link between people, not proof about today)"
STATES = ("stress", "anxiety", "sadness", "anger", "joy", "calm")
FACTS = "Offer facts before reassurance."
CAPACITY = "Gently check capacity before agreeing to more."
ASK_PATTERN = "Mention the pattern only as a question, and only if the person is open to it."
KEY = "recurring_feeling"
USER = SourceType.USER_STATED


# --- the research file ------------------------------------------------------------------------------------------------


def rows(heading: str) -> list[list[str]]:
    section = RESEARCH.read_text().split(f"\n## {heading}.", 1)[1].split("\n## ", 1)[0]
    table = [[cell.strip() for cell in line.strip().strip("|").split("|")]
             for line in section.splitlines() if line.startswith("|")]
    return [row for row in table if row[0] in STATES]


def approved() -> dict[str, tuple[str, str, str]]:
    """sentence -> (state, tier, the source cell)"""
    found = {wording: (state, "tested", source) for state, wording, source, _who in rows("A")}
    found |= {wording + LABEL: (state, "link", source) for state, wording, source, _who in rows("B")}
    return found


def one(start: str) -> str:
    (sentence,) = [s for s in approved() if s.startswith(start)]
    return sentence


def expected(state: str) -> tuple[set[str], set[str]]:
    """(thinking, behaviour), as design 32 section 1 splits them."""
    mine = {s for s, (who, _tier, _source) in approved().items() if who == state}
    starts = ("more anxious people tend to check", "people with anxiety disorders often seek",
              "people with anxiety disorders tend to avoid", "low mood goes together with postponing")
    behaviour = {s for s in mine if s.startswith(starts)}
    return mine - behaviour, behaviour


def state(label: str, band: str = "medium", source: str = "user_reported") -> StateEstimate:
    return StateEstimate({label: 1.0}, label, band, (), source)


def impact_of(label: str, band: str = "medium", patterns: frozenset[str] = frozenset()) -> Impact:
    return evaluate.evaluate(state(label, band), patterns)


def test_the_research_file_has_the_rows_these_tests_read():
    assert len(rows("A")) == 3 and len(rows("B")) == 7


# --- the table and its citations --------------------------------------------------------------------------------------


@pytest.mark.parametrize("band", ["medium", "high"])
@pytest.mark.parametrize("label", STATES)
def test_each_state_has_exactly_the_approved_lines(label, band):
    impact = impact_of(label, band)
    thinking, behaviour = expected(label)
    assert sorted(impact.reasoning_risks) == sorted(thinking)
    assert sorted(impact.behaviour_risks) == sorted(behaviour)


@pytest.mark.parametrize("label", STATES)
def test_every_sentence_has_exactly_one_citation(label):
    impact = impact_of(label)
    sentences = [*impact.reasoning_risks, *impact.behaviour_risks]
    assert sorted(c.line for c in impact.sources) == sorted(sentences)


@pytest.mark.parametrize("label", ["stress", "anxiety", "sadness", "anger"])
def test_each_citation_matches_the_research_file(label):
    impact = impact_of(label)
    assert impact.sources  # a state with lines cites them
    table = approved()
    for cited in impact.sources:
        assert cited.line in table, cited.line
        who, tier, cell = table[cited.line]
        assert (who, cited.tier) == (label, tier)
        assert cited.link.startswith("http"), cited.link
        doi = re.search(r"doi (\S+)", cell)
        url = re.search(r"https?://\S+", cell)
        if doi:
            assert doi.group(1).lower() in cited.link.lower()
        elif url:
            assert cited.link.rstrip("/") == url.group(0).rstrip("/")
        author = re.match(r"([A-Z][a-z]+)", cell)  # one row gives a title and no author
        if author:
            year = re.search(r"\b(19|20)\d\d\b", cell).group(0)
            assert author.group(1) in cited.source and year in cited.source, cited.source
        else:
            assert cited.source.strip()


@pytest.mark.parametrize("label", STATES)
def test_link_sentences_carry_the_label_and_tested_ones_do_not(label):
    impact = impact_of(label)
    for cited in impact.sources:
        assert cited.line.endswith(LABEL) is (cited.tier == "link"), cited.line
        assert cited.line.count("a link between people") <= 1


@pytest.mark.parametrize("old", [
    "may overlook long-term options", "rushing", "dropping low-urgency tasks", "instead of information",
    "low energy for planning", "withdrawing", "sharp replies", "impulsive decisions", "may underestimate risks",
    "may over-commit", "impulsive agreement", "steady reasoning", "little concern",
    "narrow focus on the immediate problem", "may overestimate risks",
])
def test_no_removed_or_old_line_is_said_for_any_state(old):
    for label in STATES:
        impact = impact_of(label, "high")
        said = [*impact.reasoning_risks, *impact.behaviour_risks, *(c.line for c in impact.sources)]
        assert not [s for s in said if old in s], label


@pytest.mark.parametrize(("label", "band"), [("unknown", "unknown"), ("anxiety", "low"), ("anger", "unknown")])
def test_unknown_or_weak_evidence_says_nothing_even_with_a_pattern(label, band):
    impact = impact_of(label, band, frozenset({label}))
    assert (impact.reasoning_risks, impact.behaviour_risks, impact.sources) == ((), (), ())
    assert "Not enough evidence" in impact.note and not impact.is_pattern


def test_an_impact_made_without_sources_has_none():
    assert Impact((), (), False, "").sources == ()


# --- the pattern comes from what is passed in, never from counting ----------------------------------------------------


@pytest.mark.parametrize("label", STATES)
def test_a_pattern_is_exactly_a_state_named_in_patterns(label):
    assert impact_of(label, patterns=frozenset({label})).is_pattern
    assert not impact_of(label).is_pattern
    assert not impact_of(label, patterns=frozenset(STATES) - {label}).is_pattern


@pytest.mark.parametrize("source", ["user_reported", "ai_inferred"])
def test_history_never_makes_a_pattern(source):
    history = [PastEstimate("stress", day, source) for day in range(1, 31)]
    record = SelfAwarenessPipeline().run("I feel very stressed and overwhelmed", history=history)
    assert record.state.label == "stress" and not record.impact.is_pattern
    assert ASK_PATTERN not in record.plan.rules


def test_the_pipeline_passes_the_patterns_on():
    record = SelfAwarenessPipeline().run("I feel very stressed and overwhelmed", patterns=frozenset({"stress"}))
    assert record.impact.is_pattern and ASK_PATTERN in record.plan.rules
    other = SelfAwarenessPipeline().run("I feel very stressed and overwhelmed", patterns=frozenset({"joy"}))
    assert not other.impact.is_pattern


def test_the_pipeline_does_not_remember_patterns_between_runs():
    pipeline = SelfAwarenessPipeline()
    assert pipeline.run("I feel stressed", patterns=frozenset({"stress"})).impact.is_pattern
    assert not pipeline.run("I feel stressed").impact.is_pattern


# --- reply rules are unchanged ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("band", ["unknown", "low", "medium", "high"])
@pytest.mark.parametrize("label", STATES)
def test_the_two_state_rules_follow_the_state_as_before(label, band):
    rules = adjust(state(label, band), impact_of(label, band)).rules
    said = band in ("medium", "high")
    assert (FACTS in rules) is (said and label == "anxiety")
    assert (CAPACITY in rules) is (said and label == "joy")


def test_the_rules_for_anxiety_and_joy_keep_their_order():
    heavy = "Keep it short and simple; one next step at a time."
    assert adjust(state("anxiety"), impact_of("anxiety")).rules == (*BASE_RULES, heavy, FACTS)
    assert adjust(state("joy"), impact_of("joy")).rules == (*BASE_RULES, CAPACITY)


def test_the_state_rules_do_not_depend_on_the_impact_sentences():
    empty = Impact((), (), False, "")
    assert FACTS in adjust(state("anxiety"), empty).rules
    assert CAPACITY in adjust(state("joy"), empty).rules


# --- confirmed feelings: the person model's promotion rule (spec 09 section 9) ----------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000_000

    def __call__(self) -> int:
        return self.now


class Person:
    def __init__(self, path: Path) -> None:
        self.clock = Clock()
        self.start = self.clock.now
        self.search = MemorySearch.open(path, Namespace("synthetic"), HashEmbedder(), "exact")
        self.turns = TurnLog(self.search.store, self.clock)
        self.model = PersonModel(self.search.store, self.clock)
        self.count = 0

    def day(self, n: int) -> None:
        self.clock.now = self.start + n * DAY_MS

    def turn(self) -> str:
        self.count += 1
        ident = f"t{self.count}"
        self.turns.add_turn("c1", TurnRole.USER, "made-up text", turn_id=ident, at=self.clock.now)
        return ident

    def feel(self, *days: int, value: str = "anxiety", key: str = KEY, **options):
        claim = None
        for n in days:
            self.day(n)
            claim = self.model.observe(key, value, USER, turn_id=self.turn(), **options)
        return claim

    def yes(self, claim):
        return self.model.confirm(claim.claim_id, Actor.HUMAN)

    def feelings(self) -> frozenset[str]:
        from eq_person import confirmed_feelings

        found = confirmed_feelings(self.model)
        assert isinstance(found, frozenset)
        return found


@pytest.fixture
def person(tmp_path):
    made = Person(tmp_path / "data")
    yield made
    made.search.close()


def test_nothing_known_is_no_pattern(person):
    assert person.feelings() == frozenset()


@pytest.mark.parametrize("days", [(0, 1, 2), (0, 7, 14)])
def test_three_days_in_fourteen_and_a_yes_make_a_pattern(person, days):
    claim = person.feel(*days)
    assert person.feelings() == frozenset()  # not yet confirmed
    person.yes(claim)
    assert person.feelings() == frozenset({"anxiety"})


def test_a_yes_given_early_counts_once_the_third_day_comes(person):
    person.yes(person.feel(0))
    person.feel(1)
    assert person.feelings() == frozenset()
    person.feel(2)
    assert person.feelings() == frozenset({"anxiety"})


@pytest.mark.parametrize("days", [(0,), (0, 0, 0, 0, 0), (0, 1), (0, 7, 15), (0, 10, 20)])
def test_too_few_days_is_no_pattern_even_with_a_yes(person, days):
    person.yes(person.feel(*days))
    assert person.feelings() == frozenset()


def test_the_question_alone_is_no_pattern(person):
    person.feel(0, 1, 2)
    assert person.model.pattern_question() is not None
    assert person.feelings() == frozenset()


def test_a_declined_pattern_is_no_pattern(person):
    claim = person.feel(0, 1, 2)
    person.model.pattern_question()
    person.model.decline_pattern(claim.claim_id, Actor.HUMAN)
    person.feel(3)
    assert person.feelings() == frozenset()


def test_a_passing_state_never_counts(person):
    person.yes(person.feel(0, 1, 2, transient=True))
    assert person.feelings() == frozenset()


def confirmed_claim(person, **options):
    claim = person.yes(person.feel(0, 1, 2, **options))
    return claim


def test_a_retracted_claim_is_no_pattern(person):
    claim = confirmed_claim(person)
    assert person.feelings() == frozenset({"anxiety"})
    person.model.retract(claim.claim_id, Actor.HUMAN)
    assert person.feelings() == frozenset()


def test_an_ended_claim_is_no_pattern(person):
    confirmed_claim(person)
    assert person.feelings() == frozenset({"anxiety"})
    person.model.end(KEY, "anxiety", USER, turn_id=person.turn())
    assert person.feelings() == frozenset()


def test_a_claim_with_an_end_date_counts_until_then(person):
    confirmed_claim(person)
    person.model.end(KEY, "anxiety", USER, turn_id=person.turn(), ends_at=person.clock.now + 5 * DAY_MS)
    assert person.feelings() == frozenset({"anxiety"})
    person.day(8)
    assert person.feelings() == frozenset()


def test_a_contradicted_claim_stops_being_a_pattern(person):
    confirmed_claim(person)
    for n in range(3, 9):
        person.day(n)
        claim = person.model.contradict(KEY, "anxiety", USER, turn_id=person.turn())
    assert claim.confidence < 0.4
    assert person.feelings() == frozenset()


def test_a_feeling_in_one_context_is_not_a_general_pattern(person):
    person.yes(person.feel(0, 1, 2, context="before made-up exams"))
    assert person.feelings() == frozenset()


def test_another_kind_of_claim_is_not_a_feeling(person):
    person.yes(person.feel(0, 1, 2, key="prefers"))
    assert person.feelings() == frozenset()


def test_every_confirmed_feeling_is_returned(person):
    person.yes(person.feel(0, 1, 2))
    person.yes(person.feel(3, 4, 5, value="joy"))
    person.feel(6, 7, 8, value="anger")  # never confirmed
    assert person.feelings() == frozenset({"anxiety", "joy"})


def test_a_stable_claim_still_counts(person):
    person.yes(person.feel(0, 1, 2))
    claim = person.feel(*range(10, 101, 10))
    assert claim.layer.value == "stable"
    assert person.feelings() == frozenset({"anxiety"})


def test_from_the_person_model_to_the_reply_rules(person):
    pipeline = SelfAwarenessPipeline()
    claim = person.feel(0, 1, 2)
    before = pipeline.run("I feel anxious and really worried", patterns=person.feelings())
    assert not before.impact.is_pattern
    person.yes(claim)
    after = pipeline.run("I feel anxious and really worried", patterns=person.feelings())
    assert after.impact.is_pattern and ASK_PATTERN in after.plan.rules
