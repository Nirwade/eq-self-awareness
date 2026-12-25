"""T-S2-04: the turn log, retention setting, expiry job and pinned conversations (file 08 section 6, D-076)."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from old_files import write_no_lineage

from eq_memory import migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    ErasedReason,
    EvidenceKind,
    EvidenceRole,
    Kind,
    Namespace,
    NotFound,
    Retention,
    RuleViolation,
    SourceType,
    Strength,
    TurnRole,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.sqlite_store import check_audit
from eq_memory.turns import (
    DAY_MS,
    DEFAULT_RETENTION_DAYS,
    RETENTION_KEY,
    ConfirmationRequired,
    TurnLog,
)

T0 = 1_800_000_000_000
NS = Namespace("shashi")
OTHER = Namespace("shashi", "work")


class Clock:
    def __init__(self, now: int = T0) -> None:
        self.now = now

    def __call__(self) -> int:
        return self.now

    def days(self, n: float) -> None:
        self.now += int(n * DAY_MS)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def log(tmp_path, clock):
    opened = TurnLog.open(tmp_path, NS, clock)
    yield opened
    opened.close()


def say(log, conv="c1", text="hello there", turn_id=None, at=None, role=TurnRole.USER):
    return log.add_turn(conv, role, text, turn_id=turn_id, at=at)


def db_file(tmp_path, ns=NS):
    return tmp_path / ns.user_id / f"{ns.memory_space}.db"


# --- storing turns -------------------------------------------------------------


def test_a_turn_is_stored_with_its_day_and_keeps_its_text(log):
    turn = say(log, text="I moved to Lisbon", turn_id="t1", at=T0)
    assert (turn.retention, turn.erased_at, turn.erased_reason) == (Retention.KEEP, None, None)
    assert log.get("t1").text == "I moved to Lisbon"
    assert log.get("t1").day == "2027-01-15"
    assert [t.turn_id for t in log.list("c1")] == ["t1"]


def test_turns_come_back_in_time_order_and_empty_input_is_refused(log):
    say(log, turn_id="b", at=T0 + 2000)
    say(log, turn_id="a", at=T0 + 1000)
    assert [t.turn_id for t in log.list("c1")] == ["a", "b"]
    for bad in ("", "   "):
        with pytest.raises(RuleViolation):
            log.add_turn("c1", TurnRole.USER, bad)
    with pytest.raises(RuleViolation):
        log.add_turn(" ", TurnRole.USER, "text")
    with pytest.raises(NotFound):
        log.get("nope")


def test_repeating_a_turn_id_returns_the_first_and_never_a_different_text(log):
    first = say(log, text="same", turn_id="t1")
    assert say(log, text="same", turn_id="t1") == first
    with pytest.raises(RuleViolation, match="different text"):
        say(log, text="other", turn_id="t1")
    assert len(log.list("c1")) == 1


# --- the four retention states ---------------------------------------------------


def test_redacting_keeps_the_turn_but_replaces_its_text(log):
    say(log, text="call me on 555-0100", turn_id="t1")
    turn = log.redact("t1", "call me on [number removed]")
    assert (turn.retention, turn.text) == (Retention.REDACTED, "call me on [number removed]")
    with pytest.raises(RuleViolation):
        log.redact("t1", "  ")


def test_erasing_a_turn_empties_the_text_and_keeps_the_row(log, clock):
    say(log, text="secret words", turn_id="t1", at=T0)
    clock.days(1)
    turn = log.erase_turn("t1")
    assert (turn.text, turn.retention, turn.erased_reason) == ("", Retention.ERASED, ErasedReason.USER)
    assert turn.erased_at == clock.now
    assert (turn.turn_id, turn.conv_id, turn.role, turn.at, turn.day) == ("t1", "c1", TurnRole.USER, T0, "2027-01-15")
    assert log.erase_turn("t1") == turn  # again: nothing new
    with pytest.raises(NotFound):
        log.erase_turn("missing")
    with pytest.raises(RuleViolation, match="already erased"):
        log.redact("t1", "text")


def test_erased_text_does_not_come_back_by_adding_the_turn_again(log):
    say(log, text="secret words", turn_id="t1")
    log.erase_turn("t1")
    again = say(log, text="secret words", turn_id="t1")
    assert again.text == "" and again.retention is Retention.ERASED
    assert log.get("t1").text == ""


def test_deleting_a_conversation_erases_all_its_text_at_once_even_when_pinned(log):
    for n in range(3):
        say(log, conv="gone", turn_id=f"g{n}")
    say(log, conv="stays", turn_id="s0")
    log.pin("gone")
    assert log.delete_conversation("gone") == 3
    turns = log.list("gone")
    assert [t.text for t in turns] == ["", "", ""]
    assert {t.erased_reason for t in turns} == {ErasedReason.CONVERSATION_DELETED}
    assert log.pinned() == []
    assert log.get("s0").text == "hello there"
    assert log.delete_conversation("gone") == 0


# --- the retention setting ---------------------------------------------------------


def test_the_default_is_90_days_and_it_can_be_changed(log):
    assert log.retention_days() == DEFAULT_RETENTION_DAYS == 90
    assert log.set_retention_days(180) == 0
    assert log.retention_days() == 180
    assert log.set_retention_days(7) == 0 and log.retention_days() == 7
    assert log.set_retention_days(365) == 0 and log.retention_days() == 365


@pytest.mark.parametrize("bad", [6, 366, 0, -5, 12.5, "30", None, True])
def test_a_retention_outside_7_to_365_or_not_a_whole_number_is_refused(log, bad):
    with pytest.raises(RuleViolation):
        log.set_retention_days(bad)
    assert log.retention_days() == 90


@pytest.mark.parametrize("raw", ["6", "366", "", "abc", "30.5", "-30", "0030", "1e2", "99999"])
def test_the_database_itself_refuses_a_bad_retention_value(log, raw):
    with pytest.raises(sqlite3.IntegrityError, match="retention must be"):
        log.store.put_setting(RETENTION_KEY, raw)
    assert log.retention_days() == 90
    with pytest.raises(sqlite3.IntegrityError, match="retention must be"):
        log.store._db.execute("INSERT INTO settings VALUES (?, ?)", (RETENTION_KEY, raw))


def test_the_database_accepts_a_valid_value_and_other_settings_are_free(log):
    log.store.put_setting(RETENTION_KEY, "030")
    assert log.retention_days() == 30
    log.store.put_setting("something_else", "whatever")
    assert log.store.get_setting("something_else") == "whatever"


# --- the expiry job ------------------------------------------------------------------


def test_expiry_erases_text_older_than_the_setting_and_keeps_the_rows(log, clock):
    say(log, turn_id="old", text="old words", at=T0 - 91 * DAY_MS)
    say(log, turn_id="new", text="new words", at=T0 - 89 * DAY_MS)
    assert log.run_expiry() == 1
    old, new = log.get("old"), log.get("new")
    assert (old.text, old.retention, old.erased_reason, old.erased_at) == ("", Retention.EXPIRED,
                                                                          ErasedReason.RETENTION, T0)
    assert (old.turn_id, old.conv_id, old.role, old.at, old.day) == ("old", "c1", TurnRole.USER,
                                                                      T0 - 91 * DAY_MS, "2026-10-16")
    assert (new.text, new.retention) == ("new words", Retention.KEEP)
    assert log.run_expiry() == 0  # nothing more to do


def test_a_turn_exactly_as_old_as_the_setting_is_not_older_than_it(log):
    say(log, turn_id="edge", at=T0 - 90 * DAY_MS)
    say(log, turn_id="past", at=T0 - 90 * DAY_MS - 1)
    assert log.run_expiry() == 1
    assert log.get("edge").retention is Retention.KEEP
    assert log.get("past").retention is Retention.EXPIRED


def test_redacted_turns_expire_too(log):
    say(log, turn_id="r", at=T0 - 100 * DAY_MS)
    log.redact("r", "short version")
    assert log.run_expiry() == 1 and log.get("r").text == ""


def test_the_job_runs_at_startup_when_due_and_then_at_most_once_a_day(tmp_path, clock):
    first = TurnLog.open(tmp_path, NS, clock)
    say(first, turn_id="old", at=T0 - 200 * DAY_MS)
    first.close()  # the first open already ran the job on an empty log: it is not due again for a day
    again = TurnLog.open(tmp_path, NS, clock)
    assert again.get("old").retention is Retention.KEEP  # started within the day: not run
    assert again.run_expiry_if_due() is None
    again.close()
    clock.days(1)
    daily = TurnLog.open(tmp_path, NS, clock)  # a day later, at startup
    assert daily.get("old").retention is Retention.EXPIRED
    say(daily, turn_id="soon", at=clock.now - 91 * DAY_MS)
    clock.days(0.5)
    assert daily.run_expiry_if_due() is None and daily.get("soon").retention is Retention.KEEP
    clock.days(0.6)  # while the app stays open and idle, the next day's call runs it
    assert daily.run_expiry_if_due() == 1 and daily.get("soon").retention is Retention.EXPIRED
    daily.close()


def test_a_clock_that_moved_backwards_does_not_block_the_job(log, clock):
    log.run_expiry()
    clock.now -= 5 * DAY_MS
    assert log.run_expiry_if_due() == 0  # ran (returned a count), not skipped


def test_the_job_is_logged_with_counts_only_never_with_text(tmp_path, clock):
    log = TurnLog.open(tmp_path, NS, clock)
    say(log, turn_id="old", text="my private diagnosis is rare", at=T0 - 100 * DAY_MS)
    log.run_expiry()
    log.erase_turn("old")
    rows = log.store.list_audit()
    assert "turns_expired" in {r.action for r in rows}
    assert not any("diagnosis" in f"{r.action} {r.reason}" for r in rows)
    log.close()
    assert check_audit(db_file(tmp_path)) is None


# --- pinned conversations ----------------------------------------------------------------


def test_a_pinned_conversation_keeps_its_text_and_unpinning_lets_it_expire(log):
    say(log, conv="keep", turn_id="k", at=T0 - 400 * DAY_MS)
    say(log, conv="drop", turn_id="d", at=T0 - 400 * DAY_MS)
    assert log.pin("keep") is True and log.pin("keep") is False
    assert log.pinned() == ["keep"]
    assert log.run_expiry() == 1
    assert log.get("k").retention is Retention.KEEP and log.get("d").retention is Retention.EXPIRED
    assert log.unpin("keep") is True and log.unpin("keep") is False
    assert log.run_expiry() == 1 and log.get("k").retention is Retention.EXPIRED
    with pytest.raises(RuleViolation):
        log.pin(" ")


def test_pinned_turns_are_not_counted_when_shortening(log):
    say(log, conv="keep", at=T0 - 20 * DAY_MS)
    log.pin("keep")
    assert log.would_erase(7) == 0
    assert log.set_retention_days(7) == 0 and log.get(log.list("keep")[0].turn_id).text == "hello there"


# --- shortening asks first ------------------------------------------------------------------


def test_shortening_needs_the_count_to_be_confirmed_and_changes_nothing_before(log):
    for n in range(3):
        say(log, turn_id=f"t{n}", at=T0 - (40 + n) * DAY_MS)
    say(log, turn_id="young", at=T0 - 5 * DAY_MS)
    assert log.would_erase(30) == 3
    with pytest.raises(ConfirmationRequired) as asked:
        log.set_retention_days(30)
    assert asked.value.count == 3 and "3 turn" in str(asked.value)
    for wrong in (0, 2, 4, None):
        with pytest.raises(ConfirmationRequired):
            log.set_retention_days(30, confirm_erasing=wrong)
    assert log.retention_days() == 90
    assert all(log.get(f"t{n}").text for n in range(3))  # nothing erased, nothing changed
    assert "retention_changed" not in {r.action for r in log.store.list_audit()}


def test_confirming_the_count_changes_the_setting_and_erases_those_turns_now(log):
    for n in range(3):
        say(log, turn_id=f"t{n}", at=T0 - (40 + n) * DAY_MS)
    say(log, turn_id="young", at=T0 - 5 * DAY_MS)
    assert log.set_retention_days(30, confirm_erasing=3) == 3
    assert log.retention_days() == 30
    assert [log.get(f"t{n}").retention for n in range(3)] == [Retention.EXPIRED] * 3
    assert log.get("young").retention is Retention.KEEP
    assert "retention_changed" in {r.action for r in log.store.list_audit()}


def test_shortening_that_erases_nothing_needs_no_confirmation(log):
    say(log, turn_id="young", at=T0 - 5 * DAY_MS)
    assert log.set_retention_days(30) == 0 and log.retention_days() == 30


def test_the_count_is_checked_again_when_it_changed_since_it_was_shown(log, clock):
    say(log, turn_id="a", at=T0 - 31 * DAY_MS)
    assert log.would_erase(30) == 1
    say(log, turn_id="b", at=T0 - 32 * DAY_MS)  # one more is now old enough
    with pytest.raises(ConfirmationRequired) as asked:
        log.set_retention_days(30, confirm_erasing=1)
    assert asked.value.count == 2


def test_lengthening_never_needs_confirmation_and_never_brings_text_back(log):
    say(log, turn_id="old", at=T0 - 100 * DAY_MS)
    log.run_expiry()
    assert log.set_retention_days(365) == 0
    assert log.get("old").text == "" and log.get("old").retention is Retention.EXPIRED
    assert log.run_expiry() == 0


# --- the database keeps the rules even if the code does not ---------------------------------


def test_the_database_refuses_to_delete_overwrite_or_bring_back_turn_text(log):
    say(log, turn_id="t1", text="words")
    say(log, turn_id="t2", text="more words")
    log.erase_turn("t2")
    db = log.store._db
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM turns WHERE turn_id = 't1'")
    with pytest.raises(sqlite3.IntegrityError, match="never overwritten"):
        db.execute("INSERT OR REPLACE INTO turns (turn_id, conv_id, role, text, at, day) "
                   "VALUES ('t1', 'c1', 'user', 'changed', 1, '1970-01-01')")
    with pytest.raises(sqlite3.IntegrityError, match="does not come back"):
        db.execute("UPDATE turns SET text = 'back', retention = 'keep', erased_at = NULL, "
                   "erased_reason = NULL WHERE turn_id = 't2'")
    with pytest.raises(sqlite3.IntegrityError, match="keeps its id"):
        db.execute("UPDATE turns SET at = 5 WHERE turn_id = 't1'")
    assert (log.get("t1").text, log.get("t2").text) == ("words", "")


@pytest.mark.parametrize("statement", [
    "UPDATE turns SET retention = 'expired' WHERE turn_id = 't1'",  # empty-text rule: text is not empty
    "UPDATE turns SET text = '', retention = 'expired', erased_at = 1, erased_reason = 'user' WHERE turn_id = 't1'",
    "UPDATE turns SET text = '', retention = 'erased', erased_at = 1, erased_reason = 'retention' WHERE turn_id = 't1'",
    "UPDATE turns SET retention = 'gone' WHERE turn_id = 't1'",
    "UPDATE turns SET erased_reason = 'user' WHERE turn_id = 't1'",
])
def test_the_database_refuses_inconsistent_retention_states(log, statement):
    say(log, turn_id="t1")
    with pytest.raises(sqlite3.IntegrityError):
        log.store._db.execute(statement)
    assert log.get("t1").retention is Retention.KEEP


def test_a_failed_confirmation_leaves_the_log_exactly_as_it_was(log):
    say(log, turn_id="t1", at=T0 - 50 * DAY_MS)
    before = log.store._db.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    with pytest.raises(ConfirmationRequired):
        log.set_retention_days(30)
    assert log.store._db.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before
    assert not log.store._db.in_transaction


# --- memories do not depend on their source turn's text (D-076 items 5, 6 and 7) ---------------


def open_search(tmp_path, clock):
    return MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")


def test_a_memory_still_works_after_its_source_turn_text_expires(tmp_path, clock):
    search = open_search(tmp_path, clock)
    turns = TurnLog(search.store, clock)
    turn = turns.add_turn("c1", TurnRole.USER, "yeah I switched to night shifts at the hospital last March",
                          turn_id="t1", at=T0 - 100 * DAY_MS)
    fact = "Shashi works night shifts at the hospital, since March"
    memory = search.add_memory(fact, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN, source_ref=turn.turn_id)
    belief = search.add_memory("Shashi prefers working at night", Kind.SEMANTIC, SourceType.AI_INFERENCE,
                               Actor.SYSTEM)
    search.memory.link_evidence(belief.memory_id, memory.memory_id, EvidenceRole.SUPPORTS,
                                EvidenceKind.OBSERVED, Strength.STRONG, Actor.SYSTEM)
    assert turns.memory_source_text_expired(memory.memory_id) is False
    before = search.memory.get(memory.memory_id)
    versions_before = search.store.list_versions(memory.memory_id)
    evidence_before = search.store.evidence_for(belief.memory_id)
    asks = ["night shifts at the hospital", "when did the person start working nights"]
    answers_before = [[h.record.content for h in search.search(q, 5, now_ms=T0)] for q in asks]

    assert turns.run_expiry() == 1
    assert turns.get("t1").text == ""

    assert turns.memory_source_text_expired(memory.memory_id) is True  # the flag is derived, not stored twice
    assert search.memory.get(memory.memory_id) == before  # untouched: not removed, weakened or re-scored
    assert search.store.list_versions(memory.memory_id) == versions_before
    assert search.store.evidence_for(belief.memory_id) == evidence_before
    assert [[h.record.content for h in search.search(q, 5, now_ms=T0)] for q in asks] == answers_before
    assert fact in answers_before[0]
    assert search.memory.get(belief.memory_id).source_ref is None
    search.close()


def test_a_memory_text_stands_on_its_own_and_nothing_in_the_database_points_at_the_turn_text(tmp_path, clock):
    search = open_search(tmp_path, clock)
    turns = TurnLog(search.store, clock)
    turns.add_turn("c1", TurnRole.USER, "my sister Ana lives in Porto now", turn_id="t1")
    memory = search.add_memory("Shashi's sister Ana lives in Porto", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN,
                               source_ref="t1")
    turns.erase_turn("t1")
    assert turns.source_text_expired("t1") is True  # erased by the person counts as gone too
    assert [h.record.content for h in search.search("where does Ana live", 3, now_ms=T0)] == [memory.content]
    assert "Ana" in memory.content and "Porto" in memory.content and "t1" not in memory.content
    foreign = search.store._db.execute("PRAGMA foreign_key_list(memories)").fetchall()
    assert foreign == []  # no link from a memory to a turn that could lose it
    search.close()


def test_the_source_flag_is_false_for_sources_that_are_not_turns(tmp_path, clock):
    search = open_search(tmp_path, clock)
    turns = TurnLog(search.store, clock)
    turns.add_turn("c1", TurnRole.USER, "text", turn_id="t1")
    for ref in (None, "", "a-document.pdf", "t1"):
        assert turns.source_text_expired(ref) is False
    plain = search.add_memory("A plain fact", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
    assert turns.memory_source_text_expired(plain.memory_id) is False
    with pytest.raises(NotFound):
        turns.memory_source_text_expired("mem_missing")
    search.close()


def test_deleting_a_memory_does_not_depend_on_turn_text_and_turn_erasure_does_not_delete_memories(tmp_path, clock):
    search = open_search(tmp_path, clock)
    turns = TurnLog(search.store, clock)
    turns.add_turn("c1", TurnRole.USER, "I like green tea", turn_id="t1")
    memory = search.add_memory("Shashi likes green tea", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN,
                               source_ref="t1")
    turns.delete_conversation("c1")
    assert search.memory.get(memory.memory_id).content == "Shashi likes green tea"
    search.close()


# --- areas, upgrades ---------------------------------------------------------------------------------


def test_two_memory_areas_keep_separate_turns_settings_and_pins(tmp_path, clock):
    mine = TurnLog.open(tmp_path, NS, clock)
    work = TurnLog.open(tmp_path, OTHER, clock)
    say(mine, turn_id="same", text="mine only")
    say(work, turn_id="same", text="work only")
    mine.pin("c1")
    mine.set_retention_days(30)
    assert work.get("same").text == "work only" and mine.get("same").text == "mine only"
    assert work.pinned() == [] and work.retention_days() == 90
    work.delete_conversation("c1")
    assert mine.get("same").text == "mine only"
    mine.close()
    work.close()


def test_a_database_from_the_previous_release_upgrades_and_keeps_its_memories(tmp_path, clock):
    old = tmp_path / "sql"
    old.mkdir()
    for path in migrations.FOLDER.glob("*.sql"):
        if int(path.name[:4]) < 7:
            shutil.copy(path, old / path.name)
    real = migrations.FOLDER
    migrations.FOLDER = old
    patch = pytest.MonkeyPatch()
    write_no_lineage(patch)
    try:
        search = open_search(tmp_path, clock)
        memory = search.add_memory("Shashi likes green tea", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
        assert migrations.version_of(search.store._db) == 6
        with pytest.raises(sqlite3.OperationalError):
            search.store._db.execute("SELECT * FROM turns")
        search.close()
    finally:
        migrations.FOLDER = real
        patch.undo()
    log = TurnLog.open(tmp_path, NS, clock)
    assert migrations.version_of(log.store._db) == migrations.latest_version() >= 7
    assert log.store.get(memory.memory_id).content == "Shashi likes green tea"
    assert log.retention_days() == 90 and log.list("c1") == []
    say(log, turn_id="t1")
    assert len(migrations.list_backups(db_file(tmp_path))) >= 1  # the upgrade took a backup first
    log.close()
    assert check_audit(db_file(tmp_path)) is None


def test_the_log_opens_even_when_the_expiry_job_fails(tmp_path, clock, monkeypatch):
    def boom(self, now=None):
        raise RuntimeError("job failed")

    monkeypatch.setattr(TurnLog, "run_expiry_if_due", boom)
    with pytest.raises(RuntimeError):
        TurnLog.open(tmp_path, NS, clock)
    with closing(sqlite3.connect(db_file(tmp_path))) as db:  # the store was closed: no lock is left behind
        db.execute("BEGIN IMMEDIATE")
        db.execute("ROLLBACK")
    monkeypatch.undo()
    TurnLog.open(tmp_path, NS, clock).close()


def test_turns_py_holds_no_sql():
    from eq_memory import turns as module

    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "SELECT " not in source and "UPDATE " not in source and "DELETE " not in source


# --- review follow-ups ---------------------------------------------------------------------------------


def audit_text(log) -> str:
    return " | ".join(f"{r.action} {r.reason}" for r in log.store.list_audit())


def test_redacting_and_erasing_leave_a_record_without_any_text(log):
    say(log, turn_id="t1", text="my rare diagnosis is X")
    log.redact("t1", "my rare condition is Y")
    log.erase_turn("t1")
    rows = audit_text(log)
    assert "turn_redacted t1" in rows and "turn_erased t1" in rows
    assert "diagnosis" not in rows and "condition" not in rows


def test_deleting_a_conversation_also_erases_redacted_turns(log):
    say(log, conv="c9", turn_id="a")
    say(log, conv="c9", turn_id="b")
    log.redact("b", "shortened")
    assert log.delete_conversation("c9") == 2
    assert [t.text for t in log.list("c9")] == ["", ""]
    assert "conversation_erased c9 2 turn(s)" in audit_text(log)


def test_the_count_shown_is_exactly_what_the_job_then_erases(log):
    for offset in (-1, 0, 1):
        say(log, turn_id=f"t{offset}", at=T0 - 30 * DAY_MS + offset)
    shown = log.would_erase(30)
    assert log.set_retention_days(30, confirm_erasing=shown) == shown == 1
    assert log.get("t-1").retention is Retention.EXPIRED and log.get("t0").retention is Retention.KEEP


@pytest.mark.parametrize("statement", [
    "INSERT INTO turns (turn_id, conv_id, role, text, at, day) VALUES ('x', 'c1', 'robot', 't', 1, 'd')",
    "INSERT INTO turns (turn_id, conv_id, role, text, at, day) VALUES ('x', '', 'user', 't', 1, 'd')",
    "INSERT INTO turns (turn_id, conv_id, role, text, at, day) VALUES ('x', 'c1', 'user', 't', -1, 'd')",
    "INSERT INTO pinned_conversations VALUES ('', 1)",
    "UPDATE settings SET value = '5' WHERE key = 'conversation_text_retention_days'",
])
def test_the_database_refuses_other_bad_rows_and_a_bad_setting_update(log, statement):
    log.set_retention_days(30)
    with pytest.raises(sqlite3.IntegrityError):
        log.store._db.execute(statement)
    assert log.retention_days() == 30 and log.list("c1") == []


def test_ids_and_times_are_checked_before_they_reach_the_permanent_audit_log(log):
    for bad in ("", "  ", "has space", "new\nline", "x" * 129, "ünï", 5):
        with pytest.raises(RuleViolation):
            log.add_turn(bad, TurnRole.USER, "text")
        with pytest.raises(RuleViolation):
            log.add_turn("c1", TurnRole.USER, "text", turn_id=bad)
        with pytest.raises(RuleViolation):
            log.pin(bad)
    for bad_time in (-1, 10**18, True, 1.5):
        with pytest.raises(RuleViolation):
            log.add_turn("c1", TurnRole.USER, "text", at=bad_time)
    assert log.list("c1") == [] and log.pinned() == []


def test_true_is_not_a_confirmation_for_one_turn(log):
    say(log, turn_id="t1", at=T0 - 50 * DAY_MS)
    with pytest.raises(ConfirmationRequired):
        log.set_retention_days(30, confirm_erasing=True)
    assert log.get("t1").retention is Retention.KEEP


def test_adding_a_redacted_turn_again_returns_it_so_a_retry_works(log):
    say(log, turn_id="t1", text="original")
    redacted = log.redact("t1", "changed")
    assert say(log, turn_id="t1", text="original") == redacted


def test_deleting_a_conversation_with_a_free_text_id_writes_nothing_to_the_audit_log(log):
    before = len(log.store.list_audit())
    with pytest.raises(RuleViolation):
        log.delete_conversation("my password is hunter2 and my diagnosis is rare")
    assert len(log.store.list_audit()) == before
    assert log.delete_conversation("no-such-conversation") == 0  # a valid id with no turns is fine
