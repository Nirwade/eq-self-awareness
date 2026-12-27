"""T-S2-16: recount and ended facts (design 27 sections 6, 8, 8a and 12; D-097, D-106).

Written from the acceptance criteria before any implementation, by `test-author-lineage`, who does not build the stage.
The implementer makes these pass without changing them. All facts are made up. These tests extend the EXP-06 deletion
harness (experiments/memory/exp06_delete/run.py): its canaries, its raw byte scan and its `Case` are used.

REQUIRED INTERFACE
==================
Migration `0015_*.sql`.

Ended facts
  - `eq_person.model.ClaimStatus.ENDED == "ended"`, `Event.ENDED == "ended"` (a claim_history row when a claim closes
    as ended). `Claim.ends_at: int | None`; column `person_claims.ends_at`.
  - `PersonModel.end(key, value, source, *, turn_id=None, memory_id=None, context="", ends_at=None, at=None) -> Claim`
    "This was true and stops." With source USER_STATED: if ends_at is None or not after the clock, the claim is ENDED
    at once (ends_at = ends_at, or the clock); if ends_at is later, it stays ACTIVE with that ends_at. With OBSERVED or
    AI_INFERRED it is only evidence against, exactly as `contradict` is today: never ENDED, no ends_at.
    No active claim: NotFound. One transaction.
  - `active_claims()` hides a claim whose ends_at <= the injected clock (or `now`). The next person-model write closes
    it (status ENDED). An ended claim keeps key and value, stays in `all_claims`, frees its one-value slot and does not
    change again. Only the injected clock is used.

Recount
  - Table `no_longer_counts(evidence_id, at)` (a `reason` code column is allowed): claim_evidence rows whose source is
    erased, by id. A source is erased when its memory is deleted, or its turn's text was erased by the person
    (`erase_turn`, `delete_conversation`). Retention expiry and redaction do NOT erase a source.
  - Counting (alpha, beta, one count per source type per day, days used for pattern questions and layers) skips the
    listed rows and takes the list as what to skip. `claim.alpha` is up to date as soon as the erasing call returns,
    in the live file and in a restored backup, and databases from before 0015 are recounted on upgrade.

Trust status (D-106), module `eq_memory.trust`
  - `status(store, node) -> object` with `.status` (str or StrEnum: "independently_confirmed", "verified", "derived",
    "unverified") and `.active_support` (bool). node = ("memory", id) or ("claim", id). Worked out at each call.
  - `gone(store) -> set of nodes` erased sources and items, including every deleted memory. `status` calls it as
    `trust.gone(...)` so that a test can disable it. A deleted memory is no source and no path goes through it.
  - D-108: a message whose text the person erased is still a traceable source for what survives it, so it does not
    make anything unverified. Its support is still listed and not counted (see Recount).
  - A switched-off link is still followed for `status`; `active_support` is False for a derived item whose links to
    its sources are all off, True when at least one is on.
  - Claim reads (`get`, `active_claims`, `all_claims`) return claims with `.trust` (the status string).
    `MemorySearch.search` hits have `.trust` and `.active_support`.
  - `ChatApp.chat`: each entry of "facts" has "trust"; in the system prompt the line holding an unverified fact also
    says "not sure" (and no other fact line does).

Links
  - `MemoryService.switch_evidence(belief_id, evidence_id, active: bool, actor) -> MemoryRecord`: switches a support
    link off or on and recounts the belief (an off link adds nothing to support_count or confidence_band).
  - Table `evidence_link_history(history_id, belief_id, evidence_id, role, active, at)`: append-only (no UPDATE,
    DELETE or replacing INSERT, enforced by the database), ids and codes only. It holds every state (role, active) a
    link has had, the first one and links older than 0015 included, ordered by history_id. Wiped copies (backups,
    restored files) record the switching-off too.
  - `lineage.column_status` knows the new tables and columns ("no_content").
"""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest
from test_lineage import (
    EXP06,
    NOW,
    ROOT,
    WHY,
    Old,
    World,
    old_record,
    raw_hits,
    scan,
    words,
)

from eq_layer.llm import LlmResult
from eq_memory import lineage, migrations, sqlite_store
from eq_memory.delete import Deletion
from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    ConfidenceBand,
    EvidenceRole,
    Kind,
    Namespace,
    SourceType,
    Status,
    TurnRole,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_memory.turns import TurnLog
from eq_person import PersonModel
from eq_person import SourceType as Evidence
from eq_person import repo as person_repo
from eq_person.model import ClaimStatus, may_ask_about_pattern
from eq_ui.app import ChatApp

AUTHOR = "test-author-lineage"  # D-097: the deletion tests' author did not build the stage
DAY = 86_400_000


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data")
    yield w
    w.close()


class Crash(Exception):
    pass


def crash(*_args, **_kwargs):
    raise Crash


def next_day(w: World, days: int = 1) -> None:
    w.clock[0] += days * DAY


def said(w: World, text: str = "a made-up remark", conv: str = "conv-1") -> tuple:
    w.clock[0] += 1000
    return ("turn", w.turns.add_turn(conv, TurnRole.USER, text).turn_id)


def claim_of(w: World, node: tuple):
    return w.person.get(node[1])


def trust_of(w: World, node: tuple) -> str:
    from eq_memory import trust

    return str(trust.status(w.store, node).status)


def support_of(w: World, node: tuple) -> bool:
    from eq_memory import trust

    return trust.status(w.store, node).active_support


def listed(db) -> set[int]:
    return {r[0] for r in db.execute("SELECT evidence_id FROM no_longer_counts")}


def evidence_ids(db, claim: tuple, source: tuple) -> set[int]:
    column = "turn_id" if source[0] == "turn" else "memory_id"
    return {r[0] for r in db.execute(
        f"SELECT evidence_id FROM claim_evidence WHERE claim_id = ? AND {column} = ?", (claim[1], source[1]))}


def erase(w: World, source: tuple, how: str) -> None:
    w.clock[0] += 1000
    if how == "delete memory":
        w.delete(source)
    elif how == "erase turn":
        w.turns.erase_turn(source[1])
    else:  # the whole conversation of that turn
        w.turns.delete_conversation(w.turns.get(source[1]).conv_id)


HOWS = ["delete memory", "erase turn", "delete conversation"]


