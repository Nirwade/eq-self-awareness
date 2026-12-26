"""Deleting the sources of a claim or an activity one after another (the open defect after T-S2-14).

Written from the intended rule, by an author who does not change src/ (D-097):
when a memory is deleted, a claim or activity rests only on it if it used that memory and has no other LIVE source
(a conversation turn, or a memory not deleted). The rest of the policy stays: kept and reported unless
`forget_claims`; a turn counts even when its text is erased; a claim with a live source is never forgotten; only the
deletion that removes the last source, asked with `forget_claims=True`, forgets it. All data is made up."""

from __future__ import annotations

import itertools
import sqlite3
from contextlib import closing

import pytest
from test_deletion import (  # noqa: F401  (search is a fixture)
    NS,
    Clock,
    Crash,
    add,
    crash_at,
    open_search,
    search,
)

from eq_memory import migrations
from eq_memory.delete import Deletion, statement
from eq_memory.model import Actor, DeleteReason, JournalState, Status, TurnRole
from eq_memory.turns import TurnLog
from eq_person import ClaimStatus, PersonModel
from eq_person import SourceType as Source
from eq_person.activities import Activities, Reading

WHY = DeleteReason.USER_REQUESTED
CLAIM = "quillfeather marmot lanterns"
CLAIM_WORDS = (b"quillfeather", b"marmot lanterns")
NAME, ITEM = "quetzalcoatl ledger reconciliation", "axolotl invoice sorting"
ACTIVITY_WORDS = (b"quetzalcoatl", b"axolotl")


def memory(search, n: int = 0) -> str:  # noqa: F811
    """A source memory whose own text says nothing the claim or activity says."""
    return add(search, f"an ordinary made up note number {search.store.count() + n}").memory_id


def delete(search, memory_id, forget=True, **kwargs):  # noqa: F811
    return Deletion(search, **kwargs).delete(memory_id, Actor.HUMAN, WHY, forget_claims=forget)


def database_files(search):  # noqa: F811
    return [search.store.path, *migrations.list_backups(search.store.path)]


def holding(search, words) -> list[str]:  # noqa: F811
    return [f"{p.name}: {w.decode()}" for p in database_files(search) for w in words if w in p.read_bytes()]


def assert_in_live_and_backups(search, words) -> None:  # noqa: F811
    """Positive control: a later "not there" means something only if it was there."""
    assert len(database_files(search)) > 1
    for path in database_files(search):
        assert all(w in path.read_bytes() for w in words), path.name


class World:
    def __init__(self, search) -> None:  # noqa: F811
        self.search = search
        self.clock = Clock()
        self.turns = TurnLog(search.store, self.clock)

    def person(self) -> PersonModel:
        return PersonModel(self.search.store, self.clock)

    def turn(self) -> str:
        return self.turns.add_turn("conv-1", TurnRole.USER, "an ordinary made up remark").turn_id

    def claim(self, memory_ids=(), turn_id=None, key="hobby", value=CLAIM) -> str:
        for ref in [{"memory_id": m} for m in memory_ids] + ([{"turn_id": turn_id}] if turn_id else []):
            self.clock.now += 1000
            claim = self.person().observe(key, value, Source.USER_STATED, **ref)
        return claim.claim_id

    def activities(self, reading=None) -> Activities:
        class Said:
            def read(self, _text):
                return reading

            def same(self, *_args):
                return True

        return Activities(self.search.store, self.search.embedder, Said(), self.clock)

    def activity(self, memory_ids=(), turn_id=None, name=NAME, item=ITEM) -> str:
        reading = Reading(True, name, progress="progress", remaining=(item,))
        found = set()
        for ref in [{"memory_id": m} for m in memory_ids] + ([{"turn_id": turn_id}] if turn_id else []):
            self.clock.now += 1000
            found.add(self.activities(reading).mention("x", **ref).context.activity.activity_id)
        (activity_id,) = found  # the set-up itself: every mention joined the one activity
        return activity_id


