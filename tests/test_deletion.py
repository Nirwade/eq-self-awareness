"""T-S2-09: deleting a memory with a journal, layers, a sweep, and recovery after a crash at every step
(file 08 sections 7 and 10), and forgetting person claims that rest only on a deleted memory."""

import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from eq_memory import migrations
from eq_memory.delete import Deletion, Layer, fingerprints, matches_in
from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    JournalState,
    Kind,
    Namespace,
    RuleViolation,
    SourceType,
    Status,
    TurnRole,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import ClaimStatus, PersonModel
from eq_person import SourceType as Evidence

NS = Namespace("shashi")
TEXT = "Shashi keeps a blue kayak at Harmony Lake every summer"
OTHER = "The quarterly report is due at the end of the month"
CLAIM_WORDS = "Quillfeather Industries"


class Crash(Exception):
    """Stands in for the program stopping."""


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000_000

    def __call__(self) -> int:
        return self.now


def open_search(tmp_path, backend="turbovec"):
    return MemorySearch.open(tmp_path, NS, HashEmbedder(), backend)


def db_file(tmp_path):
    return tmp_path / "shashi" / "default.db" if (tmp_path / "shashi" / "default.db").exists() else next(
        (tmp_path / "shashi").glob("*.db"))


def add(search, text=TEXT):
    return search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)


def raw(path) -> bytes:
    return path.read_bytes()


def crash_at(step):
    def hook(name):
        if name == step:
            raise Crash(name)
    return hook


@pytest.fixture
def search(tmp_path):
    s = open_search(tmp_path)
    yield s
    s.close()


def journal(search, memory_id):
    return search.store.journal_for(memory_id)


# --- the normal path ---------------------------------------------------------------------------------------------------


def test_a_deletion_removes_the_words_everywhere_we_manage_and_ends_clean(tmp_path, search):
    record = add(search)
    add(search, OTHER)
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert result.state is JournalState.DONE and result.sweep == "clean"
    row = journal(search, record.memory_id)[0]
    assert (row.state, row.fingerprints, row.step) == (JournalState.DONE, (), 2 + 2)
    assert b"blue kayak" not in raw(db_file(tmp_path)) and b"Harmony Lake" not in raw(db_file(tmp_path))
    assert [h.record.memory_id for h in search.search("blue kayak Harmony Lake", k=5, user_initiated=True)
            if h.record.memory_id == record.memory_id] == []
    assert search.store.get(record.memory_id).status is Status.DELETED


def test_the_journal_never_holds_the_words_only_salted_hashes_and_none_after_it_ends(tmp_path, search):
    record = add(search)
    with pytest.raises(Crash):
        Deletion(search, after_step=crash_at("database")).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    row = journal(search, record.memory_id)[0]
    assert row.state is JournalState.STARTED and row.fingerprints
    stored = raw(db_file(tmp_path))
    for word in (b"kayak", b"Harmony", b"summer"):
        assert word not in stored
    Deletion(search).recover()
    assert journal(search, record.memory_id)[0].fingerprints == ()


def test_search_delete_goes_through_the_journal(search):
    record = add(search)
    search.delete(record.memory_id, Actor.HUMAN, DeleteReason.INCORRECT)
    assert [r.state for r in journal(search, record.memory_id)] == [JournalState.DONE]


def test_deleting_twice_does_not_add_a_second_journal_row(search):
    record = add(search)
    deletion = Deletion(search)
    deletion.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, idempotency_key="k1")
    again = deletion.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, idempotency_key="k1")
    assert again.journal_id is None and len(journal(search, record.memory_id)) == 1


def test_a_bad_reason_or_an_unknown_memory_changes_nothing(search):
    record = add(search)
    with pytest.raises(RuleViolation):
        Deletion(search).delete(record.memory_id, Actor.HUMAN, "because I felt like it")
    with pytest.raises(Exception, match="no-such"):
        Deletion(search).delete("no-such", Actor.HUMAN, DeleteReason.OUTDATED)
    assert search.store.get(record.memory_id).status is not Status.DELETED
    assert journal(search, record.memory_id) == []


def test_short_text_is_deleted_but_the_sweep_says_it_could_not_look(search):
    record = add(search, "ok yes")
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert result.state is JournalState.DONE and result.sweep.startswith("not run")


