"""T-S2-14: pending candidate claims (spec 09 section 9b)."""

from __future__ import annotations

import sqlite3

import pytest
from test_deletion import add, db_file, raw, search  # noqa: F401  (search is a fixture)
from test_person_model import Clock

from eq_memory import lineage
from eq_memory.delete import Deletion
from eq_memory.model import Actor, DeleteReason, NotFound, RuleViolation
from eq_person import CandidateStatus, ClaimStatus, PersonModel
from eq_person import SourceType as Source

USER, OBSERVED, AI = Source.USER_STATED, Source.OBSERVED, Source.AI_INFERRED
OLD, NEW = "Northwind Traders", "Quillfeather Kayak Cooperative"


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def person(search, clock):  # noqa: F811
    return PersonModel(search.store, clock)


def source(search, words="something said"):  # noqa: F811
    return add(search, f"{words} {search.store.count()}").memory_id


def state(person, search, value=OLD, kind=USER, memory=None, **kw):  # noqa: F811
    return person.observe("employer", value, kind, memory_id=memory or source(search), **kw)


@pytest.mark.parametrize("kind", [OBSERVED, AI])
def test_a_guessed_new_value_waits_and_changes_nothing_said_about_the_person(person, search, clock, kind):  # noqa: F811
    old = state(person, search)
    seen = source(search)
    returned = state(person, search, NEW, kind, seen)
    assert returned == old == person.get(old.claim_id)
    assert person.active_claims() == [old] and person.all_claims() == [old]
    assert len(person.evidence(old.claim_id)) == 1 and len(person.history(old.claim_id)) == 2
    [guess] = person.candidates.pending()
    assert (guess.key, guess.value, guess.status, guess.created_at) == ("employer", NEW, CandidateStatus.PENDING, clock.now)
    [row] = person.candidates.evidence(guess.candidate_id)
    assert (row.source_type, row.memory_id, row.turn_id, row.at) == (kind, seen, None, clock.now)
    assert lineage.sources(search.store, memory_id=seen) == [("memory", seen)]
    assert ("candidate", guess.candidate_id) in lineage.descendants(search.store, ("memory", seen))


def test_a_guess_for_an_empty_slot_is_never_active_either(person, search):  # noqa: F811
    assert state(person, search, NEW, AI) is None
    assert person.all_claims() == [] and [c.value for c in person.candidates.pending()] == [NEW]


def test_any_number_of_guesses_never_weaken_or_close_the_holder(person, search, clock):  # noqa: F811
    old = state(person, search)
    for day in range(1, 30):
        clock.day(day)
        state(person, search, NEW, OBSERVED)
    assert person.get(old.claim_id) == old and len(person.candidates.pending()) == 1


def test_the_person_is_asked_once(person, search, clock):  # noqa: F811
    state(person, search, NEW, AI)
    first = person.candidates.next_question()
    assert first.value == NEW and first.asked_at == clock.now
    assert person.candidates.next_question() is None
    state(person, search, NEW, OBSERVED)  # more evidence does not ask again
    assert person.candidates.next_question() is None
    assert len(person.candidates.pending()) == 1


def test_confirming_makes_it_the_active_claim_and_keeps_the_old_one_as_history(person, search, clock):  # noqa: F811
    old = state(person, search)
    seen, answer = source(search), source(search)
    state(person, search, NEW, AI, seen)
    guess = person.candidates.pending()[0]
    clock.day(3)
    new = person.candidates.confirm(guess.candidate_id, Actor.HUMAN, memory_id=answer)
    assert person.active_claims() == [new] and new.value == NEW and new.user_confirmed
    closed = person.get(old.claim_id)
    assert (closed.status, closed.replaced_by, closed.value) == (ClaimStatus.SUPERSEDED, new.claim_id, OLD)
    assert [(e.source_type, e.memory_id) for e in person.evidence(new.claim_id)] == [(USER, answer), (AI, seen)]
    done = person.candidates.get(guess.candidate_id)
    assert (done.status, done.claim_id) == (CandidateStatus.CONFIRMED, new.claim_id)
    assert person.candidates.pending() == []


def test_correcting_uses_the_persons_value(person, search):  # noqa: F811
    state(person, search)
    state(person, search, NEW, AI)
    guess = person.candidates.pending()[0]
    new = person.candidates.correct(guess.candidate_id, "Contoso", Actor.HUMAN, memory_id=source(search))
    assert person.active_claims() == [new] and new.value == "Contoso" and new.user_confirmed
    assert len(person.evidence(new.claim_id)) == 1  # the guess is not support for another value
    assert person.candidates.get(guess.candidate_id).status is CandidateStatus.CORRECTED


def test_a_rejected_guess_is_kept_and_the_same_evidence_does_not_ask_again(person, search):  # noqa: F811
    old = state(person, search)
    seen = source(search)
    state(person, search, NEW, AI, seen)
    guess = person.candidates.pending()[0]
    person.candidates.reject(guess.candidate_id, Actor.HUMAN)
    for kind in (AI, OBSERVED):
        state(person, search, NEW, kind, seen)
    assert person.candidates.pending() == [] and person.candidates.next_question() is None
    assert person.get(old.claim_id) == old
    assert person.candidates.get(guess.candidate_id).status is CandidateStatus.REJECTED
    state(person, search, NEW, AI)  # new evidence is a new question
    assert person.candidates.next_question().candidate_id != guess.candidate_id