def two_sources(w: World, how: str, word: str) -> tuple:
    """A claim said on two days, each from its own source of the kind `how` removes. alpha is 3."""
    made = []
    for conv in ("conv-a", "conv-b"):
        next_day(w)
        source = said(w, f"I keep {word}", conv)
        if how == "delete memory":
            source = w.memory(f"keeps {word} {conv}", source)
        made.append(source)
    first = w.claim("hobby", word, made[0])
    next_day(w)
    assert w.claim("hobby", word, made[1]) == first
    return first, made[0], made[1]


def check_recounted(w: World, claim: tuple, erased: tuple, kept: tuple) -> None:
    assert claim_of(w, claim).alpha == 2.0
    out = listed(w.db)
    assert evidence_ids(w.db, claim, erased) <= out and not evidence_ids(w.db, claim, kept) & out


# --- recount ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", HOWS)
def test_erased_support_is_listed_by_id_and_no_longer_counted(world, how):
    word = words(1)[0]
    claim, first, second = two_sources(world, how, word)
    migrations.make_backup(world.path)
    hits = raw_hits(world.data, [word])  # positive control: the planted fact is there, live and in the backup
    assert any("backups/" in h for h in hits) and any("backups/" not in h for h in hits)
    assert claim_of(world, claim).alpha == 3.0 and listed(world.db) == set()
    assert evidence_ids(world.db, claim, first)
    erase(world, first, how)
    check_recounted(world, claim, first, second)
    assert claim_of(world, claim).value == word and claim_of(world, claim).status is ClaimStatus.ACTIVE
    assert len(world.person.evidence(claim[1])) == 2  # evidence rows are never removed
    world.restart()
    check_recounted(world, claim, first, second)


@pytest.mark.parametrize("how", HOWS)
def test_the_recount_check_fails_when_the_list_is_disabled(world, how):
    claim, first, second = two_sources(world, how, words(1)[0])
    world.db.execute("CREATE TRIGGER t_off BEFORE INSERT ON no_longer_counts BEGIN SELECT RAISE(IGNORE); END")
    erase(world, first, how)
    with pytest.raises(AssertionError):
        check_recounted(world, claim, first, second)


def test_the_list_holds_ids_and_codes_only(world):
    columns = {r[1] for r in world.db.execute("PRAGMA table_info(no_longer_counts)")}
    assert {"evidence_id", "at"} <= columns <= {"evidence_id", "at", "reason"}
    word = words(1)[0]
    _claim, first, _second = two_sources(world, "erase turn", word)
    erase(world, first, "erase turn")
    rows = world.db.execute("SELECT * FROM no_longer_counts").fetchall()
    assert rows and word not in " ".join(str(v) for row in rows for v in row)


@pytest.mark.parametrize("removal", ["expire", "redact"])
def test_a_message_that_expired_or_was_redacted_still_counts(world, removal):
    claim, first, _second = two_sources(world, "erase turn", words(1)[0])
    if removal == "expire":
        assert world.turns.run_expiry(world.clock[0] + 400 * DAY) == 2
    else:
        world.turns.redact(first[1], "[removed]")
    assert claim_of(world, claim).alpha == 3.0 and listed(world.db) == set()
    assert trust_of(world, claim) == "independently_confirmed"


def test_another_live_source_of_the_same_day_still_counts(world):
    first, second = said(world), said(world)
    claim = world.claim("hobby", "kite flying", first)
    world.claim("hobby", "kite flying", second)
    assert claim_of(world, claim).alpha == 2.0
    erase(world, first, "erase turn")
    assert claim_of(world, claim).alpha == 2.0
    erase(world, second, "erase turn")
    assert claim_of(world, claim).alpha == 1.0


def test_saying_it_again_the_same_day_counts_after_an_erasure(world):
    first = said(world)
    claim = world.claim("hobby", "kite flying", first)
    erase(world, first, "erase turn")
    assert claim_of(world, claim).alpha == 1.0
    assert world.claim("hobby", "kite flying", said(world)) == claim
    assert claim_of(world, claim).alpha == 2.0


def three_days(w: World) -> tuple:
    claim, sources = None, []
    for _day in range(3):
        next_day(w)
        sources.append(said(w, conv=f"conv-{_day}"))
        claim = w.claim("hobby", "kite flying", sources[-1])
    return claim, sources


def test_an_erased_day_is_not_counted_towards_a_pattern_question_or_a_layer(world):
    claim, sources = three_days(world)
    days = person_repo.support_days(world.db, claim[1])  # control: three days are enough to ask
    assert may_ask_about_pattern(claim_of(world, claim).confidence, days)
    erase(world, sources[0], "erase turn")
    assert world.person.pattern_question() is None
    assert world.person.confirm(claim[1], Actor.HUMAN).layer == "current"


def test_an_erased_source_of_a_waiting_guess_is_not_counted_when_confirmed(world):
    guess_from, answer = said(world, "seen at Northwind", "conv-g"), None
    assert world.person.observe("employer", "Northwind", Evidence.OBSERVED, turn_id=guess_from[1]) is None
    erase(world, guess_from, "erase turn")
    next_day(world)
    answer = said(world, "yes", "conv-h")
    candidate = world.person.candidates.pending()[0]
    claim = world.person.candidates.confirm(candidate.candidate_id, Actor.HUMAN, turn_id=answer[1])
    assert claim.alpha == 2.0


# --- losing a source erases nothing -----------------------------------------------------------------------------------


@pytest.mark.parametrize("how", HOWS)
def test_losing_a_source_erases_nothing_by_itself(world, how):
    word = words(1)[0]
    source = said(world, f"I keep {word}")
    if how == "delete memory":
        source = world.memory(f"keeps {word}", source)
    belief = world.memory(f"probably likes {word}", by=SourceType.AI_INFERENCE)
    if how == "delete memory":
        world.supports(belief, source)
    else:
        belief = world.memory(f"keeps a {word} notebook", source)
    claim = world.claim("hobby", word, source)
    erase(world, source, how)
    assert world.store.get(belief[1]).status is not Status.DELETED and word in world.store.get(belief[1]).content
    assert claim_of(world, claim).value == word and claim_of(world, claim).status is ClaimStatus.ACTIVE
    assert claim_of(world, claim).alpha == 1.0
    expected = "unverified" if how == "delete memory" else "verified"  # D-108
    assert claim_of(world, claim).trust == expected and trust_of(world, belief) == expected


def test_the_persons_confirmation_is_what_erases(world):
    """The same deletion with the person's yes (`forget_claims`) does take the words: the control for the test above."""
    word = words(1)[0]
    memory = world.memory(f"keeps {word}", said(world, "a made-up remark"))
    claim = world.claim("hobby", word, memory)
    migrations.make_backup(world.path)
    result = world.delete(memory, forget_claims=True)
    assert result.forgotten_claims == (claim[1],)
    assert claim_of(world, claim).value == "forgotten" and raw_hits(world.data, [word]) == []