# --- a crash at every step ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("step", ["database", "vector_index", "backups"])
def test_a_crash_after_each_step_is_finished_at_the_next_start(tmp_path, step):
    first = open_search(tmp_path)
    record = add(first)
    add(first, OTHER)
    migrations.make_backup(db_file(tmp_path))  # an older copy that holds the words
    with pytest.raises(Crash):
        Deletion(first, after_step=crash_at(step)).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    # right after the crash, before any recovery: nothing returns the content
    hits = first.search("blue kayak Harmony Lake", k=5, user_initiated=True)
    assert record.memory_id not in {h.record.memory_id for h in hits}
    assert all("kayak" not in h.record.content for h in hits)
    assert first.store.journal_open() and first.store.get(record.memory_id).content == ""
    first.close()

    again = open_search(tmp_path)
    try:
        # opening the memory already finished the interrupted deletion
        assert again.store.journal_open() == [] and Deletion(again).recover() == []
        row = journal(again, record.memory_id)[0]
        assert (row.state, row.sweep, row.fingerprints) == (JournalState.DONE, "clean", ())
        assert again.store.journal_open() == []
        for path in [db_file(tmp_path), *migrations.list_backups(db_file(tmp_path))]:
            assert b"blue kayak" not in raw(path) and b"Harmony Lake" not in raw(path)
        assert Deletion(again).recover() == []  # nothing left to do, and doing it twice is harmless
    finally:
        again.close()


def test_a_crash_inside_the_database_step_leaves_the_memory_whole_and_no_journal(tmp_path, search, monkeypatch):
    record = add(search)

    def boom(slot_id):
        raise Crash("vector removal")

    monkeypatch.setattr(search.store, "delete_embedding", boom)
    with pytest.raises(Crash):
        Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    monkeypatch.undo()
    assert search.store.get(record.memory_id).content == TEXT
    assert search.store.get(record.memory_id).status is Status.ACTIVE
    assert journal(search, record.memory_id) == []
    assert [e.action for e in search.store.list_audit(record.memory_id)].count("deleted") == 0


def test_a_layer_that_fails_halfway_is_tried_again_by_recover(tmp_path, search):
    record = add(search)
    attempts = []

    def flaky(search_, record_):
        attempts.append(1)
        if len(attempts) == 1:
            raise Crash("cache")

    deletion = Deletion(search, layers=[Layer("cache", flaky)])
    with pytest.raises(Crash):
        deletion.delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert journal(search, record.memory_id)[0].step == 1
    assert deletion.recover() and len(attempts) == 2
    assert journal(search, record.memory_id)[0].state is JournalState.DONE