@pytest.fixture
def world(search):  # noqa: F811
    return World(search)


KINDS = ["claim", "activity"]


class Item:
    """The same questions asked of a claim and of an activity."""

    def __init__(self, world: World, kind: str, memory_ids=(), turn_id=None) -> None:
        self.world, self.kind = world, kind
        self.words = CLAIM_WORDS if kind == "claim" else ACTIVITY_WORDS
        self.id = (world.claim if kind == "claim" else world.activity)(memory_ids, turn_id)

    def forgotten(self) -> bool:
        if self.kind == "claim":
            claim = self.world.person().get(self.id)
            if claim.value != "forgotten":
                return False
            assert (claim.key, claim.context) == ("forgotten", "") and claim.status is not ClaimStatus.ACTIVE
            return True
        row = self.world.search.store.connection.execute(
            "SELECT forgotten_at FROM activities WHERE activity_id = ?", (self.id,)).fetchone()
        return row[0] is not None

    def listed(self, result) -> tuple:
        return result.claims_resting_only_on_it if self.kind == "claim" else result.activities_resting_only_on_it

    def check_report(self, result, *, last: bool, forget: bool) -> None:
        assert self.listed(result) == ((self.id,) if last else ()), (self.kind, last, forget)
        if self.kind == "claim":
            assert result.forgotten_claims == ((self.id,) if last and forget else ())
        said = statement(result)
        kept = "fact(s) learned only from it" if self.kind == "claim" else "activity record(s)"
        assert (kept in said) == (last and not forget), said


# --- two and three sources, every order, every mix of choices --------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
@pytest.mark.parametrize("flags", list(itertools.product([True, False], repeat=2)), ids=lambda f: f"{f[0]}-{f[1]}")
def test_two_sources_deleted_one_after_the_other(search, world, kind, order, flags):  # noqa: F811
    sources = [memory(search), memory(search)]
    item = Item(world, kind, sources)
    migrations.make_backup(search.store.path)
    assert_in_live_and_backups(search, item.words)

    first = delete(search, sources[order[0]], flags[0])
    item.check_report(first, last=False, forget=flags[0])
    assert not item.forgotten()  # one source is still alive
    assert_in_live_and_backups(search, item.words)

    second = delete(search, sources[order[1]], flags[1])
    item.check_report(second, last=True, forget=flags[1])
    assert second.state is JournalState.DONE
    assert item.forgotten() == flags[1]
    if flags[1]:
        assert holding(search, item.words) == []
    else:
        assert_in_live_and_backups(search, item.words)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("order", list(itertools.permutations(range(3))), ids=lambda o: "".join(map(str, o)))
def test_three_sources_in_every_order(search, world, kind, order):  # noqa: F811
    sources = [memory(search) for _ in range(3)]
    item = Item(world, kind, sources)
    migrations.make_backup(search.store.path)
    for position, index in enumerate(order):
        result = delete(search, sources[index])
        item.check_report(result, last=position == 2, forget=True)
        assert item.forgotten() == (position == 2)
    assert result.state is JournalState.DONE
    assert holding(search, item.words) == []


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("flags", list(itertools.product([True, False], repeat=3)),
                         ids=lambda f: "".join("F" if x else "k" for x in f))
def test_three_sources_only_the_last_choice_counts(search, world, kind, flags):  # noqa: F811
    sources = [memory(search) for _ in range(3)]
    item = Item(world, kind, sources)
    for position, (source, forget) in enumerate(zip(sources, flags, strict=True)):
        item.check_report(delete(search, source, forget), last=position == 2, forget=forget)
    assert item.forgotten() == flags[-1]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("how", ["search", "service"])
def test_a_source_deleted_by_another_route_is_not_alive(search, world, kind, how):  # noqa: F811
    first, second = memory(search), memory(search)
    item = Item(world, kind, [first, second])
    owner = search if how == "search" else search.memory  # purge_expired goes through search.delete
    owner.delete(first, Actor.HUMAN, WHY)
    item.check_report(delete(search, second), last=True, forget=True)
    assert item.forgotten()