# --- trust status -----------------------------------------------------------------------------------------------------


def test_one_message_of_its_own_is_verified_and_two_are_independently_confirmed(world):
    first, second = said(world, conv="conv-a"), said(world, conv="conv-b")
    claim = world.claim("hobby", "kite flying", first)
    memory = world.memory("flies kites", first)
    assert trust_of(world, claim) == trust_of(world, memory) == "verified"
    world.claim("hobby", "kite flying", first)
    world.memory("flies kites", first)
    assert trust_of(world, claim) == trust_of(world, memory) == "verified"  # the same message is one source
    world.claim("hobby", "kite flying", second)
    assert world.memory("flies kites", second) == memory
    assert trust_of(world, claim) == trust_of(world, memory) == "independently_confirmed"
    for turn in (first, second):  # D-108: the words are gone, the two sources are still traceable
        erase(world, turn, "erase turn")
        assert trust_of(world, claim) == trust_of(world, memory) == "independently_confirmed"
    assert claim_of(world, claim).alpha == 1.0  # and none of it is counted


def test_a_message_and_a_memory_of_that_message_are_one_source(world):
    turn = said(world)
    claim = world.claim("hobby", "kite flying", turn)
    world.claim("hobby", "kite flying", world.memory("flies kites", turn))
    assert trust_of(world, claim) == "verified"


def test_what_is_reached_only_through_another_item_is_derived(world):
    turn = said(world)
    memory = world.memory("flies kites", turn)
    belief = world.memory("likes windy days", by=SourceType.AI_INFERENCE)
    world.supports(belief, memory)
    further = world.memory("may like the coast", by=SourceType.AI_INFERENCE)
    world.supports(further, belief)
    claim = world.claim("hobby", "kite flying", memory)
    assert trust_of(world, memory) == "verified"
    assert {trust_of(world, n) for n in (belief, further, claim)} == {"derived"}
    assert all(support_of(world, n) for n in (belief, further))
    erase(world, turn, "erase turn")
    assert trust_of(world, memory) == "verified"
    assert {trust_of(world, n) for n in (belief, further, claim)} == {"derived"}
    erase(world, memory, "delete memory")
    assert {trust_of(world, n) for n in (belief, further, claim)} == {"unverified"}


def test_deleting_the_item_in_the_middle_leaves_what_stands_on_it_unverified(world):
    memory = world.memory("flies kites", said(world))
    middle = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    top = world.memory("may like the coast", by=SourceType.AI_INFERENCE)
    world.supports(middle, memory)
    world.supports(top, middle)
    assert trust_of(world, top) == "derived"
    erase(world, middle, "delete memory")
    assert trust_of(world, top) == "unverified" and trust_of(world, memory) == "verified"


@pytest.mark.parametrize("by", [SourceType.AI_INFERENCE, SourceType.DOCUMENT])
def test_no_known_origin_or_a_missing_one_is_unverified(world, by):
    assert trust_of(world, world.memory("seems patient", by=by)) == "unverified"
    missing = world.memory("seems tidy", ("turn", "turn_never_saved"), by=by)
    assert trust_of(world, missing) == "unverified"


def test_contradicting_evidence_is_not_a_source(world):
    first, second = said(world, conv="conv-a"), said(world, conv="conv-b")
    source = world.memory("flies kites", first)
    claim = world.claim("hobby", "kite flying", source)
    world.person.contradict("hobby", "kite flying", Evidence.USER_STATED, turn_id=second[1])
    assert trust_of(world, claim) == "derived"
    erase(world, source, "delete memory")
    assert trust_of(world, claim) == "unverified"


def test_inputs_needed_together_are_one_support(world):
    turns = said(world), said(world)
    first, second = world.memory("cuts wood", turns[0]), world.memory("owns clamps", turns[1])
    belief = world.memory("builds frames", by=SourceType.AI_INFERENCE)
    lineage.record(world.store, belief, [[first, second]], method="inferred", maker="test", maker_version="1", at=NOW)
    assert trust_of(world, belief) == "derived"
    erase(world, turns[0], "erase turn")
    assert trust_of(world, belief) == "derived"  # D-108
    erase(world, first, "delete memory")
    assert trust_of(world, belief) == "unverified"


@pytest.mark.parametrize("how", ["delete memory", "erase turn"])
def test_two_items_that_only_support_each_other_are_kept_and_unverified(world, how):
    word = words(1)[0]
    turn = said(world, f"I keep {word}")
    root = world.memory(f"keeps {word}", turn)
    one = world.memory(f"one view of {word}", by=SourceType.AI_INFERENCE)
    two = world.memory(f"another view of {word}", by=SourceType.AI_INFERENCE)
    world.supports(one, root)
    world.supports(two, one)
    world.supports(one, two)
    assert trust_of(world, one) == trust_of(world, two) == "derived"
    erase(world, root if how == "delete memory" else turn, how)
    expected = "unverified" if how == "delete memory" else "derived"  # D-108: the root still traces to its message
    for node in (one, two):
        assert trust_of(world, node) == expected
        assert world.store.get(node[1]).status is not Status.DELETED and word in world.store.get(node[1]).content
    world.restart()
    assert trust_of(world, one) == trust_of(world, two) == expected


@pytest.mark.parametrize("by", [SourceType.USER, SourceType.AI_INFERENCE])
def test_the_persons_edit_keeps_the_memory_verified_after_the_old_message_is_erased(world, by):
    turn = said(world)
    memory = world.memory("flies kites", turn, by=by)
    claim = world.claim("hobby", "kite flying", memory)
    world.search.update_content(memory[1], "flies big kites", Actor.HUMAN, "edited")
    assert trust_of(world, memory) in ("verified", "independently_confirmed")
    backup = migrations.make_backup(world.path)
    erase(world, turn, "erase turn")
    assert trust_of(world, memory) == "verified" and trust_of(world, claim) == "derived"
    world.restart()
    assert trust_of(world, memory) == "verified"
    world.restore(backup)
    assert trust_of(world, memory) == "verified"


