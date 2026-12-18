"""T-S2-01: numbered migrations, a verified backup before each, restore, and undo on failure."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from eq_memory import cli, migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.migrations import MigrationError
from eq_memory.model import Actor, Kind, Namespace, SourceType
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore

NS = Namespace("shashi")


def open_memory(tmp_path):
    store = SqliteMemoryStore.open(tmp_path, NS)
    return MemoryService(store)


def db_file(tmp_path) -> Path:
    return tmp_path / "shashi" / "personal.db"


def add(memory, text="Shashi likes cycling"):
    return memory.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)


def make_v3(tmp_path) -> str:
    """A file exactly as the previous release left it: version 3, no migration log. Returns its dump."""
    memory = open_memory(tmp_path)
    add(memory)
    add(memory, "Shashi works in data engineering")
    memory.store.close()
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("DROP TABLE migrations_applied")
        for trigger in ("settings_retention_range_insert", "settings_retention_range_update", "turns_identity_fixed",
                        "turns_erased_stays", "turns_no_delete", "turns_no_overwrite"):
            db.execute(f"DROP TRIGGER {trigger}")
        for table in ("turns", "settings", "pinned_conversations"):
            db.execute(f"DROP TABLE {table}")
        for trigger in ("audit_no_update", "audit_no_delete", "audit_append_only"):
            db.execute(f"DROP TRIGGER {trigger}")
        db.execute("ALTER TABLE audit_log DROP COLUMN prev_hash")
        db.execute("ALTER TABLE audit_log DROP COLUMN row_hash")
        db.execute("UPDATE meta SET value = '3' WHERE key = 'schema_version'")
    shutil.rmtree(tmp_path / "shashi" / "backups", ignore_errors=True)
    return dump(db_file(tmp_path))


def dump(path) -> str:
    with closing(sqlite3.connect(path)) as db:
        return "\n".join(db.iterdump())


def folder_with(tmp_path, then: str | None = None) -> Path:
    """The real migrations, plus one test migration numbered after them."""
    folder = tmp_path / "sql"
    folder.mkdir(exist_ok=True)
    for path in migrations.FOLDER.glob("*.sql"):
        shutil.copy(path, folder / path.name)
    if then is not None:
        (folder / f"{migrations.latest_version() + 1:04d}_test.sql").write_text(then)
    return folder


def upgrade(path, folder):
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        return migrations.upgrade(db, path, folder=folder)


# --- numbered migrations -----------------------------------------------------


def test_migration_files_are_numbered_without_gaps():
    found = migrations.load()
    assert [m.number for m in found] == list(range(4, 4 + len(found)))
    assert migrations.latest_version() == found[-1].number


@pytest.mark.parametrize("name", ["0099_gap.sql", "0004_twice.sql", "notes.sql"])
def test_a_badly_numbered_file_is_refused(tmp_path, name):
    folder = folder_with(tmp_path)
    (folder / name).write_text("SELECT 1;")
    with pytest.raises(MigrationError):
        migrations.load(folder)


def test_a_new_database_is_at_the_latest_version_with_no_backup(tmp_path):
    memory = open_memory(tmp_path)
    assert migrations.version_of(memory.store._db) == migrations.latest_version()
    assert migrations.list_backups(db_file(tmp_path)) == []


# --- upgrade from v3 ---------------------------------------------------------


def test_upgrade_from_v3_keeps_the_memories_and_records_the_step(tmp_path):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    assert [r.content for r in memory.store.iter_records()] == [
        "Shashi likes cycling", "Shashi works in data engineering"]
    assert migrations.version_of(memory.store._db) == migrations.latest_version()
    row = memory.store._db.execute("SELECT * FROM migrations_applied WHERE number = 4").fetchone()
    assert row["checksum"] == migrations.load()[0].checksum


def test_a_verified_owner_only_backup_is_made_before_the_change(tmp_path):
    before = make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    (backup,) = migrations.list_backups(db_file(tmp_path))
    assert "-v3-" in backup.name and dump(backup) == before
    assert backup.stat().st_mode & 0o777 == 0o600
    assert backup.parent.stat().st_mode & 0o777 == 0o700


def test_opening_again_makes_no_second_backup(tmp_path):
    make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    open_memory(tmp_path).store.close()
    assert len(migrations.list_backups(db_file(tmp_path))) == 1


def test_an_edited_applied_migration_is_refused(tmp_path):
    open_memory(tmp_path).store.close()
    folder = folder_with(tmp_path)
    next(folder.glob("0004_*.sql")).write_text("SELECT 2;")
    with pytest.raises(MigrationError, match="does not match"):
        upgrade(db_file(tmp_path), folder)


def test_a_newer_database_is_refused_and_left_alone(tmp_path):
    open_memory(tmp_path).store.close()
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    before = dump(db_file(tmp_path))
    with pytest.raises(ValueError, match="Unsupported schema version"):
        open_memory(tmp_path)
    assert dump(db_file(tmp_path)) == before


def test_a_damaged_database_is_not_migrated(tmp_path):
    make_v3(tmp_path)
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE child (p INTEGER REFERENCES parent (id))")
        db.execute("INSERT INTO child VALUES (7)")
    with pytest.raises(MigrationError, match="broken references"):
        upgrade(db_file(tmp_path), folder_with(tmp_path))
    assert migrations.list_backups(db_file(tmp_path)) == []


# --- failure -----------------------------------------------------------------


@pytest.mark.parametrize("bad, why", [
    ("CREATE TABLE extra (x); INSERT INTO no_such_table VALUES (1);", "no such table"),
    ("DROP TRIGGER audit_no_delete; DELETE FROM audit_log;", "changed the rows of audit_log"),
    ("DELETE FROM audit_log;", "append-only"),
    ("DELETE FROM memories;", "tombstoned"),
    ("DROP TABLE memory_uses;", "changed the rows of memory_uses"),
    ("CREATE TABLE p (id INTEGER PRIMARY KEY); CREATE TABLE c (p REFERENCES p (id)); INSERT INTO c VALUES (1);",
     "broken references"),
    ("UPDATE memories SET content = 'x'; CREATE TABLE unfinished (", "unfinished statement"),
])
def test_a_failed_migration_leaves_the_database_as_it_was(tmp_path, bad, why):
    before = make_v3(tmp_path)
    with pytest.raises(MigrationError, match=f"undone.*{why}"):
        upgrade(db_file(tmp_path), folder_with(tmp_path, then=bad))
    assert dump(db_file(tmp_path)) == before  # the good step 4 is undone too: nothing partial


def test_statements_are_split_correctly():
    script = "-- a; comment\nINSERT INTO t VALUES ('a;b'); CREATE TRIGGER g AFTER INSERT ON t BEGIN SELECT 1; END;\n-- end\n"
    assert len(migrations._statements(script)) == 2


def test_a_declared_row_change_is_allowed(tmp_path):
    make_v3(tmp_path)
    upgrade(db_file(tmp_path), folder_with(tmp_path, then="-- may-change-rows: audit_log\nDROP TRIGGER audit_no_delete;\nDELETE FROM audit_log;"))
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        assert db.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 0


def test_the_backup_is_restored_if_the_file_is_damaged_after_the_upgrade(tmp_path, monkeypatch):
    before = make_v3(tmp_path)
    real = migrations.is_damaged
    calls = []

    def damaged_once_on_the_live_file(path):
        if path == db_file(tmp_path) and not calls:
            calls.append(path)
            return True
        return real(path)

    monkeypatch.setattr(migrations, "is_damaged", damaged_once_on_the_live_file)
    with pytest.raises(MigrationError, match="restored"):
        upgrade(db_file(tmp_path), folder_with(tmp_path))
    assert calls and _without_index_version(dump(db_file(tmp_path))) == _without_index_version(before)


def _without_index_version(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if "index_version" not in line)


def test_a_crash_in_the_middle_leaves_the_old_database(tmp_path):
    before = make_v3(tmp_path)
    folder = folder_with(tmp_path, then="UPDATE memories SET content = 'half done'; SELECT die();")
    script = (
        "import os, sqlite3, sys\n"
        "from pathlib import Path\n"
        "from eq_memory import migrations\n"
        "db = sqlite3.connect(sys.argv[1], isolation_level=None)\n"
        "db.create_function('die', 0, lambda: os._exit(9))\n"
        "migrations.upgrade(db, Path(sys.argv[1]), folder=Path(sys.argv[2]))\n")
    done = subprocess.run([sys.executable, "-c", script, str(db_file(tmp_path)), str(folder)], capture_output=True,
                          check=False)
    assert done.returncode == 9
    assert dump(db_file(tmp_path)) == before


# --- restore -----------------------------------------------------------------


def test_restore_drill_into_a_clean_place(tmp_path):
    """File 08 section 8 item 8: restore a backup somewhere clean and check it."""
    before = make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    (backup,) = migrations.list_backups(db_file(tmp_path))
    clean = tmp_path / "drill" / "personal.db"
    clean.parent.mkdir()
    assert migrations.restore(clean, backup, namespace=str(NS)) is None
    with closing(sqlite3.connect(clean)) as db:
        migrations.check_health(db)
        orphans = db.execute("SELECT COUNT(*) FROM embeddings WHERE slot_id NOT IN "
                             "(SELECT slot_id FROM memories)").fetchone()[0]
    assert orphans == 0 and clean.stat().st_mode & 0o777 == 0o600
    assert _without_index_version(dump(clean)) == _without_index_version(before)


def test_restore_saves_what_it_replaces_and_forces_an_index_rebuild(tmp_path):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    (backup,) = migrations.list_backups(db_file(tmp_path))
    add(memory, "added after the backup")
    version_before = memory.store.index_version()
    memory.store.close()
    saved = migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert "added after the backup" in dump(saved)
    again = open_memory(tmp_path)
    assert again.store.count() == 2 and again.store.index_version() > version_before


def test_restore_works_when_the_database_is_damaged(tmp_path):
    make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    (backup,) = migrations.list_backups(db_file(tmp_path))
    db_file(tmp_path).write_bytes(b"not a database" * 100)
    saved = migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert saved.read_bytes().startswith(b"not a database")  # the damaged file is kept
    assert open_memory(tmp_path).store.count() == 2


@pytest.mark.parametrize("case", ["missing", "damaged", "other namespace"])
def test_a_bad_backup_changes_nothing(tmp_path, case):
    make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    (backup,) = migrations.list_backups(db_file(tmp_path))
    namespace = str(NS)
    if case == "missing":
        backup = backup.with_name("nothing.db")
    elif case == "damaged":
        backup.write_bytes(b"junk")
    else:
        namespace = "someone_else/personal"
    before = db_file(tmp_path).read_bytes()
    with pytest.raises(MigrationError, match="nothing was changed"):
        migrations.restore(db_file(tmp_path), backup, namespace=namespace)
    assert db_file(tmp_path).read_bytes() == before


def test_the_restore_command(tmp_path, capsys):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    add(memory, "added after the backup")
    memory.store.close()
    assert cli.main(["--data-dir", str(tmp_path), "backups"]) == 0
    backup = capsys.readouterr().out.strip()
    assert cli.main(["--data-dir", str(tmp_path), "restore", backup]) == 0
    assert "restored from" in capsys.readouterr().out
    assert open_memory(tmp_path).store.count() == 2
    assert cli.main(["--data-dir", str(tmp_path), "restore", "nothing.db"]) == 1


# --- backups are personal data -----------------------------------------------


def test_backups_older_than_seven_days_are_removed(tmp_path):
    make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    path = db_file(tmp_path)
    old = migrations.make_backup(path, clock=lambda: 1_000_000)
    recent = migrations.make_backup(path)
    open_memory(tmp_path).store.close()
    left = migrations.list_backups(path)
    assert old not in left and recent in left


def test_deleting_a_memory_wipes_it_from_backups_and_keeps_the_rest(tmp_path):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    memory.delete(next(memory.store.iter_ids()), Actor.HUMAN, "user_requested")  # "Shashi likes cycling"
    (backup,) = migrations.list_backups(db_file(tmp_path))
    assert b"cycling" not in backup.read_bytes()
    assert "data engineering" in dump(backup)


def test_a_delete_that_rolls_back_leaves_the_backups_alone(tmp_path):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    (backup,) = migrations.list_backups(db_file(tmp_path))
    before = backup.read_bytes()
    with pytest.raises(RuntimeError), memory.store.transaction():
        memory.store.purge_versions(next(memory.store.iter_ids()))
        raise RuntimeError("stop")
    assert backup.read_bytes() == before


def test_a_backup_that_cannot_be_wiped_is_removed(tmp_path):
    make_v3(tmp_path)
    memory = open_memory(tmp_path)
    (backup,) = migrations.list_backups(db_file(tmp_path))
    backup.write_bytes(b"cycling junk" * 50)
    memory.delete(next(memory.store.iter_ids()), Actor.HUMAN, "user_requested")
    assert migrations.list_backups(db_file(tmp_path)) == []


# --- in use, locked, leftovers -----------------------------------------------


def a_backup_of(tmp_path) -> Path:
    make_v3(tmp_path)
    open_memory(tmp_path).store.close()
    return migrations.list_backups(db_file(tmp_path))[0]


def test_restore_is_refused_while_a_store_is_open(tmp_path):
    backup = a_backup_of(tmp_path)
    memory = open_memory(tmp_path)
    add(memory, "written by the open app")
    with pytest.raises(MigrationError, match="in use"):
        migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    add(memory, "and it can still write")
    assert memory.store.count() == 4


def test_restore_is_refused_while_another_program_is_writing(tmp_path):
    backup = a_backup_of(tmp_path)
    with closing(sqlite3.connect(db_file(tmp_path), isolation_level=None)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("UPDATE memories SET content = 'new'")
        with pytest.raises(MigrationError, match="in use"):
            migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
        writer.execute("COMMIT")
    assert open_memory(tmp_path).store.count() == 2


def test_a_locked_database_is_not_called_damaged_and_is_not_replaced(tmp_path, monkeypatch):
    make_v3(tmp_path)
    real = migrations.is_damaged
    holder = sqlite3.connect(db_file(tmp_path), isolation_level=None)

    def someone_writes_then_locks(path):
        if not holder.in_transaction:
            holder.execute("UPDATE memories SET content = 'newer work'")
            holder.execute("BEGIN EXCLUSIVE")
        return real(path)

    monkeypatch.setattr(migrations, "is_damaged", someone_writes_then_locks)
    upgrade(db_file(tmp_path), folder_with(tmp_path))
    holder.execute("COMMIT")
    holder.close()
    text = dump(db_file(tmp_path))
    assert "newer work" in text and "migrations_applied" in text


def test_search_works_after_restoring_over_a_damaged_file(tmp_path):
    from eq_memory.retrieval import MemorySearch

    def open_search():
        return MemorySearch.open(tmp_path, NS, HashEmbedder(), "turbovec")

    search = open_search()
    search.add_memory("alpha note", Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
    backup = migrations.make_backup(db_file(tmp_path))
    search.add_memory("beta secret", Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
    search.close()
    db_file(tmp_path).write_bytes(b"junk" * 100)
    migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    again = open_search()
    assert [h.record.content for h in again.search("beta secret", k=5)] == ["alpha note"]


def test_a_working_copy_left_by_a_crash_is_removed_at_open(tmp_path):
    a_backup_of(tmp_path)
    left = Path(f"{db_file(tmp_path)}.restoring")
    left.write_text("private")
    open_memory(tmp_path)
    assert not left.exists()


def test_old_backups_are_kept_while_the_database_is_damaged(tmp_path):
    a_backup_of(tmp_path)
    old = migrations.make_backup(db_file(tmp_path), clock=lambda: 1_000_000)
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("CREATE TABLE p (id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE c (x REFERENCES p (id))")
        db.execute("INSERT INTO c VALUES (1)")
    migrations.tidy(db_file(tmp_path))
    assert old.exists()


def test_a_damaged_file_is_saved_with_its_journal(tmp_path):
    backup = a_backup_of(tmp_path)
    db_file(tmp_path).write_bytes(b"not a database" * 100)
    Path(f"{db_file(tmp_path)}-journal").write_bytes(b"journal bytes")
    saved = migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert Path(f"{saved}-journal").read_bytes() == b"journal bytes"


def test_a_backup_from_a_newer_program_is_refused(tmp_path):
    backup = a_backup_of(tmp_path)
    with closing(sqlite3.connect(backup)) as db, db:
        db.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    with pytest.raises(MigrationError, match="newer"):
        migrations.restore(db_file(tmp_path), backup, namespace=str(NS))


@pytest.mark.parametrize("version", [1, 2])
def test_an_older_database_is_backed_up_before_it_is_upgraded(tmp_path, version):
    make_v3(tmp_path)
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        db.execute("DROP TABLE idempotency")
        db.execute("DROP INDEX memories_content_key")
        db.execute("ALTER TABLE memories DROP COLUMN start_time")
        db.execute("ALTER TABLE memories DROP COLUMN content_key")
        if version == 1:
            db.execute("DROP TABLE embeddings")
        db.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(version),))
    before = dump(db_file(tmp_path))
    memory = open_memory(tmp_path)
    assert any(dump(p) == before for p in migrations.list_backups(db_file(tmp_path)))
    memory.delete(next(memory.store.iter_ids()), Actor.HUMAN, "user_requested")
    assert all(b"cycling" not in p.read_bytes() for p in migrations.list_backups(db_file(tmp_path)))


# --- deletions survive crashes, locks and restores ---------------------------


def delete_first(memory):
    memory.delete(next(memory.store.iter_ids()), Actor.HUMAN, "user_requested")  # "Shashi likes cycling"


def test_a_wipe_missed_by_a_crash_is_done_at_the_next_open(tmp_path, monkeypatch):
    backup = a_backup_of(tmp_path)
    memory = open_memory(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(migrations, "reconcile_backups", lambda path: None)  # as if it died before the wipe
        delete_first(memory)
    memory.store.close()
    assert b"cycling" in backup.read_bytes()
    open_memory(tmp_path)
    assert b"cycling" not in backup.read_bytes()


def test_a_backup_that_cannot_be_changed_now_is_kept_and_restore_does_not_bring_it_back(tmp_path):
    backup = a_backup_of(tmp_path)
    memory = open_memory(tmp_path)
    with closing(sqlite3.connect(backup, isolation_level=None)) as holder:
        holder.execute("BEGIN EXCLUSIVE")
        delete_first(memory)  # must not raise, and must not throw the backup away
        holder.execute("ROLLBACK")
    assert backup.exists() and b"cycling" in backup.read_bytes()
    memory.store.close()
    migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    again = open_memory(tmp_path)
    assert [r.content for r in again.store.iter_records()] == ["", "Shashi works in data engineering"]
    assert "cycling" not in dump(db_file(tmp_path))


def test_a_belief_in_a_backup_no_longer_counts_deleted_evidence(tmp_path):
    memory = open_memory(tmp_path)
    fact = add(memory, "Shashi rode on Sunday")
    belief = add(memory, "Shashi likes cycling")
    memory.store._db.execute("INSERT INTO evidence_links VALUES (?, ?, 'supports', 'observed', 'strong', 1, 0)",
                             (belief.memory_id, fact.memory_id))
    memory.store._db.execute("UPDATE memories SET support_count = 1 WHERE memory_id = ?", (belief.memory_id,))
    backup = migrations.make_backup(db_file(tmp_path))
    memory.delete(fact.memory_id, Actor.HUMAN, "user_requested")
    with closing(sqlite3.connect(backup)) as db:
        row = db.execute("SELECT support_count, status FROM memories WHERE memory_id = ?",
                         (belief.memory_id,)).fetchone()
        assert row == (0, "flagged")
        assert db.execute("SELECT active FROM evidence_links").fetchone() == (0,)


@pytest.mark.parametrize("damage", [
    lambda data: b"",
    lambda data: data[:44] + b"\xff\xff\xff\xff" + data[48:],
    lambda data: data[:100] + bytes(len(data) - 100),
])
def test_restore_works_however_the_file_is_damaged(tmp_path, damage):
    backup = a_backup_of(tmp_path)
    db_file(tmp_path).write_bytes(damage(db_file(tmp_path).read_bytes()))
    assert migrations.restore(db_file(tmp_path), backup, namespace=str(NS)).exists()
    assert open_memory(tmp_path).store.count() == 2


def test_a_store_that_is_never_closed_does_not_block_a_restore(tmp_path):
    backup = a_backup_of(tmp_path)
    open_memory(tmp_path)  # dropped without close
    migrations.restore(db_file(tmp_path), backup, namespace=str(NS))


@pytest.mark.parametrize("step", ["open", "restore"])
def test_a_crashed_restore_leaves_no_working_copy_or_journal(tmp_path, step):
    backup = a_backup_of(tmp_path)
    left = [Path(f"{db_file(tmp_path)}.restoring"), Path(f"{db_file(tmp_path)}.restoring-journal")]
    for path in left:
        path.write_bytes(b"deleted text")
    if step == "open":
        open_memory(tmp_path)
    else:
        migrations.restore(db_file(tmp_path), backup, namespace=str(NS))
    assert not any(path.exists() for path in left)