@pytest.mark.parametrize("kind", KINDS)
def test_an_archived_memory_is_still_a_live_source(search, world, kind):  # noqa: F811
    first, second = memory(search), memory(search)
    item = Item(world, kind, [first, second])
    search.memory.archive(second, Actor.HUMAN, "moved past")
    item.check_report(delete(search, first), last=False, forget=True)
    assert not item.forgotten()


# --- a source that stays ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_one_live_memory_left_keeps_it(search, world, kind):  # noqa: F811
    sources = [memory(search) for _ in range(3)]
    item = Item(world, kind, sources)
    migrations.make_backup(search.store.path)
    for source in sources[:2]:
        item.check_report(delete(search, source), last=False, forget=True)
    assert not item.forgotten() and search.store.get(sources[2]).status is Status.ACTIVE
    assert_in_live_and_backups(search, item.words)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("erased", [False, True])
@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_a_turn_keeps_it_even_when_its_text_is_erased(search, world, kind, erased, order):  # noqa: F811
    sources, turn = [memory(search), memory(search)], world.turn()
    item = Item(world, kind, sources, turn)
    if erased:
        world.turns.erase_turn(turn)
    for index in order:
        item.check_report(delete(search, sources[index]), last=False, forget=True)
    assert not item.forgotten()
    assert all(w in search.store.path.read_bytes() for w in item.words)


@pytest.mark.parametrize("kind", KINDS)
def test_only_the_item_that_lost_its_last_source_is_touched(search, world, kind):  # noqa: F811
    first, second, other = memory(search), memory(search), memory(search)
    item = Item(world, kind, [first, second])
    if kind == "claim":
        bystander = world.claim([second, other], key="skill", value="persimmon kite mending")
        kept = lambda: world.person().get(bystander).value == "persimmon kite mending"
    else:
        bystander = world.activity([second, other], name="persimmon orchard pruning", item="ladder")
        kept = lambda: world.activities().get(bystander).name == "persimmon orchard pruning"
    delete(search, first)
    item.check_report(delete(search, second), last=True, forget=True)
    assert item.forgotten() and kept()
    assert b"persimmon" in search.store.path.read_bytes()


@pytest.mark.parametrize("ending", ["replaced", "retracted"])
def test_a_closed_claim_loses_its_words_with_its_last_source(search, world, ending):  # noqa: F811
    first, second = memory(search), memory(search)
    old = world.claim([first, second], key="employer")
    if ending == "replaced":
        world.claim([memory(search)], key="employer", value="Marigold Foundry")
    else:
        world.person().retract(old, Actor.HUMAN)
    delete(search, first)
    result = delete(search, second)
    assert result.forgotten_claims == (old,)
    assert world.person().get(old).value == "forgotten"
    assert holding(search, CLAIM_WORDS) == []


def test_a_confirmed_guess_goes_with_the_last_of_the_guess_and_the_answer(search, world):  # noqa: F811
    seen, answer = memory(search), memory(search)
    person = world.person()
    person.observe("employer", CLAIM, Source.AI_INFERRED, memory_id=seen)
    (guess,) = person.candidates.pending()
    claim = person.candidates.confirm(guess.candidate_id, Actor.HUMAN, memory_id=answer)
    delete(search, seen)
    assert world.person().get(claim.claim_id).value == CLAIM
    assert delete(search, answer).forgotten_claims == (claim.claim_id,)
    assert holding(search, CLAIM_WORDS) == []