@pytest.mark.parametrize("actor", [Actor.HUMAN, Actor.SYSTEM, Actor.LLM])
def test_an_edit_that_is_not_the_persons_is_no_statement_of_theirs(world, actor):
    source = world.memory("owns a reel", said(world))
    memory = world.memory("flies kites", by=SourceType.AI_INFERENCE)
    world.supports(memory, source)
    world.search.update_content(memory[1], "flies big kites", actor, "edited")
    erase(world, source, "delete memory")
    if actor is Actor.HUMAN:  # control: the person's own edit is a source that outlives the other one
        assert trust_of(world, memory) == "verified"
    else:
        assert trust_of(world, memory) == "unverified"


def test_the_unverified_check_fails_when_it_is_disabled(world, monkeypatch):
    from eq_memory import trust

    source = world.memory("flies kites", said(world))
    belief = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    world.supports(belief, source)
    erase(world, source, "delete memory")
    assert trust_of(world, belief) == "unverified" and source in trust.gone(world.store)
    monkeypatch.setattr(trust, "gone", lambda store: set())
    assert trust_of(world, belief) != "unverified"


def test_status_is_worked_out_when_read_not_stored(world):
    for table in ("memories", "person_claims"):
        columns = {r[1] for r in world.db.execute(f"PRAGMA table_info({table})")}
        assert not columns & {"trust", "trust_status"}
    source = world.memory("flies kites", said(world))
    belief = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    world.supports(belief, source)
    assert trust_of(world, belief) == "derived"
    with closing(sqlite3.connect(world.path, isolation_level=None)) as other:  # deleted by another connection
        other.execute("UPDATE memories SET status = 'deleted', deleted_at = 1 WHERE memory_id = ?", (source[1],))
    assert trust_of(world, belief) == "unverified"


# --- switched-off links -----------------------------------------------------------------------------------------------


def switch(w: World, belief: tuple, evidence: tuple, on: bool):
    w.clock[0] += 1000
    return w.search.memory.switch_evidence(belief[1], evidence[1], on, Actor.HUMAN)


def test_a_switched_off_link_adds_nothing_and_erases_nothing(world):
    source = world.memory("flies kites", said(world))
    belief = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    world.supports(belief, source)
    on = world.store.get(belief[1])
    assert on.support_count == 1 and on.confidence_band is not ConfidenceBand.UNKNOWN  # control
    assert trust_of(world, belief) == "derived" and support_of(world, belief)
    off = switch(world, belief, source, False)
    assert (off.support_count, off.confidence_band) == (0, ConfidenceBand.UNKNOWN)
    assert off.status is not Status.DELETED and off.content == "likes wind"
    assert trust_of(world, belief) == "derived" and not support_of(world, belief)
    world.restart()
    assert world.store.get(belief[1]).support_count == 0 and not support_of(world, belief)
    assert switch(world, belief, source, True).support_count == 1 and support_of(world, belief)


def test_an_item_with_its_own_message_stays_verified_when_a_link_is_off(world):
    source = world.memory("flies kites", said(world))
    belief = world.memory("likes wind", said(world))
    world.supports(belief, source)
    switch(world, belief, source, False)
    assert trust_of(world, belief) == "verified"


def test_off_and_then_the_origin_erased_is_unverified(world):
    turn = said(world)
    source = world.memory("flies kites", turn)
    belief = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    world.supports(belief, source)
    switch(world, belief, source, False)
    erase(world, turn, "erase turn")
    assert trust_of(world, belief) == "derived"  # D-108
    erase(world, source, "delete memory")
    assert trust_of(world, belief) == "unverified"
    assert world.store.get(belief[1]).status is not Status.DELETED


# --- link history -----------------------------------------------------------------------------------------------------


def history(db, belief: tuple, evidence: tuple) -> list[tuple]:
    """The states the link has had, repeats collapsed."""
    states: list[tuple] = []
    for role, active in db.execute("SELECT role, active FROM evidence_link_history WHERE belief_id = ? "
                                   "AND evidence_id = ? ORDER BY history_id", (belief[1], evidence[1])):
        if not states or states[-1] != (role, int(active)):
            states.append((role, int(active)))
    return states


def current(db, belief: tuple, evidence: tuple) -> tuple:
    role, active = db.execute("SELECT role, active FROM evidence_links WHERE belief_id = ? AND evidence_id = ?",
                              (belief[1], evidence[1])).fetchone()
    return role, int(active)


def linked_pair(w: World) -> tuple:
    evidence = w.memory("flies kites", said(w))
    belief = w.memory("likes wind", by=SourceType.AI_INFERENCE)
    w.supports(belief, evidence)
    return belief, evidence


def changes(w: World, belief: tuple, evidence: tuple) -> list[tuple]:
    w.supports(belief, evidence, EvidenceRole.CONTRADICTS)
    switch(w, belief, evidence, False)
    switch(w, belief, evidence, True)
    w.supports(belief, evidence)
    w.delete(evidence)
    return [("supports", 1), ("contradicts", 1), ("contradicts", 0), ("contradicts", 1), ("supports", 1),
            ("supports", 0)]


def test_every_change_of_role_or_active_flag_is_kept(world):
    belief, evidence = linked_pair(world)
    assert history(world.db, belief, evidence) == [("supports", 1)]
    want = changes(world, belief, evidence)
    assert history(world.db, belief, evidence) == want
    world.restart()
    assert history(world.db, belief, evidence) == want


def test_the_history_check_fails_when_it_is_disabled(world):
    world.db.execute("CREATE TRIGGER t_off BEFORE INSERT ON evidence_link_history BEGIN SELECT RAISE(IGNORE); END")
    belief, evidence = linked_pair(world)
    want = changes(world, belief, evidence)
    assert history(world.db, belief, evidence) != want


@pytest.mark.parametrize("statement", [
    "UPDATE evidence_link_history SET active = 1 - active",
    "DELETE FROM evidence_link_history",
    ("INSERT OR REPLACE INTO evidence_link_history SELECT history_id, belief_id, evidence_id, 'contradicts', 0, at "
     "FROM evidence_link_history"),
])
@pytest.mark.parametrize("recursive", [True, False])
def test_the_history_is_append_only(world, statement, recursive):
    linked_pair(world)
    before = [tuple(r) for r in world.db.execute("SELECT * FROM evidence_link_history ORDER BY history_id")]
    assert before
    with closing(sqlite3.connect(world.path, isolation_level=None)) as other:
        other.execute(f"PRAGMA recursive_triggers = {int(recursive)}")
        with pytest.raises(sqlite3.DatabaseError):
            other.execute(statement)
    assert [tuple(r) for r in world.db.execute("SELECT * FROM evidence_link_history ORDER BY history_id")] == before


