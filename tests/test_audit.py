"""T-S2-03: the audit log is append-only, hash chained and anchored (file 08 section 5)."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from eq_memory import audit, cli, migrations
from eq_memory.model import Actor, Kind, Namespace, SourceType
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore, check_audit

NS = Namespace("shashi")
TRIGGERS = {"audit_no_update", "audit_no_delete", "audit_append_only"}


def open_memory(tmp_path) -> MemoryService:
    return MemoryService(SqliteMemoryStore.open(tmp_path, NS))


def db_file(tmp_path) -> Path:
    return tmp_path / "shashi" / "personal.db"


def add(memory, text="Shashi likes cycling"):
    return memory.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)


def session(tmp_path, *texts) -> None:
    memory = open_memory(tmp_path)
    for text in texts:
        add(memory, text)
    memory.store.close()


def tamper(tmp_path, *statements) -> None:
    """What someone with another SQLite tool could do: lift the guards, change the log, put them back."""
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        guards = db.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'audit_log'").fetchall()
        for trigger in TRIGGERS:
            db.execute(f"DROP TRIGGER IF EXISTS {trigger}")
        for statement in statements:
            db.execute(statement)
        columns = [r[1] for r in db.execute("PRAGMA table_info(audit_log)")]
        for (sql,) in guards if "row_hash" in columns else []:
            db.execute(sql)


def test_the_triggers_exist_after_the_migration(tmp_path):
    db = open_memory(tmp_path).store._db
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert TRIGGERS <= names


@pytest.mark.parametrize("statement", [
    "UPDATE audit_log SET reason = 'x'",
    "DELETE FROM audit_log",
    "INSERT OR REPLACE INTO audit_log VALUES (1, 'm', 'a', 'human', 'r', 0, '', 'h')",
    "INSERT INTO audit_log (memory_id, action, actor, reason, at) VALUES ('m', 'a', 'human', 'r', 0)",
])
@pytest.mark.parametrize("recursive", [True, False])
def test_the_log_refuses_changes_from_any_connection(tmp_path, statement, recursive):
    session(tmp_path, "one")
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        db.execute(f"PRAGMA recursive_triggers = {int(recursive)}")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute(statement)
    assert check_audit(db_file(tmp_path)) is None


def test_every_row_links_to_the_one_before(tmp_path):
    session(tmp_path, "one", "two", "three")
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        rows = db.execute("SELECT prev_hash, row_hash FROM audit_log ORDER BY audit_id").fetchall()
    assert len(rows) >= 3 and rows[0][0] == audit.FIRST
    assert [prev for prev, _ in rows[1:]] == [own for _, own in rows[:-1]]
    assert check_audit(db_file(tmp_path)) is None


@pytest.mark.parametrize("statement, row", [
    ("UPDATE audit_log SET reason = 'nothing happened' WHERE audit_id = 2", 2),
    ("UPDATE audit_log SET actor = 'llm' WHERE audit_id = 1", 1),
    ("UPDATE audit_log SET at = at + 1 WHERE audit_id = 3", 3),
    ("DELETE FROM audit_log WHERE audit_id = 2", 3),
    ("INSERT INTO audit_log VALUES (99, 'm', 'deleted', 'human', 'r', 0, 'bad', 'bad')", 99),
])
def test_tampering_is_reported_at_the_first_broken_row(tmp_path, statement, row):
    session(tmp_path, "one", "two", "three")
    tamper(tmp_path, statement)
    assert check_audit(db_file(tmp_path)) == f"broken at audit row {row}"


def test_removing_the_newest_rows_is_caught_by_the_anchor(tmp_path):
    session(tmp_path, "one", "two", "three")
    anchor = audit.anchor_path(db_file(tmp_path))
    assert anchor.stat().st_mode & 0o777 == 0o444
    tamper(tmp_path, "DELETE FROM audit_log WHERE audit_id = 3")
    assert "anchor at audit row 3" in check_audit(db_file(tmp_path))


def test_a_later_session_does_not_move_the_anchor_past_a_cut_log(tmp_path):
    session(tmp_path, "one", "two")
    before = audit.read_anchor(db_file(tmp_path))
    tamper(tmp_path, "DELETE FROM audit_log WHERE audit_id = 2")
    session(tmp_path, "three", "four")
    assert audit.read_anchor(db_file(tmp_path)) == before
    assert "anchor" in check_audit(db_file(tmp_path))


def test_the_anchor_follows_normal_sessions_and_an_unreadable_one_is_reported(tmp_path):
    session(tmp_path, "one")
    first = audit.read_anchor(db_file(tmp_path))
    session(tmp_path, "two")
    assert audit.read_anchor(db_file(tmp_path))[0] > first[0]
    target = audit.anchor_path(db_file(tmp_path))
    target.chmod(0o600)
    target.write_text("{}")
    assert "cannot be read" in check_audit(db_file(tmp_path))


def test_rows_written_before_this_version_are_chained_by_the_upgrade(tmp_path):
    session(tmp_path, "one", "two", "three")
    tamper(tmp_path, "ALTER TABLE audit_log DROP COLUMN prev_hash", "ALTER TABLE audit_log DROP COLUMN row_hash",
           "DROP VIEW lineage", "DROP TRIGGER evidence_link_history_added", "DROP TRIGGER evidence_link_history_changed",
           "DROP TABLE memory_merges", "DROP TABLE forget_items", "DROP TABLE forget_journals", "DROP TABLE forget_requests", "DROP TABLE evidence_link_history", "DROP TABLE memory_statements", "DROP TABLE no_longer_counts", "DROP TABLE claim_pattern_questions", "DROP TABLE claim_candidate_evidence", "DROP TABLE claim_candidates", "DROP TABLE lineage_links", "DROP TABLE lineage_unknown", "DROP TABLE activity_checks", "DROP TABLE activity_projects", "DROP TABLE activity_mentions", "DROP TABLE activity_items", "DROP TABLE activities", "DROP TABLE deletion_journal", "DROP TABLE claim_history", "DROP TABLE claim_evidence", "DROP TABLE person_claims",
           "DROP TABLE turns", "DROP TABLE settings", "DROP TABLE pinned_conversations",
           "DELETE FROM migrations_applied WHERE number >= 6", "UPDATE meta SET value = '5' WHERE key = 'schema_version'")
    audit.remove_anchor(db_file(tmp_path))
    assert "not chained yet" in check_audit(db_file(tmp_path))
    memory = open_memory(tmp_path)
    assert migrations.version_of(memory.store._db) == migrations.latest_version()
    add(memory, "four")
    memory.store.close()
    assert check_audit(db_file(tmp_path)) is None


def test_restore_drops_the_newer_anchor_so_the_older_log_is_accepted(tmp_path):
    session(tmp_path, "one")
    backup = migrations.make_backup(db_file(tmp_path))
    session(tmp_path, "two", "three")
    migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert not audit.anchor_path(db_file(tmp_path)).exists()
    assert check_audit(db_file(tmp_path)) is None


def test_the_command_reports_intact_then_broken(tmp_path, capsys):
    session(tmp_path, "one", "two")
    command = ["--data-dir", str(tmp_path), "--user", "shashi", "audit-verify"]
    assert cli.main(command) == 0 and "intact" in capsys.readouterr().out
    tamper(tmp_path, "UPDATE audit_log SET reason = 'x' WHERE audit_id = 1")
    assert cli.main(command) == 1 and "broken at audit row 1" in capsys.readouterr().out


def test_edge_events_gets_the_same_guard_when_it_is_created(tmp_path):
    """The table belongs to a later task. This fails if it appears without its append-only triggers."""
    db = open_memory(tmp_path).store._db
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'edge_events'").fetchone():
        sql = " ".join(r[0] for r in db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'edge_events'"))
        assert "BEFORE UPDATE" in sql and "BEFORE DELETE" in sql


def test_a_missing_guard_is_reported_even_when_no_row_changed(tmp_path):
    session(tmp_path, "one")
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("DROP TRIGGER audit_no_delete")
    assert check_audit(db_file(tmp_path)) == "the append-only guard is missing"


def test_a_value_eq_never_writes_is_reported_not_crashed_on(tmp_path):
    session(tmp_path, "one")
    tamper(tmp_path, "UPDATE audit_log SET reason = x'00' WHERE audit_id = 1")
    assert check_audit(db_file(tmp_path)) == "broken at audit row 1"


def test_the_anchor_is_written_even_if_the_program_never_closes(tmp_path):
    memory = open_memory(tmp_path)
    add(memory, "one")
    first = audit.read_anchor(db_file(tmp_path))
    add(memory, "two")
    assert first is not None and audit.read_anchor(db_file(tmp_path))[0] > first[0]
    tamper(tmp_path, f"DELETE FROM audit_log WHERE audit_id > {first[0]}")
    assert "anchor" in check_audit(db_file(tmp_path))


@pytest.mark.parametrize("text", ["something new", "one"])  # a new memory, and a duplicate that only audits
def test_a_write_waits_for_another_writer_instead_of_failing(tmp_path, text):
    memory = open_memory(tmp_path)
    add(memory, "one")
    other = sqlite3.connect(db_file(tmp_path), isolation_level=None, check_same_thread=False)
    other.execute("BEGIN IMMEDIATE")
    release = threading.Timer(0.3, lambda: other.execute("COMMIT"))
    release.start()
    try:
        add(memory, text)
    finally:
        release.join()
        other.close()
    assert check_audit(db_file(tmp_path)) is None


@pytest.mark.parametrize("number", ["1e999", "100000000000000000000000", "-1"])
def test_an_anchor_with_an_absurd_number_is_reported_and_breaks_no_write(tmp_path, number):
    session(tmp_path, "one")
    target = audit.anchor_path(db_file(tmp_path))
    target.chmod(0o600)
    target.write_text(f'{{"audit_id": {number}, "row_hash": "x"}}')
    session(tmp_path, "two")
    assert "cannot be read" in check_audit(db_file(tmp_path))