def test_only_the_person_answers_and_only_once(person, search):  # noqa: F811
    state(person, search, NEW, AI)
    guess = person.candidates.pending()[0]
    answer = source(search)
    for actor in (Actor.LLM, Actor.SYSTEM):
        with pytest.raises(RuleViolation):
            person.candidates.confirm(guess.candidate_id, actor, memory_id=answer)
        with pytest.raises(RuleViolation):
            person.candidates.reject(guess.candidate_id, actor)
    with pytest.raises(RuleViolation):
        person.candidates.confirm(guess.candidate_id, Actor.HUMAN)  # an answer has a source
    assert person.all_claims() == [] and person.candidates.get(guess.candidate_id).status is CandidateStatus.PENDING
    person.candidates.reject(guess.candidate_id, Actor.HUMAN)
    with pytest.raises(RuleViolation):
        person.candidates.confirm(guess.candidate_id, Actor.HUMAN, memory_id=answer)
    with pytest.raises(NotFound):
        person.candidates.reject("cnd_nothing", Actor.HUMAN)
    with pytest.raises(sqlite3.DatabaseError):
        search.store.connection.execute("UPDATE claim_candidates SET status = 'pending'")


@pytest.mark.parametrize("said,status", [(NEW, CandidateStatus.CONFIRMED), ("Contoso", CandidateStatus.CORRECTED)])
def test_what_the_person_states_themselves_leaves_nothing_to_ask(person, search, said, status):  # noqa: F811
    state(person, search, NEW, AI)
    claim = state(person, search, said)
    [guess] = person.candidates.all()
    assert (guess.status, guess.claim_id) == (status, claim.claim_id)
    assert person.candidates.next_question() is None


def test_evidence_for_the_value_already_held_and_many_value_keys_are_unchanged(person, search):  # noqa: F811
    old = state(person, search)
    assert state(person, search, OLD, OBSERVED).confidence > old.confidence
    liked = person.observe("likes", "tea", AI, memory_id=source(search))
    assert liked.status is ClaimStatus.ACTIVE and person.candidates.all() == []


@pytest.mark.parametrize("forget", [False, True])
def test_deleting_the_only_source_removes_the_guess_from_the_file_and_backups(person, search, tmp_path, forget):  # noqa: F811
    seen = source(search)
    state(person, search, NEW, AI, seen)
    person.candidates.reject(person.candidates.pending()[0].candidate_id, Actor.HUMAN)
    state(person, search, NEW, OBSERVED, seen)
    state(person, search, "Contoso Holdings", OBSERVED, seen)
    backup = tmp_path / "copy.db"
    with sqlite3.connect(backup) as copy:
        search.store.connection.backup(copy)
    Deletion(search).delete(seen, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=forget)
    assert {(c.value, c.status) for c in person.candidates.all()} == {("forgotten", CandidateStatus.FORGOTTEN)}
    assert b"Quillfeather" not in raw(db_file(tmp_path)) and b"Contoso" not in raw(db_file(tmp_path))
    from eq_memory import migrations

    assert migrations.holds_deleted(backup, [seen], [])
    migrations.apply_deletions(backup, [seen])
    assert not migrations.holds_deleted(backup, [seen], [])
    assert b"Quillfeather" not in raw(backup)


def test_a_guess_with_another_source_stays_when_one_source_is_deleted(person, search):  # noqa: F811
    first, second = source(search), source(search)
    state(person, search, NEW, AI, first)
    state(person, search, NEW, AI, second)
    Deletion(search).delete(first, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert [c.value for c in person.candidates.pending()] == [NEW]


def test_candidate_evidence_is_append_only(person, search):  # noqa: F811
    state(person, search, NEW, AI)
    for sql in ("UPDATE claim_candidate_evidence SET at = 1", "DELETE FROM claim_candidate_evidence",
                "DELETE FROM claim_candidates"):
        with pytest.raises(sqlite3.DatabaseError):
            search.store.connection.execute(sql)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_deleting_the_sources_one_after_another_removes_the_guess(person, search, tmp_path, order):  # noqa: F811
    state(person, search)
    seen = [source(search), source(search)]
    state(person, search, NEW, AI, seen[0])
    state(person, search, NEW, OBSERVED, seen[1])
    backup = tmp_path / "copy.db"
    with sqlite3.connect(backup) as copy:
        search.store.connection.backup(copy)
    for i in order:
        Deletion(search).delete(seen[i], Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert [c.status for c in person.candidates.all()] == [CandidateStatus.FORGOTTEN]
    assert person.candidates.pending() == [] and person.candidates.next_question() is None
    assert b"Quillfeather" not in raw(db_file(tmp_path))
    from eq_memory import migrations

    migrations.apply_deletions(backup, seen)
    assert not migrations.holds_deleted(backup, seen, []) and b"Quillfeather" not in raw(backup)


def test_a_deleted_memory_makes_no_guess_and_supports_no_claim(person, search):  # noqa: F811
    first, second = source(search), source(search)
    state(person, search, NEW, AI, first)
    state(person, search, NEW, AI, second)
    Deletion(search).delete(first, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    state(person, search, "Contoso", AI, first)
    assert [c.value for c in person.candidates.pending()] == [NEW]
    new = person.candidates.confirm(person.candidates.pending()[0].candidate_id, Actor.HUMAN, memory_id=source(search))
    assert first not in [e.memory_id for e in person.evidence(new.claim_id)]


def test_what_the_guess_was_made_from_is_not_the_persons_answer(person, search):  # noqa: F811
    seen = source(search)
    state(person, search, NEW, OBSERVED, seen)
    guess = person.candidates.pending()[0]
    with pytest.raises(RuleViolation):
        person.candidates.confirm(guess.candidate_id, Actor.HUMAN, memory_id=seen)
    with pytest.raises(RuleViolation):
        person.candidates.correct(guess.candidate_id, "Contoso", Actor.HUMAN, memory_id=seen)
    assert person.all_claims() == [] and person.candidates.pending() == [guess]