def test_the_history_holds_ids_and_codes_and_is_registered(world):
    columns = [r[1] for r in world.db.execute("PRAGMA table_info(evidence_link_history)")]
    assert set(columns) == {"history_id", "belief_id", "evidence_id", "role", "active", "at"}
    for column in columns:
        assert lineage.column_status("evidence_link_history", column) == "no_content"
    belief, evidence = linked_pair(world)
    changes(world, belief, evidence)
    text = " ".join(str(v) for r in world.db.execute("SELECT * FROM evidence_link_history") for v in r)
    assert "kites" not in text and "wind" not in text


def test_every_new_table_and_column_is_registered(world):
    _claim, first, _second = two_sources(world, "delete memory", words(1)[0])
    linked_pair(world)
    migrations.make_backup(world.path)
    erase(world, first, "delete memory")
    assert scan(world) == []
    assert lineage.column_status("person_claims", "ends_at") == "no_content"
    assert lineage.column_status("no_longer_counts", "evidence_id") == "no_content"


def test_a_backup_and_a_restored_copy_record_the_links_they_switch_off(world):
    belief, evidence = linked_pair(world)
    backup = migrations.make_backup(world.path)
    world.delete(evidence)
    for path in migrations.list_backups(world.path):
        with closing(sqlite3.connect(path)) as db:
            assert history(db, belief, evidence)[-1] == current(db, belief, evidence) == ("supports", 0)
    world.restore(backup)
    assert history(world.db, belief, evidence)[-1] == current(world.db, belief, evidence) == ("supports", 0)


# --- reads return the status ------------------------------------------------------------------------------------------


def test_claim_reads_and_memory_search_return_the_status(world):
    turn = said(world, conv="conv-a")
    memory = world.memory("flies kites", turn)
    belief = world.memory("likes wind", by=SourceType.AI_INFERENCE)
    world.supports(belief, memory)
    unsure = world.memory("seems patient", by=SourceType.AI_INFERENCE)
    claim = world.claim("hobby", "kite flying", turn)
    other = world.claim("pet", "a newt", memory)

    def reads(of: tuple) -> set[str]:
        lists = [world.person.active_claims(), world.person.all_claims()]
        found = [claim_of(world, of)] + [c for claims in lists for c in claims if c.claim_id == of[1]]
        assert len(found) == 3
        return {str(c.trust) for c in found}

    hits = {h.record.memory_id: h for h in world.search.search("kites", k=10, user_initiated=True)}
    assert {m[1]: str(hits[m[1]].trust) for m in (memory, belief, unsure)} == {
        memory[1]: "verified", belief[1]: "derived", unsure[1]: "unverified"}
    assert hits[belief[1]].active_support
    switch(world, belief, memory, False)
    hits = {h.record.memory_id: h for h in world.search.search("kites", k=10, user_initiated=True)}
    assert str(hits[belief[1]].trust) == "derived" and not hits[belief[1]].active_support
    assert reads(claim) == {"verified"} and reads(other) == {"derived"}
    erase(world, turn, "erase turn")
    assert reads(claim) == {"verified"} and reads(other) == {"derived"}  # D-108
    erase(world, memory, "delete memory")
    assert reads(claim) == {"verified"} and reads(other) == {"unverified"}


class FakeClient:
    def chat(self, messages, system=None):
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


def ask(data) -> tuple[dict, dict]:
    app = ChatApp(data, embedder=HashEmbedder(), client_factory=lambda s: FakeClient())
    out = app.chat({"text": "what do I fly?", "settings": {"use_memory": True, "memory_k": 5}})
    return out, {f["text"]: f for f in out["facts"]}


def chat_data(tmp_path):
    """Three facts: one with its message, one whose message the person erased, one whose only support was deleted."""
    data = tmp_path / "chat"
    search = MemorySearch.open(data, Namespace("me", "chat"), HashEmbedder(), "exact")
    log = TurnLog(search.store)

    def add(conv, text):
        turn = log.add_turn(conv, TurnRole.USER, text)
        record = search.add_memory(text, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN, source_ref=turn.turn_id)
        return turn, record

    add("conv-a", "I fly kites")
    erased_turn, _ = add("conv-b", "I row on lakes")
    log.erase_turn(erased_turn.turn_id)
    _, support = add("conv-c", "I own a paddle")
    belief = search.add_memory("I paddle on rivers", Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.LLM)
    lineage.record(search.store, ("memory", belief.memory_id), [[("memory", support.memory_id)]],
                   method="inferred", maker="test", maker_version="1", at=NOW)
    Deletion(search).delete(support.memory_id, Actor.HUMAN, WHY)
    search.close()
    return data


def marked(out: dict, text: str) -> bool:
    line = next(line for line in out["prompt"]["system"].splitlines() if text in line)
    return "not sure" in line.lower()


def test_the_chat_prompt_marks_an_unverified_item_as_not_sure(tmp_path):
    out, facts = ask(chat_data(tmp_path))
    assert {t: str(f["trust"]) for t, f in facts.items()} == {
        "I fly kites": "verified", "I row on lakes": "verified", "I paddle on rivers": "unverified"}
    assert marked(out, "I paddle on rivers")
    assert not marked(out, "I fly kites") and not marked(out, "I row on lakes")


def test_the_mark_disappears_when_the_check_is_disabled(tmp_path, monkeypatch):
    from eq_memory import trust

    data = chat_data(tmp_path)
    monkeypatch.setattr(trust, "gone", lambda store: set())
    out, _facts = ask(data)
    assert not marked(out, "I paddle on rivers")


# --- ended facts ------------------------------------------------------------------------------------------------------


def works_there(w: World, employer: str = "Northwind") -> tuple:
    return w.claim("employer", employer, said(w, f"I work at {employer}", "conv-job"))


def left(w: World, employer: str = "Northwind", source=Evidence.USER_STATED, **more):
    turn = said(w, f"I left {employer}", "conv-left")
    return w.person.end("employer", employer, source, turn_id=turn[1], **more)


def check_ended(w: World, claim: tuple, ends_at: int, employer: str = "Northwind") -> None:
    found = claim_of(w, claim)
    assert (found.status, found.value, found.ends_at) == (ClaimStatus.ENDED, employer, ends_at)
    assert claim[1] not in {c.claim_id for c in w.person.active_claims()}
    assert claim[1] in {c.claim_id for c in w.person.all_claims()}