# --- open questions ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("order", ["activity sources first", "question source first"])
def test_an_open_question_and_an_activity_with_two_sources(search, world, order):  # noqa: F811
    first, second, asked_by = memory(search), memory(search), memory(search)
    activity = Item(world, "activity", [first, second])
    model = world.activities(Reading(True, NAME, done=("pangolin receipt merge",)))
    model.reader.same = lambda *_: False  # the model disagrees, so the person is asked
    asked = model.mention("x", memory_id=asked_by)
    assert asked.kind == "ask"
    migrations.make_backup(search.store.path)
    assert_in_live_and_backups(search, (b"pangolin",))
    sequence = [first, second, asked_by] if order == "activity sources first" else [asked_by, first, second]
    for source in sequence:
        delete(search, source)
    assert activity.forgotten()
    assert holding(search, (*ACTIVITY_WORDS, b"pangolin")) == []


def test_a_question_answered_later_adds_a_source_that_can_be_the_last(search, world):  # noqa: F811
    first, later = memory(search), memory(search)
    item = Item(world, "activity", [first])
    model = world.activities(Reading(True, NAME, done=("pangolin receipt merge",)))
    model.reader.same = lambda *_: False
    model.resolve(model.mention("x", memory_id=later).mention_id, item.id)
    item.check_report(delete(search, first), last=False, forget=True)
    item.check_report(delete(search, later), last=True, forget=True)
    assert item.forgotten()
    assert holding(search, (*ACTIVITY_WORDS, b"pangolin")) == []


# --- restoring an older backup ----------------------------------------------------------------------------------------


def restore_and_open(tmp_path, search, backup):  # noqa: F811
    path = search.store.path
    search.close()
    migrations.restore(path, backup, namespace=str(NS))
    return open_search(tmp_path)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("taken", ["before any deletion", "between the two deletions"])
@pytest.mark.parametrize("forget", [True, False])
def test_an_older_backup_restored_does_not_bring_the_words_back(tmp_path, search, kind, taken, forget):  # noqa: F811
    world = World(search)
    first, second = memory(search), memory(search)
    item = Item(world, kind, [first, second])
    backup = migrations.make_backup(search.store.path)
    delete(search, first, forget)
    if taken == "between the two deletions":
        backup = migrations.make_backup(search.store.path)
    delete(search, second, forget)
    again = restore_and_open(tmp_path, search, backup)
    try:
        item.world = World(again)
        assert all(again.store.get(m).status is Status.DELETED for m in (first, second))
        assert item.forgotten() == forget
        found = holding(again, item.words)
        assert (found == []) if forget else (again.store.path.read_bytes().count(item.words[0]) > 0), found
    finally:
        again.close()


# --- a stop partway ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", ["database", "vector_index", "backups"])
@pytest.mark.parametrize("which", [0, 1], ids=["stop in the first", "stop in the last"])
def test_a_stop_after_a_step_is_finished_at_the_next_start(tmp_path, search, monkeypatch, kind, step, which):  # noqa: F811
    world = World(search)
    sources = [memory(search), memory(search)]
    item = Item(world, kind, sources)
    migrations.make_backup(search.store.path)
    if which == 1:
        delete(search, sources[0])
    with monkeypatch.context() as patch:
        if step == "database":  # as if the program died before the backups were wiped
            patch.setattr(migrations, "reconcile_backups", lambda path: None)
        with pytest.raises(Crash):
            delete(search, sources[which], after_step=crash_at(step))
    search.close()
    again = open_search(tmp_path)
    try:
        item.world = World(again)
        assert again.store.journal_open() == []
        if which == 0:
            assert not item.forgotten()
            delete(again, sources[1])
        assert item.forgotten()
        assert holding(again, item.words) == []
    finally:
        again.close()


@pytest.mark.parametrize("kind", KINDS)
def test_a_stop_inside_the_last_database_step_changes_nothing_and_a_retry_finishes(search, world, monkeypatch, kind):  # noqa: F811
    first, second = memory(search), memory(search)
    item = Item(world, kind, [first, second])
    delete(search, first)

    def stop(*_args):
        raise Crash("journal")

    with monkeypatch.context() as patch:
        patch.setattr(search.store, "journal_step", stop)
        with pytest.raises(Crash):
            delete(search, second)
    assert not item.forgotten() and search.store.get(second).status is Status.ACTIVE
    assert search.store.journal_for(second) == []
    item.check_report(delete(search, second), last=True, forget=True)
    assert item.forgotten() and holding(search, item.words) == []