def test_layers_run_in_order_and_one_already_done_is_not_run_again(search):
    record = add(search)
    ran = []
    deletion = Deletion(search, layers=[Layer("a", lambda s, r: ran.append("a")),
                                        Layer("b", lambda s, r: ran.append("b"))])
    deletion.register(Layer("c", lambda s, r: ran.append("c")))
    with pytest.raises(ValueError):
        deletion.register(Layer("a", lambda s, r: None))
    deletion.delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert ran == ["a", "b", "c"]
    assert journal(search, record.memory_id)[0].step == 2 + 3

    second = add(search, OTHER)
    ran.clear()
    stop = Deletion(search, layers=[Layer("a", lambda s, r: ran.append("a")),
                                    Layer("b", lambda s, r: ran.append("b"))], after_step=crash_at("a"))
    with pytest.raises(Crash):
        stop.delete(second.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    stop._after = lambda name: None
    stop.recover()
    assert ran == ["a", "b"]  # a ran once before the stop; recovery ran only b


# --- the sweep ---------------------------------------------------------------------------------------------------------


def test_the_sweep_names_a_place_that_still_holds_the_words(tmp_path, monkeypatch, search):
    record = add(search)
    backup = migrations.make_backup(db_file(tmp_path))
    monkeypatch.setattr(migrations, "reconcile_backups", lambda path: None)  # the wipe fails everywhere
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert result.state is JournalState.NEEDS_REVIEW
    assert result.found_in == (f"backup {backup.name}",) and "found in: backup" in result.sweep
    row = journal(search, record.memory_id)[0]
    assert row.state is JournalState.NEEDS_REVIEW and row.fingerprints == ()  # a person looks at it, nothing loops
    assert search.store.journal_open() == []


def test_fingerprints_depend_on_the_salt_and_ignore_text_that_is_too_short():
    a = fingerprints([TEXT], "salt-one")
    assert a and a != fingerprints([TEXT], "salt-two")
    assert fingerprints(["two words"], "salt-one") == []
    assert fingerprints([TEXT, TEXT.upper()], "s") == fingerprints([TEXT], "s")  # case does not matter
    assert not any("kayak" in f for f in a)


def test_matching_finds_the_words_whatever_surrounds_them_and_nothing_else():
    wanted = set(fingerprints([TEXT], "s"))
    assert matches_in(f"xx {TEXT} yy".encode(), "s", wanted) >= 1
    assert matches_in(b"\x00\xffgarbage blue kayak and\x00 Harmony kayak", "s", wanted) == 0  # needs three in a row
    assert matches_in(OTHER.encode(), "s", wanted) == 0


# --- claims that rest only on a deleted memory -------------------------------------------------------------------------


def claim_on(search, clock, memory_id, value=CLAIM_WORDS):
    model = PersonModel(search.store, clock)
    return model, model.observe("employer", value, Evidence.USER_STATED, memory_id=memory_id)


def test_claims_resting_only_on_the_memory_are_listed_and_kept_by_default(tmp_path, search):
    clock = Clock()
    record = add(search)
    model, claim = claim_on(search, clock, record.memory_id)
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert result.claims_resting_only_on_it == (claim.claim_id,) and result.forgotten_claims == ()
    kept = model.get(claim.claim_id)
    assert kept.value == CLAIM_WORDS and kept.status is ClaimStatus.ACTIVE  # a derived fact outlives its source


def test_forgetting_the_claims_removes_their_words_from_the_live_file_and_keeps_the_record(tmp_path, search):
    clock = Clock()
    record = add(search)
    model, claim = claim_on(search, clock, record.memory_id)
    assert CLAIM_WORDS.encode() in raw(db_file(tmp_path))
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    assert result.forgotten_claims == (claim.claim_id,)
    gone = model.get(claim.claim_id)
    assert (gone.key, gone.value, gone.context, gone.status) == ("forgotten", "forgotten", "", ClaimStatus.RETRACTED)
    assert b"Quillfeather" not in raw(db_file(tmp_path))
    assert model.history(claim.claim_id)[-1].event.value == "retracted"
    assert len(model.evidence(claim.claim_id)) == 1  # ids stay: what was recorded about it, not its words
    assert model.active_claims() == []
    assert journal(search, record.memory_id)[0].forgot_claims is True


def test_a_claim_with_other_evidence_is_never_forgotten_with_the_memory(tmp_path, search):
    clock = Clock()
    record, other = add(search), add(search, OTHER)
    model, claim = claim_on(search, clock, record.memory_id)
    model.observe("employer", CLAIM_WORDS, Evidence.USER_STATED, memory_id=other.memory_id, at=clock.now + 1)
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    assert result.claims_resting_only_on_it == () and result.forgotten_claims == ()
    assert model.get(claim.claim_id).value == CLAIM_WORDS


def test_a_claim_resting_on_a_closed_state_is_forgotten_too(tmp_path, search):
    clock = Clock()
    record = add(search)
    model, old = claim_on(search, clock, record.memory_id)
    clock.now += 1000
    model.retract(old.claim_id, Actor.HUMAN)  # closed already
    Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    after = model.get(old.claim_id)
    assert after.value == "forgotten" and after.status is ClaimStatus.RETRACTED
    assert b"Quillfeather" not in raw(db_file(tmp_path))


def test_backups_forget_the_claim_words_too_and_still_open(tmp_path, search):
    clock = Clock()
    record = add(search)
    claim_on(search, clock, record.memory_id)
    backup = migrations.make_backup(db_file(tmp_path))
    assert CLAIM_WORDS.encode() in raw(backup)
    Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    assert b"Quillfeather" not in raw(backup)
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT value, status FROM person_claims").fetchone() == ("forgotten", "retracted")
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert {"person_claims_identity_fixed", "person_claims_closed_stays", "person_claims_no_delete"} <= names


def test_restoring_an_old_backup_does_not_bring_the_forgotten_words_back(tmp_path, monkeypatch):
    clock = Clock()
    first = open_search(tmp_path)
    record = add(first)
    claim_on(first, clock, record.memory_id)
    backup = migrations.make_backup(db_file(tmp_path))
    monkeypatch.setattr(migrations, "reconcile_backups", lambda path: None)  # this copy is not wiped by the delete
    Deletion(first).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    monkeypatch.undo()
    first.close()
    assert CLAIM_WORDS.encode() in raw(backup) and b"blue kayak" in raw(backup)
    migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert b"Quillfeather" not in raw(db_file(tmp_path)) and b"blue kayak" not in raw(db_file(tmp_path))
    again = open_search(tmp_path)
    try:
        assert again.store.get(record.memory_id).content == ""
    finally:
        again.close()


def test_deleting_a_conversation_turn_never_forgets_a_claim(tmp_path, search):
    # claims that cite a turn do not rest on a memory, so deleting memories cannot reach them
    clock = Clock()
    record = add(search)
    model = PersonModel(search.store, clock)
    TurnLog(search.store, clock).add_turn("c1", TurnRole.USER, "I work at Quillfeather Industries", turn_id="t1", at=clock.now)
    claim = model.observe("employer", CLAIM_WORDS, Evidence.USER_STATED, turn_id="t1")
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    assert result.claims_resting_only_on_it == ()
    assert model.get(claim.claim_id).value == CLAIM_WORDS


# --- the database refuses the wrong changes ----------------------------------------------------------------------------


def test_the_journal_is_append_only_and_a_finished_row_is_final(search):
    record = add(search)
    with pytest.raises(Crash):
        Deletion(search, after_step=crash_at("database")).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    db = search.store.connection
    row = journal(search, record.memory_id)[0]
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("DELETE FROM deletion_journal")
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE deletion_journal SET reason = 'expired' WHERE journal_id = ?", (row.journal_id,))
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE deletion_journal SET step = 0 WHERE journal_id = ?", (row.journal_id,))
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE deletion_journal SET state = 'done' WHERE journal_id = ?", (row.journal_id,))  # words kept
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("INSERT OR REPLACE INTO deletion_journal (journal_id, memory_id, reason, started_at, updated_at) "
                   "VALUES (?, ?, 'expired', 0, 0)", (row.journal_id, record.memory_id))
    Deletion(search).recover()
    for statement in ("UPDATE deletion_journal SET sweep = 'x'", "UPDATE deletion_journal SET state = 'started'"):
        with pytest.raises(sqlite3.DatabaseError):
            db.execute(statement)


def test_a_forgotten_claim_cannot_get_its_words_back_or_be_unforgotten(tmp_path, search):
    clock = Clock()
    record = add(search)
    model, claim = claim_on(search, clock, record.memory_id)
    Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED, forget_claims=True)
    db = search.store.connection
    for statement in ("UPDATE person_claims SET value = 'x'", "UPDATE person_claims SET forgotten_at = NULL",
                      "UPDATE person_claims SET status = 'active'", "UPDATE person_claims SET key = 'employer'"):
        with pytest.raises(sqlite3.DatabaseError):
            db.execute(statement)
    assert model.get(claim.claim_id).value == "forgotten"