def test_a_clear_statement_by_the_person_ends_the_claim_at_once(world):
    claim = works_there(world)
    assert claim_of(world, claim).ends_at is None and world.person.active_claims()
    ended = left(world)
    assert ended.claim_id == claim[1] and ended.status is ClaimStatus.ENDED
    check_ended(world, claim, world.clock[0])
    assert world.person.history(claim[1])[-1].event == "ended"


def test_an_ended_claim_keeps_what_was_true_and_frees_the_slot(world):
    claim = works_there(world)
    left(world)
    at = claim_of(world, claim).ends_at
    other = works_there(world, "Juniper Mill")
    assert other != claim and claim_of(world, claim).replaced_by is None
    check_ended(world, claim, at)
    again = works_there(world)
    assert again != claim and claim_of(world, again).status is ClaimStatus.ACTIVE
    check_ended(world, claim, at)


def test_another_value_taking_its_place_is_still_superseded(world):
    claim = works_there(world)
    works_there(world, "Juniper Mill")
    assert claim_of(world, claim).status is ClaimStatus.SUPERSEDED and claim_of(world, claim).ends_at is None


@pytest.mark.parametrize("source", [Evidence.OBSERVED, Evidence.AI_INFERRED])
@pytest.mark.parametrize("ends_at", [None, NOW + 5 * DAY])
def test_weaker_hints_never_mark_a_claim_ended(world, source, ends_at):
    claim = works_there(world)
    for _day in range(20):
        if claim_of(world, claim).status is not ClaimStatus.ACTIVE:
            break
        next_day(world)
        left(world, source=source, ends_at=ends_at)
        found = claim_of(world, claim)
        assert found.status is not ClaimStatus.ENDED and found.ends_at is None
    assert claim_of(world, claim).status is ClaimStatus.SUPERSEDED  # they weaken, and may supersede
    assert "ended" not in [h.event for h in world.person.history(claim[1])]


def test_one_weak_hint_weakens(world):
    claim = works_there(world)
    before = claim_of(world, claim).confidence
    left(world, source=Evidence.OBSERVED)
    assert claim_of(world, claim).confidence < before and claim_of(world, claim).status is ClaimStatus.ACTIVE


def test_support_below_0_4_still_supersedes(world):
    claim = world.claim("hobby", "kite flying", said(world))
    for _day in range(3):
        next_day(world)
        world.person.contradict("hobby", "kite flying", Evidence.USER_STATED, turn_id=said(world)[1])
        if claim_of(world, claim).status is not ClaimStatus.ACTIVE:
            break
    found = claim_of(world, claim)
    assert found.confidence < 0.4 and found.status is ClaimStatus.SUPERSEDED and found.ends_at is None


def check_passed_date(w: World, claim: tuple, until: int) -> None:
    w.clock[0] = until - 1
    assert claim[1] in {c.claim_id for c in w.person.active_claims()}
    w.clock[0] = until + 1
    assert claim[1] not in {c.claim_id for c in w.person.active_claims()}  # hidden on read, before any write


def test_a_passed_end_date_hides_the_claim_and_the_next_write_closes_it(world):
    claim = works_there(world)
    until = world.clock[0] + 3 * DAY
    found = left(world, ends_at=until)
    assert (found.status, found.ends_at) == (ClaimStatus.ACTIVE, until)
    assert world.person.active_claims(now=until + 1) == []
    check_passed_date(world, claim, until)
    world.claim("hobby", "kite flying", said(world))  # any write
    check_ended(world, claim, until)


def test_the_end_date_check_fails_without_the_date(world):
    claim = works_there(world)
    until = world.clock[0] + 3 * DAY
    left(world, ends_at=until)
    world.db.execute("UPDATE person_claims SET ends_at = NULL WHERE claim_id = ?", (claim[1],))
    with pytest.raises(AssertionError):
        check_passed_date(world, claim, until)


def test_only_the_injected_clock_decides(world):
    world.clock[0] = 1_000_000_000_000  # 2001: every date here is long past by the system clock
    claim = works_there(world)
    until = world.clock[0] + 3 * DAY
    left(world, ends_at=until)
    world.claim("hobby", "kite flying", said(world))
    check_passed_date(world, claim, until)


def test_ending_what_is_not_there_is_refused(world):
    from eq_memory.model import NotFound

    with pytest.raises(NotFound):
        left(world)


def test_a_stop_while_ending_leaves_the_claim_as_it_was(world, monkeypatch):
    claim = works_there(world)
    before = claim_of(world, claim)
    with monkeypatch.context() as patch:
        patch.setattr(person_repo, "add_history", crash)
        with pytest.raises(Crash):
            left(world)
    world.restart()
    assert claim_of(world, claim) == before
    left(world)
    assert claim_of(world, claim).status is ClaimStatus.ENDED


@pytest.mark.parametrize("how", HOWS)
def test_ended_claims_stay_correct_after_erasure_restart_and_restore(world, how):
    turn = said(world, "I work at Northwind", "conv-job")
    source = world.memory("works at Northwind", turn) if how == "delete memory" else turn
    claim = world.claim("employer", "Northwind", source)
    left(world)
    at = claim_of(world, claim).ends_at
    before_erasure = migrations.make_backup(world.path)
    erase(world, source, how)
    for step in ("after erasure", "after restart", "after restore"):
        if step == "after restart":
            world.restart()
        if step == "after restore":
            world.restore(before_erasure)
        check_ended(world, claim, at)
        assert claim_of(world, claim).trust == ("unverified" if how == "delete memory" else "verified"), step
        assert evidence_ids(world.db, claim, source) <= listed(world.db), step


def test_a_pending_end_date_survives_restart_and_restore(world):
    claim = works_there(world)
    until = world.clock[0] + 3 * DAY
    left(world, ends_at=until)
    backup = migrations.make_backup(world.path)
    world.restart()
    world.restore(backup)
    check_passed_date(world, claim, until)


def test_forgetting_an_ended_claim_takes_its_words(world):
    word = words(1)[0]
    memory = world.memory(f"worked at {word}", said(world))
    claim = world.claim("employer", word, memory)
    turn = said(world, "I left")
    world.person.end("employer", word, Evidence.USER_STATED, turn_id=turn[1])
    migrations.make_backup(world.path)
    assert any("backups/" in h for h in raw_hits(world.data, [word]))
    result = world.delete(memory, forget_claims=True)
    assert result.forgotten_claims == (claim[1],) and claim_of(world, claim).value == "forgotten"
    assert raw_hits(world.data, [word]) == []