def test_a_backup_wiped_after_the_sequence_keeps_its_guards(search, world):  # noqa: F811
    first, second = memory(search), memory(search)
    world.claim([first, second])
    backup = migrations.make_backup(search.store.path)
    triggers = "SELECT name FROM sqlite_master WHERE type = 'trigger' ORDER BY name"
    with closing(sqlite3.connect(backup)) as db:
        before = db.execute(triggers).fetchall()
    delete(search, first)
    delete(search, second)
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute(triggers).fetchall() == before
        assert db.execute("SELECT value FROM person_claims").fetchall() == [("forgotten",)]


# --- contradicting evidence is not a source (design 08 section 9a, D-101; approved "Fix it") ---------------------------
#
# Only evidence that SUPPORTS a claim is a source of it. Contradicting evidence, from a memory or a turn, neither keeps
# a claim alive nor makes it rest on a memory. A memory that both supports and contradicts counts as supporting.


def contradict(world, *, memory_id=None, turn_id=None) -> None:
    world.clock.now += 1000
    ref = {"memory_id": memory_id} if memory_id else {"turn_id": turn_id}
    world.person().contradict("hobby", CLAIM, Source.USER_STATED, **ref)


def assert_forgotten_everywhere(search, world, claim, result) -> None:  # noqa: F811
    assert result.claims_resting_only_on_it == (claim,) and result.forgotten_claims == (claim,)
    assert result.state is JournalState.DONE
    assert world.person().get(claim).value == "forgotten"
    assert holding(search, CLAIM_WORDS) == []


def assert_untouched(search, world, claim, result) -> None:  # noqa: F811
    assert result.claims_resting_only_on_it == () and result.forgotten_claims == ()
    assert "fact(s) learned only from it" not in statement(result)
    assert world.person().get(claim).value == CLAIM
    assert all(w in search.store.path.read_bytes() for w in CLAIM_WORDS)


@pytest.mark.parametrize("against", ["memory", "turn", "erased turn"])
def test_contradicting_evidence_does_not_keep_a_claim_alive(search, world, against):  # noqa: F811
    support = memory(search)
    claim = world.claim([support])
    if against == "memory":
        contradict(world, memory_id=memory(search))
    else:
        turn = world.turn()
        contradict(world, turn_id=turn)
        if against == "erased turn":
            world.turns.erase_turn(turn)
    migrations.make_backup(search.store.path)
    assert_in_live_and_backups(search, CLAIM_WORDS)
    assert_forgotten_everywhere(search, world, claim, delete(search, support))


def test_contradicted_and_asked_to_keep_is_reported_and_kept(search, world):  # noqa: F811
    support = memory(search)
    claim = world.claim([support])
    contradict(world, memory_id=memory(search))
    result = delete(search, support, False)
    assert result.claims_resting_only_on_it == (claim,) and result.forgotten_claims == ()
    assert "fact(s) learned only from it" in statement(result)
    assert world.person().get(claim).value == CLAIM


@pytest.mark.parametrize("support", ["a live memory", "a turn", "an erased turn", "a memory deleted and kept"])
def test_deleting_a_memory_that_only_contradicts_never_lists_or_forgets(search, world, support):  # noqa: F811
    if support in ("a live memory", "a memory deleted and kept"):
        source = memory(search)
        claim = world.claim([source])
    else:
        turn = world.turn()
        claim = world.claim(turn_id=turn)
    against = memory(search)
    contradict(world, memory_id=against)
    if support == "an erased turn":
        world.turns.erase_turn(turn)
    if support == "a memory deleted and kept":
        delete(search, source, False)
    assert_untouched(search, world, claim, delete(search, against))