def test_a_claim_cannot_be_blanked_without_being_marked_forgotten(tmp_path, search):
    clock = Clock()
    record = add(search)
    _, claim = claim_on(search, clock, record.memory_id)
    db = search.store.connection
    with pytest.raises(sqlite3.DatabaseError):
        db.execute("UPDATE person_claims SET value = 'forgotten' WHERE claim_id = ?", (claim.claim_id,))
    with pytest.raises(sqlite3.DatabaseError):  # marked forgotten but still holding the words
        db.execute("UPDATE person_claims SET forgotten_at = 1, status = 'retracted' WHERE claim_id = ?",
                   (claim.claim_id,))


def test_an_older_file_is_upgraded_to_the_journal_with_everything_kept(tmp_path):
    first = open_search(tmp_path)
    record = add(first)
    first.close()
    reopened = open_search(tmp_path)
    try:
        assert reopened.store.journal_open() == []
        assert reopened.store.get(record.memory_id).content == TEXT
        assert reopened.store.connection.execute("SELECT MAX(number) FROM migrations_applied").fetchone()[0] >= 9
    finally:
        reopened.close()


def test_the_backups_layer_alone_can_finish_the_wipe_when_the_first_try_failed(tmp_path, monkeypatch, search):
    record = add(search)
    backup = migrations.make_backup(db_file(tmp_path))
    real, calls = migrations.reconcile_backups, []

    def flaky(path):
        calls.append(1)
        if len(calls) == 1:
            return None  # the wipe at commit time failed (locked, disk full)
        return real(path)

    monkeypatch.setattr(migrations, "reconcile_backups", flaky)
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    assert len(calls) >= 2 and result.state is JournalState.DONE
    assert b"blue kayak" not in raw(backup)