# --- restore and stops partway ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("taken", ["before the erasure", "after the erasure"])
def test_a_restored_backup_gives_the_same_counts(world, how, taken):
    claim, first, second = two_sources(world, how, words(1)[0])
    belief, evidence = linked_pair(world)
    backup = migrations.make_backup(world.path)
    erase(world, first, how)
    erase(world, evidence, "delete memory")
    if taken == "after the erasure":
        backup = migrations.make_backup(world.path)
    counts = (claim_of(world, claim).alpha, claim_of(world, claim).beta, world.store.get(belief[1]).support_count,
              listed(world.db), trust_of(world, claim))
    world.restore(backup)
    assert (claim_of(world, claim).alpha, claim_of(world, claim).beta, world.store.get(belief[1]).support_count,
            listed(world.db), trust_of(world, claim)) == counts
    check_recounted(world, claim, first, second)


@pytest.mark.parametrize("how", HOWS)
def test_the_restore_check_fails_when_the_wipe_of_copies_is_disabled(world, how, monkeypatch):
    claim, first, second = two_sources(world, how, words(1)[0])
    backup = migrations.make_backup(world.path)
    monkeypatch.setattr(migrations, "apply_deletions", lambda *a, **k: None)  # copies are never wiped
    erase(world, first, how)
    world.restore(backup)
    with pytest.raises(AssertionError):
        check_recounted(world, claim, first, second)


@pytest.mark.parametrize("step", ["database", "vector_index", "backups"])
def test_a_deletion_stopped_partway_is_recounted(world, step):
    claim, first, second = two_sources(world, "delete memory", words(1)[0])
    backup = migrations.make_backup(world.path)

    def stop(name):
        if name == step:
            raise Crash

    with pytest.raises(Crash):
        Deletion(world.search, after_step=stop).delete(first[1], Actor.HUMAN, WHY)
    world.restart()
    assert world.store.journal_open() == []
    check_recounted(world, claim, first, second)
    world.restore(backup)
    check_recounted(world, claim, first, second)


@pytest.mark.parametrize("how", HOWS)
def test_a_stop_before_the_erasure_is_saved_changes_nothing(world, how, monkeypatch):
    claim, first, second = two_sources(world, how, words(1)[0])
    with monkeypatch.context() as patch:
        patch.setattr(SqliteMemoryStore, "add_audit", crash)
        with pytest.raises(Crash):
            erase(world, first, how)
    world.restart()
    assert claim_of(world, claim).alpha == 3.0 and listed(world.db) == set()
    erase(world, first, how)
    check_recounted(world, claim, first, second)


@pytest.mark.parametrize("how", HOWS)
def test_a_stop_just_after_the_erasure_is_saved_leaves_the_counts_right(world, how, monkeypatch):
    claim, first, second = two_sources(world, how, words(1)[0])
    backup = migrations.make_backup(world.path)
    with monkeypatch.context() as patch:
        patch.setattr(SqliteMemoryStore, "_anchor", crash)
        with pytest.raises(Crash):
            erase(world, first, how)
    world.restart()
    check_recounted(world, claim, first, second)
    world.restore(backup)
    check_recounted(world, claim, first, second)


# --- the EXP-06 harness, extended to counts ---------------------------------------------------------------------------


def harness_case(tmp_path, backend: str, updated: bool):
    item = dict(next(i for i in EXP06.make_items() if i["arm"] == "matrix" and i["backend"] == backend
                     and i["updated"] is updated and i["claim"] == "none" and i["backups"] == 2 and not i["export"]))
    case = EXP06.Case(tmp_path, item, HashEmbedder())
    item["claim"] = "keep"  # its judge now expects the claim's word to stay
    clock = [NOW]
    model = PersonModel(case.search.store, lambda: clock[0])
    claim = model.observe("hobby", item["claim_word"], Evidence.USER_STATED, memory_id=case.target.memory_id)
    clock[0] += DAY
    model.observe("hobby", item["claim_word"], Evidence.USER_STATED, memory_id=case.others[0].memory_id)
    return case, claim.claim_id


def check_case(case, search, claim_id: str) -> None:
    claim = PersonModel(search.store, lambda: NOW + 2 * DAY).get(claim_id)
    assert (claim.alpha, claim.value) == (2.0, case.item["claim_word"])
    assert listed(search.store.connection) == evidence_ids(search.store.connection, ("claim", claim_id),
                                                           ("memory", case.target.memory_id))
    assert EXP06.judge(case, search)["residual"] == []


@pytest.mark.parametrize("backend", ["exact", "turbovec"])
@pytest.mark.parametrize("updated", [False, True])
def test_exp06_delete_then_recount_restart_and_restore(tmp_path, backend, updated):
    case, claim_id = harness_case(tmp_path, backend, updated)
    backup = migrations.make_backup(case.path)
    assert EXP06.positive_control(case)
    assert PersonModel(case.search.store, lambda: NOW + 2 * DAY).get(claim_id).alpha == 3.0
    Deletion(case.search).delete(case.target.memory_id, Actor.HUMAN, WHY)
    check_case(case, case.search, claim_id)
    case.search.close()
    migrations.restore(case.path, backup, namespace=str(EXP06.NS))
    again = case.open()
    try:
        check_case(case, again, claim_id)
    finally:
        again.close()


# --- the upgrade, the rebuilt claims table and the spec ---------------------------------------------------------------


