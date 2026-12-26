"""T-S2-18 (D-104): repeats only let EQ ask; the person decides whether something is a pattern."""

# ruff: noqa: F811  (pytest fixtures imported from test_person_model)
from __future__ import annotations

import sqlite3

import pytest
from test_person_model import NS, USER, VALUE, clock, world  # noqa: F401 (fixtures)

from eq_memory import migrations
from eq_memory.delete import Deletion
from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, DeleteReason, RuleViolation
from eq_memory.retrieval import MemorySearch
from eq_person import Layer, PersonModel, SourceType
from eq_person.model import Event

HUMAN = Actor.HUMAN


def repeat(world, days, value=VALUE, **kw):
    for day in days:
        claim = world.see(USER, day, value=value, **kw)
    return claim


@pytest.mark.parametrize("days", [(0, 1, 2), tuple(range(30)), tuple(range(0, 200, 5))])
def test_repeats_alone_never_move_a_claim_up(world, days):
    claim = repeat(world, days)
    assert claim.layer is Layer.CURRENT and not claim.user_confirmed
    assert Event.PROMOTED not in [h.event for h in world.model.history(claim.claim_id)]


def test_it_is_asked_only_once_the_count_and_confidence_are_met(world):
    repeat(world, (0, 1))
    assert world.model.pattern_question() is None
    claim = repeat(world, (2,))
    assert world.model.pattern_question().claim_id == claim.claim_id
    assert world.model.pattern_question() is None
    repeat(world, (3, 4, 40, 41, 42))
    assert world.model.pattern_question() is None  # no answer: not asked again


def test_days_too_far_apart_or_low_confidence_do_not_ask(world):
    repeat(world, (0, 10, 20))
    assert world.model.pattern_question() is None
    for day in (30, 31, 32):
        world.see(SourceType.AI_INFERRED, day, value="weak")
    assert world.model.pattern_question() is None  # alpha 1.75, beta 1: below 0.65


def test_two_claims_are_asked_oldest_first_one_each(world):
    first = repeat(world, (0, 1, 2), value="first")
    second = repeat(world, (3, 4, 5), value="second")
    asked = [world.model.pattern_question() for _ in range(3)]
    assert [c and c.claim_id for c in asked] == [first.claim_id, second.claim_id, None]


def test_a_yes_makes_it_evolving(world):
    claim = repeat(world, (0, 1, 2))
    claim = world.model.confirm(world.model.pattern_question().claim_id, HUMAN)
    assert claim.layer is Layer.EVOLVING and claim.user_confirmed


def test_a_yes_before_enough_days_waits_for_them(world):
    claim = repeat(world, (0,))
    assert world.model.confirm(claim.claim_id, HUMAN).layer is Layer.CURRENT
    assert repeat(world, (1, 2)).layer is Layer.EVOLVING
    assert world.model.pattern_question() is None


@pytest.mark.parametrize("actor", [a for a in Actor if a is not Actor.HUMAN])
def test_only_a_human_can_say_no(world, actor):
    claim = repeat(world, (0, 1, 2))
    with pytest.raises(RuleViolation, match="Only the person"):
        world.model.decline_pattern(claim.claim_id, actor)


def test_a_no_is_kept_and_changes_nothing_about_the_claim(world):
    before = repeat(world, (0, 1, 2))
    world.model.pattern_question()
    after = world.model.decline_pattern(before.claim_id, HUMAN)
    assert after == before
    rows = world.model.store.connection.execute("SELECT declined_at FROM claim_pattern_questions").fetchall()
    assert [r[0] for r in rows] == [world.clock.now]


def test_after_a_no_only_days_more_than_14_later_raise_it_again(world):
    claim = repeat(world, (0, 1, 2))
    world.model.pattern_question()
    world.model.decline_pattern(claim.claim_id, HUMAN)  # day 2: quiet up to and including day 16
    for day in (3, 4, 5, 14, 15, 16):
        repeat(world, (day,))
        assert world.model.pattern_question() is None, day
    repeat(world, (17, 18))
    assert world.model.pattern_question() is None
    repeat(world, (19,))
    assert world.model.pattern_question().claim_id == claim.claim_id
    assert world.model.pattern_question() is None


def test_a_no_before_being_asked_counts_too(world):
    claim = repeat(world, (0,))
    world.model.decline_pattern(claim.claim_id, HUMAN)
    repeat(world, (1, 2, 3))
    assert world.model.pattern_question() is None


def test_passing_and_retracted_claims_are_never_asked_about(world):
    passing = repeat(world, (0, 1, 2), value="tired", transient=True)
    assert world.model.pattern_question() is None
    with pytest.raises(RuleViolation):
        world.model.decline_pattern(passing.claim_id, HUMAN)
    claim = repeat(world, (3, 4, 5))
    world.model.retract(claim.claim_id, HUMAN)
    assert world.model.pattern_question() is None


def test_a_forgotten_claim_is_never_asked_about(world):
    claim = repeat(world, (0, 1, 2))
    with world.model.store.transaction():
        world.model.store.forget_claim(claim.claim_id, world.clock.now)
    assert world.model.get(claim.claim_id).value != VALUE
    assert world.model.pattern_question() is None


@pytest.mark.parametrize("sql", ["DELETE FROM claim_pattern_questions",
                                 "UPDATE claim_pattern_questions SET declined_at = NULL",
                                 "UPDATE claim_pattern_questions SET asked_at = 0",
                                 ("INSERT OR REPLACE INTO claim_pattern_questions SELECT question_id, claim_id, "
                                  "asked_at, NULL FROM claim_pattern_questions")])
def test_the_database_keeps_the_answer(world, sql):
    claim = repeat(world, (0, 1, 2))
    world.model.decline_pattern(claim.claim_id, HUMAN)
    with pytest.raises(sqlite3.IntegrityError):
        world.model.store.connection.execute(sql)


def test_deleting_the_source_memory_and_restoring_an_older_copy_never_bring_the_question_back(world, monkeypatch):
    memory = world.memory()
    for day in (0, 1, 2):
        world.clock.day(day)
        claim = world.model.observe("employer", "Quillfeather Industries", USER, memory_id=memory)
    world.model.pattern_question()
    path = next((world.tmp / "shashi").glob("*.db"))
    backup = migrations.make_backup(path)
    monkeypatch.setattr(migrations, "reconcile_backups", lambda p: None)  # this copy is not wiped by the delete
    Deletion(world.search).delete(memory, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    monkeypatch.undo()
    assert world.model.pattern_question() is None
    world.search.close()
    migrations.restore(path, backup, namespace=str(NS))
    again = MemorySearch.open(world.tmp, NS, HashEmbedder(), "exact")
    try:
        model = PersonModel(again.store, world.clock)
        assert model.get(claim.claim_id).value != "Quillfeather Industries"
        assert model.pattern_question() is None
        rows = again.store.connection.execute("SELECT claim_id FROM claim_pattern_questions").fetchall()
        assert [r[0] for r in rows] == [claim.claim_id]  # ids and times only, kept
    finally:
        again.close()