def test_opening_the_memory_finishes_an_interrupted_deletion_and_a_failure_there_does_not_block_opening(
        tmp_path, monkeypatch):
    first = open_search(tmp_path)
    record = add(first)
    with pytest.raises(Crash):
        Deletion(first, after_step=crash_at("database")).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    first.close()

    def boom(self):
        raise OSError("disk full")

    monkeypatch.setattr(Deletion, "recover", boom)
    blocked = open_search(tmp_path)  # opens anyway
    assert blocked.store.journal_open() and blocked.store.get(record.memory_id).content == ""
    blocked.close()
    monkeypatch.undo()
    healed = open_search(tmp_path)
    try:
        assert healed.store.journal_open() == []
        assert journal(healed, record.memory_id)[0].state is JournalState.DONE
    finally:
        healed.close()


def test_a_stop_in_the_middle_of_wiping_a_backup_leaves_all_its_guards_and_a_retry_finishes(tmp_path):
    clock = Clock()
    first = open_search(tmp_path)
    record = add(first)
    _, claim = claim_on(first, clock, record.memory_id)
    backup = migrations.make_backup(db_file(tmp_path))
    first.close()
    with closing(sqlite3.connect(backup)) as db:
        before = sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'"))
    script = f"""
import os, sys
sys.path.insert(0, 'src')
from pathlib import Path
from eq_memory import migrations
real = migrations._wipe_claim
def stop_after_the_guards_are_off(db, claim_id):
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='person_claims' "
                              "AND name <> 'person_claims_no_delete'").fetchall():
        db.execute('DROP TRIGGER "' + name + '"')
    os._exit(9)
migrations._wipe_claim = stop_after_the_guards_are_off
migrations.apply_deletions(Path({str(backup)!r}), [], [{claim.claim_id!r}])
"""
    done = subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).parent.parent, check=False)
    assert done.returncode == 9
    with closing(sqlite3.connect(backup)) as db:
        after = sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'"))
    assert after == before  # the half-finished wipe was undone as a whole
    assert CLAIM_WORDS.encode() in raw(backup)
    migrations.apply_deletions(backup, [], [claim.claim_id])  # the retry finishes it
    assert b"Quillfeather" not in raw(backup)
    with closing(sqlite3.connect(backup)) as db:
        assert sorted(r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")) == before


def test_a_journal_file_that_vanishes_during_the_sweep_is_not_an_error(tmp_path, monkeypatch, search):
    record = add(search)
    real = type(search.store.path).read_bytes

    def vanishing(self):
        if self.name.endswith("-journal"):
            raise FileNotFoundError(self)
        return real(self)

    monkeypatch.setattr(type(search.store.path), "read_bytes", vanishing)
    monkeypatch.setattr(type(search.store.path), "exists", lambda self: True)
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert result.state is JournalState.DONE


def test_text_without_spaces_is_deleted_but_the_sweep_says_it_did_not_run(search):
    record = add(search, "週末は湖で青いカヤックに乗るのが好きです")
    result = Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert result.state is JournalState.DONE and result.sweep.startswith("not run")
    assert search.store.get(record.memory_id).content == ""


def test_a_deletion_another_connection_finished_meanwhile_is_not_an_error(search):
    record = add(search)
    def finish_it_elsewhere(name):
        if name == "backups":  # the other opener's recover() ends this row while we are still sweeping
            search.store.journal_finish(journal(search, record.memory_id)[0].journal_id, JournalState.DONE,
                                        "clean", 4, 1)

    result = Deletion(search, after_step=finish_it_elsewhere).delete(
        record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert result.state is JournalState.DONE and journal(search, record.memory_id)[0].sweep == "clean"
    assert len(journal(search, record.memory_id)) == 1


def test_a_recovery_that_got_further_meanwhile_is_not_overwritten_by_a_slower_deleter(search):
    record = add(search)
    jid_holder = []

    def another_opener_got_ahead(name):
        if name == "vector_index":
            jid_holder.append(journal(search, record.memory_id)[0].journal_id)
            search.store.journal_step(jid_holder[0], 4, 1)  # its recover() already ran past the backups layer

    result = Deletion(search, after_step=another_opener_got_ahead).delete(
        record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    assert result.state is JournalState.DONE
    assert journal(search, record.memory_id)[0].step == 2 + 2  # the final step, never lower than what it had reached


def test_the_journal_step_helper_never_goes_back_and_skips_finished_rows(search):
    record = add(search)
    Deletion(search).delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED)
    row = journal(search, record.memory_id)[0]
    search.store.journal_step(row.journal_id, 0, 5)  # a finished row: silently nothing
    assert journal(search, record.memory_id)[0] == row