class Old14:
    """A database as version 14 left it: claims still counting what was already erased."""

    def __init__(self, data, scratch) -> None:
        folder = scratch / "sql14"
        folder.mkdir(parents=True)
        for path in migrations.FOLDER.glob("*.sql"):
            if int(path.name[:4]) <= 14:
                shutil.copy(path, folder / path.name)
        self.path = data / "synthetic" / f"{Namespace('synthetic').memory_space}.db"
        self.path.parent.mkdir(parents=True)
        with closing(migrations.connect(self.path, isolation_level=None)) as db:
            db.executescript(sqlite_store._SCHEMA + sqlite_store._IDEMPOTENCY_SCHEMA + sqlite_store._EMBEDDINGS_SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?, ?)", [("namespace", str(Namespace("synthetic"))), ("schema_version", "3")])
            migrations.upgrade(db, self.path, folder=folder, take_backup=False)
            self._fill(db)

    def _fill(self, db) -> None:
        db.execute("INSERT INTO turns (turn_id, conv_id, role, text, at, day) VALUES "
                   "('turn_live', 'c', 'user', 'made-up words', 1, '2027-01-15')")
        for turn_id, retention, reason in [("turn_erased", "erased", "user"), ("turn_expired", "expired", "retention")]:
            db.execute("INSERT INTO turns (turn_id, conv_id, role, text, at, day, retention, erased_at, erased_reason) "
                       "VALUES (?, 'c', 'user', '', 1, '2027-01-15', ?, 2, ?)", (turn_id, retention, reason))
        live = old_record("mem_live", "flies kites", "turn_live")
        gone = replace(old_record("mem_gone", "", None), status=Status.DELETED, deleted_at=2)
        columns = sqlite_store._COLUMNS
        for record in (live, gone):
            db.execute(f"INSERT INTO memories ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                       sqlite_store._to_row(record))
        claims = {"clm_mixed": 3, "clm_erased": 2, "clm_expired": 2, "clm_live": 3}
        for claim_id, alpha in claims.items():
            db.execute("INSERT INTO person_claims (claim_id, key, value, layer, alpha, beta, created_at, updated_at) "
                       "VALUES (?, 'hobby', ?, 'current', ?, 1, 1, 1)", (claim_id, claim_id, alpha))
        for claim_id, day, turn_id, memory_id in [
                ("clm_mixed", "2027-01-14", None, "mem_gone"), ("clm_mixed", "2027-01-15", "turn_live", None),
                ("clm_erased", "2027-01-15", "turn_erased", None), ("clm_expired", "2027-01-15", "turn_expired", None),
                ("clm_live", "2027-01-14", None, "mem_live"), ("clm_live", "2027-01-15", "turn_live", None)]:
            db.execute("INSERT INTO claim_evidence (claim_id, source_type, polarity, weight, day, at, counted, turn_id, "
                       "memory_id) VALUES (?, 'user_stated', 'support', 1, ?, 1, 1, ?, ?)",
                       (claim_id, day, turn_id, memory_id))


def check_upgraded(w: World) -> None:
    alphas = {c.claim_id: c.alpha for c in w.person.all_claims()}
    assert alphas == {"clm_mixed": 2.0, "clm_erased": 1.0, "clm_expired": 2.0, "clm_live": 3.0}
    assert len(listed(w.db)) == 2


def test_an_older_database_is_recounted_and_keeps_everything(tmp_path):
    old = Old14(tmp_path / "data", tmp_path / "scratch")
    with closing(sqlite3.connect(old.path)) as db:  # control: the old counts include what was erased
        assert db.execute("SELECT alpha FROM person_claims WHERE claim_id = 'clm_erased'").fetchone() == (2,)
        evidence = db.execute("SELECT * FROM claim_evidence ORDER BY 1").fetchall()
    world = World(tmp_path / "data")
    try:
        check_upgraded(world)
        assert [tuple(r) for r in world.db.execute("SELECT * FROM claim_evidence ORDER BY 1")] == evidence
        world.restart()
        check_upgraded(world)
    finally:
        world.close()


def test_an_older_backup_restored_after_the_upgrade_is_recounted(tmp_path):
    old = Old14(tmp_path / "data", tmp_path / "scratch")
    backup = migrations.make_backup(old.path)
    world = World(tmp_path / "data")
    try:
        world.delete(("memory", "mem_live"))
        assert world.person.get("clm_live").alpha == 2.0
        world.restore(backup)
        assert world.person.get("clm_live").alpha == 2.0 and world.person.get("clm_erased").alpha == 1.0
    finally:
        world.close()


def test_a_stop_during_the_upgrade_leaves_the_old_database_and_is_done_again(tmp_path, monkeypatch):
    old = Old14(tmp_path / "data", tmp_path / "scratch")
    real = migrations._apply

    def stop_after(db, migration, clock):
        real(db, migration, clock)
        if migration.number == 15:
            raise OSError("planted stop")

    with monkeypatch.context() as patch:
        patch.setattr(migrations, "_apply", stop_after)
        with pytest.raises(migrations.MigrationError, match="planted stop"):
            World(tmp_path / "data")
    with closing(sqlite3.connect(old.path)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'no_longer_counts'").fetchone()
    world = World(tmp_path / "data")
    try:
        check_upgraded(world)
    finally:
        world.close()


def test_links_from_before_have_their_first_state_in_the_history(tmp_path):
    Old(tmp_path / "data", tmp_path / "scratch")
    world = World(tmp_path / "data")
    try:
        pair = (("memory", "mem_belief"), ("memory", "mem_a"))
        assert history(world.db, *pair) == [("supports", 1)]
        world.delete(("memory", "mem_a"))
        assert history(world.db, *pair) == [("supports", 1), ("supports", 0)]
    finally:
        world.close()


def test_the_rebuilt_claims_table_keeps_its_rules_and_the_view(tmp_path):
    Old14(tmp_path / "data", tmp_path / "scratch")
    world = World(tmp_path / "data")
    try:
        db = world.db
        assert "ends_at" in {r[1] for r in db.execute("PRAGMA table_info(person_claims)")}
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        links = db.execute("SELECT COUNT(*) FROM lineage WHERE output_kind = 'claim'").fetchone()[0]
        assert links == 6
        for statement in [
                "DELETE FROM person_claims WHERE claim_id = 'clm_live'",
                "UPDATE person_claims SET value = 'other' WHERE claim_id = 'clm_live'",
                "INSERT OR REPLACE INTO person_claims SELECT * FROM person_claims WHERE claim_id = 'clm_live'"]:
            with pytest.raises(sqlite3.DatabaseError):
                db.execute(statement)
        claim = works_there(world)
        left(world)
        for statement in ["UPDATE person_claims SET status = 'active' WHERE claim_id = ?",
                          "UPDATE person_claims SET ends_at = NULL WHERE claim_id = ?"]:
            with pytest.raises(sqlite3.DatabaseError):
                db.execute(statement, (claim[1],))
        works_there(world, "Juniper Mill")
        with pytest.raises(sqlite3.IntegrityError):  # still one active value in a one-value slot
            db.execute("INSERT INTO person_claims (claim_id, key, value, exclusive, layer, alpha, beta, created_at, "
                       "updated_at) VALUES ('clm_x', 'employer', 'Other', 1, 'current', 1, 1, 1, 1)")
    finally:
        world.close()


def test_spec_09_section_9_is_amended():
    text = (ROOT / "docs/design/09_ALGORITHM_SPECS.md").read_text()
    section = text[text.index("## 9. Person model updates"):text.index("### 9b.")].lower()
    for needed in ("ended", "ends_at", "no longer count"):
        assert needed in section, needed