@pytest.mark.parametrize("order", ["support first", "contradiction first"])
def test_either_order_of_deleting_support_and_contradiction(search, world, order):  # noqa: F811
    support, against = memory(search), memory(search)
    claim = world.claim([support])
    contradict(world, memory_id=against)
    if order == "support first":
        assert_forgotten_everywhere(search, world, claim, delete(search, support))
        later = delete(search, against)
        assert later.claims_resting_only_on_it == () and later.forgotten_claims == ()
    else:
        assert_untouched(search, world, claim, delete(search, against))
        assert_forgotten_everywhere(search, world, claim, delete(search, support))


def test_two_supports_and_a_contradiction_only_the_last_support_counts(search, world):  # noqa: F811
    first, second = memory(search), memory(search)
    claim = world.claim([first, second])
    contradict(world, memory_id=memory(search))
    assert_untouched(search, world, claim, delete(search, first))
    assert_forgotten_everywhere(search, world, claim, delete(search, second))


@pytest.mark.parametrize("last", ["the mixed memory", "the other memory"])
def test_a_memory_that_supports_and_contradicts_counts_as_supporting(search, world, last):  # noqa: F811
    mixed, other = memory(search), memory(search)
    claim = world.claim([mixed, other])
    contradict(world, memory_id=mixed)
    first, second = (other, mixed) if last == "the mixed memory" else (mixed, other)
    assert_untouched(search, world, claim, delete(search, first))
    assert_forgotten_everywhere(search, world, claim, delete(search, second))


def test_a_claim_closed_by_contradiction_still_loses_its_words_with_its_support(search, world):  # noqa: F811
    support = memory(search)
    claim = world.claim([support])
    for _day in range(10):
        if world.person().get(claim).status is not ClaimStatus.ACTIVE:
            break
        world.clock.now += 86_400_000
        contradict(world, memory_id=memory(search))
    assert world.person().get(claim).status is ClaimStatus.SUPERSEDED  # the set-up itself
    assert_forgotten_everywhere(search, world, claim, delete(search, support))


def test_a_kept_memory_that_contradicts_in_the_same_words_keeps_only_its_own_copy(search, world):  # noqa: F811
    support = memory(search)
    claim = world.claim([support])
    against = add(search, f"no longer cares for {CLAIM}").memory_id
    contradict(world, memory_id=against)
    result = delete(search, support)
    assert result.forgotten_claims == (claim,) and result.state is JournalState.DONE
    assert world.person().get(claim).value == "forgotten"
    assert search.store.get(against).content == f"no longer cares for {CLAIM}"  # the person's own words stay


@pytest.mark.parametrize("taken", ["before the contradiction", "before the deletion"])
def test_an_older_backup_restored_keeps_a_contradicted_claim_forgotten(tmp_path, search, taken):  # noqa: F811
    world = World(search)
    support, against = memory(search), memory(search)
    claim = world.claim([support])
    backup = migrations.make_backup(search.store.path)
    contradict(world, memory_id=against)
    if taken == "before the deletion":
        backup = migrations.make_backup(search.store.path)
    delete(search, support)
    again = restore_and_open(tmp_path, search, backup)
    try:
        assert World(again).person().get(claim).value == "forgotten"
        assert holding(again, CLAIM_WORDS) == []
    finally:
        again.close()


@pytest.mark.parametrize("step", ["database", "vector_index", "backups"])
def test_a_stop_while_forgetting_a_contradicted_claim_is_finished(tmp_path, search, monkeypatch, step):  # noqa: F811
    world = World(search)
    support = memory(search)
    claim = world.claim([support])
    contradict(world, memory_id=memory(search))
    migrations.make_backup(search.store.path)
    with monkeypatch.context() as patch:
        if step == "database":
            patch.setattr(migrations, "reconcile_backups", lambda path: None)
        with pytest.raises(Crash):
            delete(search, support, after_step=crash_at(step))
    search.close()
    again = open_search(tmp_path)
    try:
        assert again.store.journal_open() == []
        assert World(again).person().get(claim).value == "forgotten"
        assert holding(again, CLAIM_WORDS) == []
    finally:
        again.close()
