"""T-S2-07: person model v1 (spec 09 section 9): evidence-backed claims in three layers."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from old_files import NEWER_TABLES

from eq_memory import migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Kind, Namespace, NotFound, RuleViolation, TurnRole
from eq_memory.model import SourceType as MemorySource
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import ClaimStatus, Layer, PersonModel, Polarity, SourceType, confidence
from eq_person.model import (
    DAY_MS,
    TRANSIENT_LIFETIME_MS,
    Event,
    day_of,
    evidence_weight,
    next_layer,
    three_days_within_window,
)

T0 = 1_800_000_000_000  # 2027-01-15, midday UTC
NS = Namespace("shashi")
USER, OBSERVED, AI = SourceType.USER_STATED, SourceType.OBSERVED, SourceType.AI_INFERRED
KEY, VALUE = "prefers", "working in the morning"


class Clock:
    def __init__(self, now: int = T0) -> None:
        self.now = now

    def __call__(self) -> int:
        return self.now

    def day(self, n: int) -> None:
        self.now = T0 + n * DAY_MS


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def world(tmp_path, clock):
    search = MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")
    turns = TurnLog(search.store, clock)
    model = PersonModel(search.store, clock)
    counter = iter(range(10_000))

    class World:
        pass

    w = World()
    w.search, w.turns, w.model, w.clock, w.tmp = search, turns, model, clock, tmp_path

    def turn() -> str:
        turn_id = f"t{next(counter)}"
        turns.add_turn("c1", TurnRole.USER, "I do like the mornings", turn_id=turn_id, at=clock.now)
        return turn_id

    def memory() -> str:
        return search.add_memory(f"An observation number {next(counter)}", Kind.BEHAVIORAL, MemorySource.AI_INFERENCE,
                                 Actor.SYSTEM).memory_id

    def see(source=USER, day=None, value=VALUE, **kw):
        if day is not None:
            clock.day(day)
        ref = {"memory_id": memory()} if source is not USER else {"turn_id": turn()}
        return model.observe(KEY, value, source, **ref, **kw)

    def against(source=USER, day=None, value=VALUE, **kw):
        if day is not None:
            clock.day(day)
        ref = {"memory_id": memory()} if source is not USER else {"turn_id": turn()}
        return model.contradict(KEY, value, source, **ref, **kw)

    w.see, w.against, w.turn, w.memory = see, against, turn, memory
    yield w
    search.close()


def yes(world, claim):
    """The person says it is ongoing. Since D-104 nothing moves up without this."""
    return world.model.confirm(claim.claim_id, Actor.HUMAN)


def ab(claim):
    return claim.alpha, claim.beta


# --- the spec example --------------------------------------------------------------------------


def test_the_spec_example_gives_the_numbers_of_section_9(world):
    c = world.see(USER, 0)
    assert ab(c) == (2.0, 1.0) and confidence(*ab(c)) == pytest.approx(0.667, abs=0.001)
    c = world.see(OBSERVED, 1)
    assert ab(c) == (2.5, 1.0)
    c = world.see(USER, 2)
    assert ab(c) == (3.5, 1.0) and c.confidence == pytest.approx(0.778, abs=0.001)
    c = world.against(USER, 4)
    assert ab(c) == (3.5, 2.0) and c.confidence == pytest.approx(3.5 / 5.5)


def test_the_weights_are_one_half_and_a_quarter(world):
    assert evidence_weight(USER, Polarity.SUPPORT, Layer.CURRENT) == 1.0
    assert evidence_weight(OBSERVED, Polarity.SUPPORT, Layer.CURRENT) == 0.5
    assert evidence_weight(AI, Polarity.SUPPORT, Layer.CURRENT) == 0.25
    assert ab(world.see(AI, 0)) == (1.25, 1.0)


# --- same-day repeats count once -----------------------------------------------------------------------


def test_repeats_on_the_same_day_count_once_but_are_all_kept(world):
    for _ in range(4):
        claim = world.see(USER, 0)
    assert ab(claim) == (2.0, 1.0)
    rows = world.model.evidence(claim.claim_id)
    assert len(rows) == 4 and [r.counted for r in rows] == [True, False, False, False]


def test_different_source_types_on_one_day_each_count_and_the_next_day_counts_again(world):
    world.see(USER, 0)
    claim = world.see(OBSERVED, 0)
    assert ab(claim) == (2.5, 1.0)
    claim = world.see(OBSERVED, 0)
    assert ab(claim) == (2.5, 1.0)
    claim = world.see(USER, 1)
    assert ab(claim) == (3.5, 1.0)


def test_repeated_contradictions_on_one_day_count_once_too(world):
    world.see(USER, 0)
    world.see(USER, 1)
    first = world.against(USER, 2)
    assert world.against(USER, 2).beta == first.beta == 2.0


def test_the_database_itself_refuses_a_second_count_on_the_same_day(world):
    claim = world.see(USER, 0)
    db = world.model.store.connection
    row = ("INSERT INTO claim_evidence (claim_id, source_type, polarity, weight, day, at, counted, turn_id) "
           "VALUES (?, 'user_stated', 'support', 1.0, ?, ?, 1, ?)")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(row, (claim.claim_id, day_of(T0), T0, world.turn()))


def test_the_day_is_a_utc_day_so_two_late_night_turns_across_midnight_are_two_days(world):
    midnight = (T0 // DAY_MS + 1) * DAY_MS
    world.clock.now = midnight - 1000
    a = world.see(USER)
    world.clock.now = midnight + 1000
    b = world.see(USER)
    assert ab(a) == (2.0, 1.0) and ab(b) == (3.0, 1.0)


# --- layers ----------------------------------------------------------------------------------------------


def test_a_new_claim_is_current_and_three_days_inside_two_weeks_make_it_evolving(world):
    assert world.see(USER, 0).layer is Layer.CURRENT
    assert world.see(USER, 1).layer is Layer.CURRENT
    claim = world.see(USER, 2)
    assert claim.layer is Layer.CURRENT  # repeats alone never decide it
    claim = yes(world, claim)
    assert claim.layer is Layer.EVOLVING and claim.expires_at is None  # no 48-hour timer any more
    assert Event.PROMOTED in [h.event for h in world.model.history(claim.claim_id)]


def test_three_days_spread_over_more_than_two_weeks_do_not_promote(world):
    for day in (0, 1):
        world.see(USER, day)
    world.clock.day(20)
    claim = world.see(USER, 20)  # a lasting fact: still the same claim, but 0, 1 and 20 do not fit in 14 days
    assert claim.layer is Layer.CURRENT and claim.alpha == 4.0
    assert not three_days_within_window(["2027-01-01", "2027-01-10", "2027-01-20"])
    assert three_days_within_window(["2027-01-01", "2027-01-10", "2027-01-15"])
    assert not three_days_within_window(["2027-01-01", "2027-01-01", "2027-01-02"])


def test_three_days_with_confidence_below_065_do_not_promote(world):
    for day in (0, 1, 2):
        claim = world.see(AI, day)  # 1 + 3 x 0.25 against 1: c = 0.636
    assert round(claim.confidence, 3) == 0.636 and claim.layer is Layer.CURRENT


def test_a_claim_only_becomes_stable_with_the_persons_confirmation(world):
    for day in (0, 1, 2):
        world.see(USER, day)
    for day in (12, 25, 40, 55, 70, 85, 100):  # 10 distinct days over more than 3 months
        claim = world.see(USER, day)
    assert claim.layer is Layer.CURRENT and claim.confidence > 0.75  # earned everything but the confirmation
    claim = world.model.confirm(claim.claim_id, Actor.HUMAN)
    assert claim.layer is Layer.STABLE and claim.user_confirmed
    assert [h.event for h in world.model.history(claim.claim_id)][-3:] == [Event.CONFIRMED, Event.PROMOTED,
                                                                          Event.PROMOTED]


@pytest.mark.parametrize("actor", [Actor.LLM, Actor.SYSTEM, Actor.PIPELINE])
def test_only_a_human_can_confirm_or_retract(world, actor):
    claim = world.see(USER, 0)
    with pytest.raises(RuleViolation, match="Only the person"):
        world.model.confirm(claim.claim_id, actor)
    with pytest.raises(RuleViolation, match="Only the person"):
        world.model.retract(claim.claim_id, actor)
    assert world.model.get(claim.claim_id).status is ClaimStatus.ACTIVE and not claim.user_confirmed


def test_confirming_without_enough_evidence_does_not_make_it_stable(world):
    for day in (0, 1, 2):
        claim = world.see(USER, day)
    claim = world.model.confirm(claim.claim_id, Actor.HUMAN)
    assert claim.layer is Layer.EVOLVING and claim.user_confirmed


def test_the_rules_for_stable_in_one_place():
    days = [f"2027-{m:02d}-01" for m in range(1, 11)]  # 10 distinct days, 9 months apart
    assert next_layer(Layer.EVOLVING, 0.8, True, days) is Layer.STABLE
    assert next_layer(Layer.EVOLVING, 0.8, False, days) is Layer.EVOLVING  # the AI alone: never
    assert next_layer(Layer.EVOLVING, 0.74, True, days) is Layer.EVOLVING
    assert next_layer(Layer.EVOLVING, 0.8, True, days[:9]) is Layer.EVOLVING
    assert next_layer(Layer.EVOLVING, 0.8, True, [f"2027-01-{d:02d}" for d in range(1, 11)]) is Layer.EVOLVING
    both = ["2027-01-01", "2027-01-02", "2027-01-03"] + [f"2027-{m:02d}-15" for m in range(2, 10)]
    assert next_layer(Layer.CURRENT, 0.8, True, both) is Layer.EVOLVING  # one step at a time
    assert next_layer(Layer.CURRENT, 0.8, True, days) is Layer.CURRENT  # never three days close together


def test_stable_needs_three_months_between_the_first_and_the_last_evidence():
    start = date(2027, 1, 1)

    def spread(total_days: int) -> list[str]:
        step = total_days / 9
        return [(start + timedelta(days=round(i * step))).isoformat() for i in range(10)]

    assert len(set(spread(60))) == 10 and next_layer(Layer.EVOLVING, 0.8, True, spread(60)) is Layer.EVOLVING
    assert next_layer(Layer.EVOLVING, 0.8, True, spread(89)) is Layer.EVOLVING
    assert next_layer(Layer.EVOLVING, 0.8, True, spread(90)) is Layer.STABLE


def test_the_database_refuses_a_stable_claim_nobody_confirmed(world):
    claim = world.see(USER, 0)
    db = world.model.store.connection
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE person_claims SET layer = 'stable', expires_at = NULL WHERE claim_id = ?",
                   (claim.claim_id,))
    assert world.model.get(claim.claim_id).layer is Layer.CURRENT


# --- contradiction -----------------------------------------------------------------------------------------


def test_a_stable_claim_needs_twice_the_contradiction(world):
    evolving = world.see(USER, 0, value="evolving one")
    for day in (1, 2):
        evolving = world.see(USER, day, value="evolving one")
    evolving = yes(world, evolving)
    assert evolving.layer is Layer.EVOLVING
    assert world.against(USER, 3, value="evolving one").beta == 2.0
    stable = world.see(USER, 0, value=VALUE)
    for day in (1, 2, 12, 25, 40, 55, 70, 85, 100):
        stable = world.see(USER, day)
    stable = world.model.confirm(stable.claim_id, Actor.HUMAN)
    assert stable.layer is Layer.STABLE
    assert world.against(USER, 101).beta == 3.0  # one contradiction counts double


def test_confidence_below_04_closes_the_claim_and_the_history_says_so(world):
    for day in (0, 1, 2):
        claim = world.see(USER, day)  # no 48-hour timer, alpha 4
    claim = yes(world, claim)
    assert claim.layer is Layer.EVOLVING
    for day in range(3, 8):
        claim = world.against(USER, day)  # beta 2 to 6: 0.667, 0.571, 0.5, 0.444, exactly 0.4
        assert claim.status is ClaimStatus.ACTIVE
    assert claim.confidence == pytest.approx(0.4)  # exactly 0.4 is not below it
    claim = world.against(USER, 8)  # beta 7: 0.364
    assert claim.status is ClaimStatus.SUPERSEDED
    assert [h.event for h in world.model.history(claim.claim_id)][-1] is Event.DEMOTED
    assert world.model.active_claims() == []
    assert world.model.all_claims() == [claim]  # still there, with all its evidence
    assert len(world.model.evidence(claim.claim_id)) == 9


def test_a_contradiction_that_names_a_context_makes_a_sibling_and_leaves_the_claim_alone(world):
    base = world.see(USER, 0)
    sibling = world.against(USER, 1, context="when I am tired", sibling_value="avoiding the morning")
    assert sibling.claim_id != base.claim_id and sibling.context == "when I am tired"
    assert (sibling.key, sibling.value) == (KEY, "avoiding the morning")
    assert ab(world.model.get(base.claim_id)) == (2.0, 1.0)  # not weakened
    assert {c.claim_id for c in world.model.active_claims(KEY)} == {base.claim_id, sibling.claim_id}
    with pytest.raises(RuleViolation, match="needs the value"):
        world.against(USER, 1, context="when I am tired")


def test_contradicting_a_claim_that_does_not_exist_is_an_error(world):
    with pytest.raises(NotFound):
        world.against(USER, 0)


# --- the 48 hours of a current-state claim --------------------------------------------------------------------


def test_a_passing_state_is_hidden_after_48_hours_even_before_cleanup_runs(world):
    claim = world.see(USER, 0, transient=True)
    assert claim.expires_at == T0 + TRANSIENT_LIFETIME_MS
    assert [c.claim_id for c in world.model.active_claims(now=T0 + TRANSIENT_LIFETIME_MS - 1)] == [claim.claim_id]
    assert world.model.active_claims(now=T0 + TRANSIENT_LIFETIME_MS) == []
    assert world.model.get(claim.claim_id).status is ClaimStatus.ACTIVE  # no sweep has run
    assert world.model.expire_current(T0 + TRANSIENT_LIFETIME_MS) == 1
    closed = world.model.get(claim.claim_id)
    assert closed.status is ClaimStatus.EXPIRED
    assert [h.event for h in world.model.history(claim.claim_id)][-1] is Event.EXPIRED
    assert world.model.expire_current(T0 + 9 * TRANSIENT_LIFETIME_MS) == 0


def test_support_within_48_hours_keeps_a_passing_state_alive_and_later_support_starts_a_new_one(world):
    first = world.see(USER, 0, transient=True)
    world.clock.now = T0 + 40 * 3_600_000
    kept = world.see(USER, transient=True)
    assert kept.claim_id == first.claim_id and kept.expires_at == world.clock.now + TRANSIENT_LIFETIME_MS
    world.clock.now = kept.expires_at + 1000
    fresh = world.see(USER, transient=True)
    assert fresh.claim_id != first.claim_id and ab(fresh) == (2.0, 1.0)
    old = world.model.get(first.claim_id)
    assert old.status is ClaimStatus.EXPIRED and len(world.model.evidence(first.claim_id)) == 2


# --- history is kept -----------------------------------------------------------------------------------------------


def test_every_step_is_in_the_history_and_evidence_and_history_cannot_be_changed(world):
    claim = world.see(USER, 0)
    world.see(OBSERVED, 1)
    world.against(USER, 2)
    events = [h.event for h in world.model.history(claim.claim_id)]
    assert events == [Event.CREATED, Event.SUPPORT, Event.SUPPORT, Event.CONTRADICT]
    assert [(h.alpha, h.beta) for h in world.model.history(claim.claim_id)][-1] == (2.5, 2.0)
    db = world.model.store.connection
    for statement in ("UPDATE claim_history SET alpha = 9", "DELETE FROM claim_history",
                      "UPDATE claim_evidence SET weight = 9", "DELETE FROM claim_evidence",
                      "DELETE FROM person_claims"):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
    assert len(world.model.evidence(claim.claim_id)) == 3 and len(world.model.history(claim.claim_id)) == 4


def test_retracting_closes_the_claim_at_once_and_keeps_everything(world):
    for day in (0, 1, 2):
        claim = world.see(USER, day)
    assert yes(world, claim).layer is Layer.EVOLVING
    gone = world.model.retract(claim.claim_id, Actor.HUMAN)
    assert gone.status is ClaimStatus.RETRACTED and world.model.active_claims() == []
    assert len(world.model.evidence(claim.claim_id)) == 3
    assert "claim_retracted" in {r.action for r in world.model.store.list_audit()}
    with pytest.raises(RuleViolation, match="retracted"):
        world.model.retract(claim.claim_id, Actor.HUMAN)
    new = world.see(USER, 3)  # the person can say it again later: a new claim, the old one stays closed
    assert new.claim_id != claim.claim_id and ab(new) == (2.0, 1.0)


def test_the_database_keeps_identity_confirmation_and_closed_claims_fixed(world):
    claim = world.see(USER, 0)
    world.model.confirm(claim.claim_id, Actor.HUMAN)
    db = world.model.store.connection
    for statement in ("UPDATE person_claims SET key = 'other'", "UPDATE person_claims SET value = 'other'",
                      "UPDATE person_claims SET created_at = 0", "UPDATE person_claims SET user_confirmed = 0",
                      "UPDATE person_claims SET alpha = 0", "UPDATE person_claims SET status = 'gone'",
                      "UPDATE person_claims SET layer = 'weird'"):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(statement)
    world.model.retract(claim.claim_id, Actor.HUMAN)
    with pytest.raises(sqlite3.IntegrityError, match="closed claim"):
        db.execute("UPDATE person_claims SET status = 'active'")
    with pytest.raises(sqlite3.IntegrityError, match="never overwritten"):
        db.execute("INSERT OR REPLACE INTO person_claims (claim_id, key, value, layer, alpha, beta, created_at, "
                   "updated_at, expires_at) SELECT claim_id, key, value, layer, alpha, beta, created_at, "
                   "updated_at, expires_at FROM person_claims")


def test_only_one_claim_per_key_value_and_context_can_be_active(world):
    world.see(USER, 0)
    db = world.model.store.connection
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO person_claims (claim_id, key, value, layer, alpha, beta, created_at, updated_at, "
                   "expires_at) VALUES ('dup', ?, ?, 'current', 1, 1, 0, 0, 1)", (KEY, VALUE))


# --- the clock is injected -----------------------------------------------------------------------------------------------


def test_the_injected_clock_alone_decides_time(world):
    world.clock.now = T0 + 5 * DAY_MS
    claim = world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), transient=True)
    assert claim.created_at == T0 + 5 * DAY_MS and world.model.evidence(claim.claim_id)[0].day == day_of(world.clock.now)
    world.clock.now += 10 * DAY_MS
    assert world.model.active_claims() == []  # now comes from the clock too


def test_the_package_never_reads_the_system_clock():
    for path in Path("src/eq_person").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for forbidden in ("time.time", "datetime.now", "datetime.utcnow", "time_ns", "date.today"):
            assert forbidden not in text.replace("_now_ms", ""), (path.name, forbidden)
    assert "_now_ms" in Path("src/eq_person/service.py").read_text(encoding="utf-8")  # only as the default clock


def test_the_same_story_a_year_later_gives_the_same_result(tmp_path):
    results = []
    for index, start in enumerate((T0, T0 + 400 * DAY_MS)):
        clock = Clock(start)
        search = MemorySearch.open(tmp_path / str(index), NS, HashEmbedder(), "exact")
        turns, model = TurnLog(search.store, clock), PersonModel(search.store, clock)
        for n in range(3):
            clock.now = start + n * DAY_MS
            turns.add_turn("c", TurnRole.USER, "text", turn_id=f"t{n}", at=clock.now)
            claim = model.observe(KEY, VALUE, USER, turn_id=f"t{n}")
        claim = model.confirm(claim.claim_id, Actor.HUMAN)
        results.append((claim.layer, ab(claim)))
        search.close()
    assert results[0] == results[1] == (Layer.EVOLVING, (4.0, 1.0))


# --- evidence must exist, and it outlives the text it came from ---------------------------------------------------------


def test_evidence_must_point_at_exactly_one_existing_turn_or_memory(world):
    with pytest.raises(RuleViolation, match="exactly one"):
        world.model.observe(KEY, VALUE, USER)
    with pytest.raises(RuleViolation, match="exactly one"):
        world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), memory_id=world.memory())
    with pytest.raises(NotFound):
        world.model.observe(KEY, VALUE, USER, turn_id="no-such-turn")
    with pytest.raises(NotFound):
        world.model.observe(KEY, VALUE, OBSERVED, memory_id="mem_missing")
    assert world.model.all_claims() == []
    db = world.model.store.connection
    claim = world.see(USER, 0)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO claim_evidence (claim_id, source_type, polarity, weight, day, at, counted, turn_id) "
                   "VALUES (?, 'user_stated', 'support', 1, '2027-01-16', 1, 0, 'ghost')", (claim.claim_id,))


def test_a_claim_still_works_after_its_source_turn_text_expires(world):
    for day in (0, 1, 2):
        claim = world.see(USER, day)
    claim = yes(world, claim)
    before = (world.model.get(claim.claim_id), world.model.history(claim.claim_id),
              [(e.evidence_id, e.weight, e.day, e.counted) for e in world.model.evidence(claim.claim_id)])
    assert not any(e.source_text_expired for e in world.model.evidence(claim.claim_id))
    world.clock.day(200)
    assert world.turns.run_expiry() == 3  # all three source turns lose their text
    assert all(t.text == "" for t in world.turns.list("c1"))
    assert world.model.get(claim.claim_id) == before[0]  # not removed, weakened or re-scored
    assert world.model.history(claim.claim_id) == before[1]
    after = world.model.evidence(claim.claim_id)
    assert [(e.evidence_id, e.weight, e.day, e.counted) for e in after] == before[2]
    assert all(e.source_text_expired for e in after)  # derived from the turn, never stored twice
    assert [c.claim_id for c in world.model.active_claims()] == [claim.claim_id]
    again = world.see(USER, 201)  # and it keeps counting new evidence
    assert again.claim_id == claim.claim_id and again.alpha == 5.0 and again.layer is Layer.EVOLVING


def test_evidence_from_a_memory_has_no_expired_text_flag(world):
    claim = world.see(OBSERVED, 0)
    assert [e.source_text_expired for e in world.model.evidence(claim.claim_id)] == [False]


# --- small things -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key,value,context", [("", "v", ""), ("k", "  ", ""), ("k" * 501, "v", ""), (None, "v", ""),
                                               ("k", "v", "c" * 501), ("k", "v", 5)])
def test_keys_values_and_contexts_are_short_text(world, key, value, context):
    with pytest.raises(RuleViolation):
        world.model.observe(key, value, USER, turn_id=world.turn(), context=context)
    assert world.model.all_claims() == []


@pytest.mark.parametrize("at", [-1, 10**18, True, 1.5])
def test_a_bad_evidence_time_is_refused(world, at):
    with pytest.raises(RuleViolation):
        world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=at)


def test_unknown_claim_ids_are_not_found(world):
    for call in (world.model.get, world.model.evidence, world.model.history):
        with pytest.raises(NotFound):
            call("clm_missing")
    with pytest.raises(NotFound):
        world.model.confirm("clm_missing", Actor.HUMAN)


def test_two_memory_areas_keep_separate_claims(tmp_path, clock):
    mine = MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")
    work = MemorySearch.open(tmp_path, Namespace("shashi", "work"), HashEmbedder(), "exact")
    for search in (mine, work):
        TurnLog(search.store, clock).add_turn("c", TurnRole.USER, "text", turn_id="t1", at=T0)
    PersonModel(mine.store, clock).observe(KEY, VALUE, USER, turn_id="t1")
    assert PersonModel(work.store, clock).all_claims() == []
    assert len(PersonModel(mine.store, clock).all_claims()) == 1
    mine.close()
    work.close()


def test_a_failed_observation_leaves_nothing_behind(world):
    with pytest.raises(NotFound):
        world.model.observe(KEY, VALUE, USER, turn_id="missing")
    db = world.model.store.connection
    assert not db.in_transaction
    assert [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("person_claims", "claim_evidence",
                                                                             "claim_history")] == [0, 0, 0]


def test_a_database_from_the_previous_release_upgrades_and_keeps_its_data(tmp_path, clock):
    old = tmp_path / "sql"
    old.mkdir()
    for path in migrations.FOLDER.glob("*.sql"):
        if int(path.name[:4]) < 8:
            shutil.copy(path, old / path.name)
    real = migrations.FOLDER
    migrations.FOLDER = old
    try:
        search = MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")
        TurnLog(search.store, clock).add_turn("c", TurnRole.USER, "keep me", turn_id="t1", at=T0)
        assert migrations.version_of(search.store.connection) == 7
        search.close()
    finally:
        migrations.FOLDER = real
    search = MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")
    assert migrations.version_of(search.store.connection) == migrations.latest_version() >= 8
    assert TurnLog(search.store, clock).get("t1").text == "keep me"
    claim = PersonModel(search.store, clock).observe(KEY, VALUE, USER, turn_id="t1")
    assert ab(claim) == (2.0, 1.0)
    for table in NEWER_TABLES:
        assert search.store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone() is not None
    search.close()


# --- review follow-ups -----------------------------------------------------------------------------------------------


def test_evidence_dated_in_the_future_is_refused_and_cannot_close_other_claims(world):
    other = world.see(USER, 0, value="another claim", transient=True)
    for far in (world.clock.now + 400 * DAY_MS, world.clock.now + 6 * 60_000):
        with pytest.raises(RuleViolation, match="future"):
            world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=far)
    ok = world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=world.clock.now + 4 * 60_000)
    assert ok.status is ClaimStatus.ACTIVE
    assert world.model.get(other.claim_id).status is ClaimStatus.ACTIVE  # the sweep follows the clock only


def test_the_48_hours_are_exactly_48_hours_and_only_support_extends_them(world):
    claim = world.see(USER, 0, transient=True)
    assert claim.expires_at - claim.created_at == 48 * 3_600_000
    world.clock.now += 3_600_000
    after_contradiction = world.against(USER)
    assert after_contradiction.expires_at == claim.expires_at  # a contradiction does not keep it alive
    older = world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=T0 - 3_600_000, transient=True)
    assert older.expires_at == claim.expires_at  # older evidence never shortens the time either


def test_only_supporting_days_count_towards_promotion(world):
    claim = world.see(USER, 0)
    world.against(OBSERVED, 1)
    world.against(AI, 1)
    from eq_person import repo

    assert repo.support_days(world.model.store.connection, claim.claim_id) == [day_of(T0)]


def test_new_support_for_a_stable_claim_counts_normally_not_double(world):
    claim = world.see(USER, 0)
    for day in (1, 2, 12, 25, 40, 55, 70, 85, 100):
        claim = world.see(USER, day)
    claim = world.model.confirm(claim.claim_id, Actor.HUMAN)
    assert claim.layer is Layer.STABLE
    assert world.see(USER, 101).alpha == claim.alpha + 1.0


def test_audit_rows_of_confirm_and_retract_hold_ids_only(world):
    claim = world.see(USER, 0, value="a very private preference")
    world.model.confirm(claim.claim_id, Actor.HUMAN)
    world.model.retract(claim.claim_id, Actor.HUMAN)
    rows = [r for r in world.model.store.list_audit() if r.action.startswith("claim_")]
    assert {r.action for r in rows} == {"claim_confirmed", "claim_retracted"}
    assert all(r.reason == claim.claim_id for r in rows)
    assert not any("private" in f"{r.action} {r.reason}" or KEY in r.reason for r in rows)


def test_the_confidence_and_window_boundaries_are_exact():
    close = ["2027-01-01", "2027-01-02", "2027-01-03"]
    assert next_layer(Layer.CURRENT, 0.65, True, close) is Layer.EVOLVING
    assert next_layer(Layer.CURRENT, 0.65, False, close) is Layer.CURRENT  # D-104: never without the person
    assert next_layer(Layer.CURRENT, 0.6499, True, close) is Layer.CURRENT
    far = [f"2027-{m:02d}-15" for m in range(1, 11)]
    assert next_layer(Layer.EVOLVING, 0.75, True, far) is Layer.STABLE
    assert next_layer(Layer.EVOLVING, 0.7499, True, far) is Layer.EVOLVING
    assert three_days_within_window(["2027-01-01", "2027-01-08", "2027-01-15"])  # 14 days apart
    assert not three_days_within_window(["2027-01-01", "2027-01-08", "2027-01-16"])  # 15 days apart


def test_the_database_refuses_to_overwrite_evidence_or_history_rows(world):
    claim = world.see(USER, 0)
    db = world.model.store.connection
    for recursive in (0, 1):
        db.execute(f"PRAGMA recursive_triggers = {recursive}")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("INSERT OR REPLACE INTO claim_evidence (evidence_id, claim_id, source_type, polarity, weight, "
                       "day, at, counted, turn_id) SELECT evidence_id, claim_id, source_type, polarity, 9, day, at, "
                       "counted, turn_id FROM claim_evidence")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("INSERT OR REPLACE INTO claim_history (history_id, claim_id, event, at, layer, alpha, beta) "
                       "SELECT history_id, claim_id, event, at, layer, 9, beta FROM claim_history")
    db.execute("PRAGMA recursive_triggers = 1")
    assert world.model.evidence(claim.claim_id)[0].weight == 1.0 and world.model.history(claim.claim_id)[0].alpha == 1.0


def test_a_claim_about_to_expire_is_not_closed_by_evidence_dated_a_little_ahead(world):
    soon = world.see(USER, 0, value="about to end", transient=True)
    world.clock.now = soon.expires_at - 120_000  # two minutes left
    world.model.observe(KEY, "something else", USER, turn_id=world.turn(), at=world.clock.now + 4 * 60_000)
    assert world.model.get(soon.claim_id).status is ClaimStatus.ACTIVE


# --- lasting facts versus passing states (only a passing state expires) -----------------------------------------------


def test_a_lasting_fact_stays_until_it_is_changed_however_long_nobody_repeats_it(world):
    claim = world.see(USER, 0, value="works in data engineering")
    assert claim.expires_at is None and not claim.transient
    world.clock.day(400)
    assert [c.claim_id for c in world.model.active_claims()] == [claim.claim_id]
    assert world.model.expire_current() == 0
    assert world.model.get(claim.claim_id).status is ClaimStatus.ACTIVE


def test_a_passing_state_expires_and_is_never_promoted_however_often_it_is_repeated(world):
    for day in (0, 1, 2, 3):
        claim = world.see(USER, day, value="feeling tired", transient=True)
    assert claim.transient and claim.layer is Layer.CURRENT and claim.alpha == 5.0  # evidence counted, no promotion
    world.clock.now += 3 * DAY_MS
    assert world.model.active_claims() == []


def test_the_database_keeps_timers_for_passing_states_only(world):
    db = world.model.store.connection
    base = ("INSERT INTO person_claims (claim_id, key, value, transient, layer, alpha, beta, created_at, updated_at, "
            "expires_at) VALUES ('x', 'k', 'v', {t}, '{layer}', 1, 1, 0, 0, {exp})")
    for transient, layer, expires in ((0, "current", 5), (1, "current", "NULL"), (1, "evolving", 5)):
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(base.format(t=transient, layer=layer, exp=expires))
    db.execute(base.format(t=1, layer="current", exp=5))  # a passing state with a timer is fine


# --- a changed fact replaces the old one and keeps the history ------------------------------------------------------------


def employer(world, name, source=USER, day=None, **kw):
    if day is not None:
        world.clock.day(day)
    ref = {"memory_id": world.memory()} if source is not USER else {"turn_id": world.turn()}
    return world.model.observe("employer", name, source, **ref, **kw)


def test_a_new_employer_replaces_the_old_one_and_the_old_one_stays_as_history(world):
    old = employer(world, "Globant", day=0)
    employer(world, "Globant", day=1)
    assert old.exclusive
    new = employer(world, "Acme", day=100)
    assert [c.claim_id for c in world.model.active_claims("employer")] == [new.claim_id]
    closed = world.model.get(old.claim_id)
    assert (closed.status, closed.replaced_by) == (ClaimStatus.SUPERSEDED, new.claim_id)
    assert closed.value == "Globant" and ab(closed) == (3.0, 1.0)  # what was believed is kept as it was
    assert {c.value for c in world.model.all_claims("employer")} == {"Globant", "Acme"}
    last = world.model.history(old.claim_id)[-1]
    assert (last.event, last.replaced_by) == (Event.SUPERSEDED, new.claim_id)
    assert len(world.model.evidence(old.claim_id)) == 2  # evidence is kept
    assert world.model.history(new.claim_id)[0].event is Event.CREATED


def test_the_person_can_replace_even_a_confirmed_stable_fact_but_nothing_weaker_can(world):
    for day in (0, 1, 2, 12, 25, 40, 55, 70, 85, 100):
        old = employer(world, "Globant", day=day)
    old = world.model.confirm(old.claim_id, Actor.HUMAN)
    assert old.layer is Layer.STABLE
    weak = employer(world, "Acme", OBSERVED, day=101)  # a guess from behaviour does not replace it
    assert weak.claim_id == old.claim_id and weak.beta == 1.0  # nor count against it while the person has not answered
    guess = employer(world, "Acme", AI, day=102)
    assert guess.claim_id == old.claim_id and world.model.get(old.claim_id).status is ClaimStatus.ACTIVE
    assert {c.value for c in world.model.all_claims("employer")} == {"Globant"}
    new = employer(world, "Acme", day=103)  # the person's own words do
    assert world.model.get(old.claim_id).status is ClaimStatus.SUPERSEDED
    assert [c.claim_id for c in world.model.active_claims("employer")] == [new.claim_id]


def test_enough_weak_evidence_against_a_fact_closes_it_and_leaves_the_slot_empty(world):
    old = employer(world, "Globant", day=0)
    for day in range(1, 8):  # observed evidence is worth 0.5: it takes more than four days to get below 0.4
        world.clock.day(day)
        world.model.contradict("employer", "Globant", OBSERVED, turn_id=world.turn())
        old = world.model.get(old.claim_id)
        if old.status is not ClaimStatus.ACTIVE:
            break
    assert old.status is ClaimStatus.SUPERSEDED and old.confidence < 0.4
    assert world.model.active_claims("employer") == []  # nothing replaced it: the person has not said


def test_going_back_to_an_earlier_value_is_a_new_claim_and_the_slot_still_holds_one(world):
    first = employer(world, "Globant", day=0)
    employer(world, "Acme", day=10)
    back = employer(world, "Globant", day=20)
    assert back.claim_id != first.claim_id and ab(back) == (2.0, 1.0)
    assert [c.value for c in world.model.active_claims("employer")] == ["Globant"]
    assert len(world.model.all_claims("employer")) == 3


def test_a_key_that_holds_many_values_keeps_them_all_and_a_slot_is_kept_per_context(world):
    for value in ("hiking", "chess"):
        world.model.observe("interested in", value, USER, turn_id=world.turn())
    assert {c.value for c in world.model.active_claims("interested in")} == {"hiking", "chess"}
    for city, context in (("Pune", ""), ("Lisbon", "when working remotely")):
        world.model.observe("residence_city", city, USER, turn_id=world.turn(), context=context)
    assert {c.value for c in world.model.active_claims("residence_city")} == {"Pune", "Lisbon"}


def test_exclusive_can_be_set_by_the_caller_either_way(world):
    for name in ("Globant", "Acme"):
        world.model.observe("employer", name, USER, turn_id=world.turn(), exclusive=False)  # two jobs at once
    assert {c.value for c in world.model.active_claims("employer")} == {"Globant", "Acme"}
    world.model.observe("favourite_editor", "vim", USER, turn_id=world.turn(), exclusive=True)
    world.model.observe("favourite_editor", "emacs", USER, turn_id=world.turn(), exclusive=True)
    assert [c.value for c in world.model.active_claims("favourite_editor")] == ["emacs"]


def test_the_database_never_holds_two_active_values_of_a_slot(world):
    employer(world, "Globant", day=0)
    db = world.model.store.connection
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO person_claims (claim_id, key, value, exclusive, layer, alpha, beta, created_at, "
                   "updated_at) VALUES ('second', 'employer', 'Acme', 1, 'current', 1, 1, 0, 0)")
    assert [c.value for c in world.model.active_claims("employer")] == ["Globant"]


def test_a_failed_replacement_leaves_the_old_claim_active(world):
    old = employer(world, "Globant", day=0)
    with pytest.raises(NotFound):
        world.model.observe("employer", "Acme", USER, turn_id="no-such-turn")
    assert world.model.get(old.claim_id).status is ClaimStatus.ACTIVE and world.model.get(old.claim_id).replaced_by is None


def test_a_derived_fact_outlives_the_conversation_it_came_from(world):
    claim = employer(world, "Globant", day=0)
    world.turns.delete_conversation("c1")  # the person deletes the conversation
    assert all(t.text == "" for t in world.turns.list("c1"))
    assert [c.claim_id for c in world.model.active_claims("employer")] == [claim.claim_id]
    assert all(e.source_text_expired for e in world.model.evidence(claim.claim_id))  # the words are gone, the fact stays
    assert world.model.get(claim.claim_id).value == "Globant"


# --- the 5-minute timestamp rule ------------------------------------------------------------------------------------------


def test_evidence_up_to_five_minutes_ahead_is_accepted_and_anything_later_is_refused(world):
    ten = T0
    world.clock.now = ten
    minute = 60_000
    accepted = world.model.observe(KEY, "a", USER, turn_id=world.turn(), at=ten + 3 * minute)  # 10:03 at 10:00
    edge = world.model.observe(KEY, "b", USER, turn_id=world.turn(), at=ten + 5 * minute)  # exactly 5 minutes
    assert accepted.status is edge.status is ClaimStatus.ACTIVE
    for late in (ten + 5 * minute + 1, ten + 10 * minute):  # 10:05:00.001 and 10:10
        with pytest.raises(RuleViolation, match="future"):
            world.model.observe(KEY, "c", USER, turn_id=world.turn(), at=late)
    assert {c.value for c in world.model.active_claims(KEY)} == {"a", "b"}


def test_an_accepted_future_time_counts_as_now_never_as_newer(world):
    now = T0
    world.clock.now = now
    claim = world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=now + 4 * 60_000, transient=True)
    row = world.model.evidence(claim.claim_id)[0]
    assert (claim.created_at, claim.updated_at, row.at) == (now, now, now)
    assert claim.expires_at == now + TRANSIENT_LIFETIME_MS  # not 4 minutes longer


def test_a_time_just_past_midnight_but_within_the_tolerance_counts_for_today(world):
    midnight = (T0 // DAY_MS + 1) * DAY_MS
    world.clock.now = midnight - 2 * 60_000  # 23:58
    claim = world.model.observe(KEY, VALUE, USER, turn_id=world.turn(), at=midnight + 2 * 60_000)  # 00:02 tomorrow
    assert world.model.evidence(claim.claim_id)[0].day == day_of(midnight - 1)  # still today
    again = world.model.observe(KEY, VALUE, USER, turn_id=world.turn())  # same day, same source: counts once
    assert ab(again) == (2.0, 1.0)


def test_the_time_rule_only_judges_the_timestamp_not_what_the_evidence_says(world):
    # nothing in the person model reads project status; a timestamp is the time something was recorded
    # (ongoing activities, spec 09 section 9a, are a separate part of the package and are not claims)
    source = "\n".join(Path("src/eq_person", name).read_text(encoding="utf-8")
                       for name in ("model.py", "repo.py", "service.py"))
    assert "project" not in source.lower() and "complete" not in source.lower()


# --- reviewer's follow-ups: replays, mixed calls, sweep by clock, fixed kind ---------------------------------------------


def test_an_old_statement_processed_late_cannot_replace_a_newer_value(world):
    employer(world, "Globant", day=0)
    old_time = world.clock.now + DAY_MS
    employer(world, "Initech", day=29)
    with pytest.raises(RuleViolation, match="older"):
        world.model.observe("employer", "Globant", USER, turn_id=world.turn(), at=old_time)
    assert [c.value for c in world.model.active_claims("employer")] == ["Initech"]


def test_a_passing_state_cannot_hold_a_one_value_slot(world):
    old = employer(world, "Globant", day=0)
    with pytest.raises(RuleViolation, match="passing state"):
        world.model.observe("employer", "Acme", USER, turn_id=world.turn(), transient=True)
    assert [c.claim_id for c in world.model.active_claims("employer")] == [old.claim_id]


def test_mixing_slot_and_non_slot_calls_on_one_key_is_refused(world):
    world.model.observe("hobby", "chess", USER, turn_id=world.turn(), exclusive=True)
    with pytest.raises(RuleViolation, match="one value"):
        world.model.observe("hobby", "hiking", USER, turn_id=world.turn(), exclusive=False)
    world.model.observe("mood_note", "calm", USER, turn_id=world.turn(), exclusive=False)
    with pytest.raises(RuleViolation, match="different kind"):
        world.model.observe("mood_note", "calm", USER, turn_id=world.turn(), exclusive=True)


def test_a_lasting_claim_cannot_be_re_sent_as_a_passing_state(world):
    world.see(USER, 0)
    with pytest.raises(RuleViolation, match="different kind"):
        world.see(USER, 1, transient=True)
    assert world.model.active_claims()[0].expires_at is None


def test_backdated_evidence_does_not_revive_a_hidden_passing_state(world):
    claim = world.see(USER, 0, transient=True)
    world.clock.now += 3 * DAY_MS  # the 48 hours are over
    assert world.model.active_claims() == []
    world.model.observe(KEY, "something else", USER, turn_id=world.turn(), at=T0, transient=True)
    assert world.model.get(claim.claim_id).status is ClaimStatus.EXPIRED


def test_the_database_fixes_whether_a_claim_is_passing_or_one_value(world):
    claim = world.see(USER, 0)
    db = world.model.store.connection
    for column in ("transient", "exclusive"):
        with pytest.raises(sqlite3.DatabaseError):
            db.execute(f"UPDATE person_claims SET {column} = 1 WHERE claim_id = ?", (claim.claim_id,))


def test_only_the_persons_own_earlier_words_block_a_backdated_statement(world):
    employer(world, "Globant", day=0)
    world.clock.day(10)
    holder = world.model.get(world.model.active_claims("employer")[0].claim_id)
    employer(world, "Acme", OBSERVED)  # a weaker contradiction at day 10 moves updated_at but is not the person's words
    backdated = world.clock.now - 5 * DAY_MS  # said on day 5, processed late
    new = world.model.observe("employer", "Initech", USER, turn_id=world.turn(), at=backdated)
    assert world.model.get(holder.claim_id).status is ClaimStatus.SUPERSEDED
    assert [c.claim_id for c in world.model.active_claims("employer")] == [new.claim_id]


def test_a_holder_in_another_context_does_not_block_a_slot_value(world):
    employer(world, "Globant", day=0)
    side = world.model.observe("employer", "Freelance", USER, turn_id=world.turn(), context="side work", exclusive=True)
    assert side.status is ClaimStatus.ACTIVE
    assert {c.value for c in world.model.active_claims("employer")} == {"Globant", "Freelance"}
