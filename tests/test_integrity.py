"""T-S2-02: rules the database enforces itself (file 08 sections 1 and 2)."""

from __future__ import annotations

import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from old_files import NEWER_TABLES, write_no_lineage

from eq_memory import migrations
from eq_memory.model import (
    Actor,
    EvidenceKind,
    EvidenceRole,
    Kind,
    Namespace,
    SourceType,
    Strength,
)
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore

SRC = Path(__file__).parents[1] / "src"
NS = Namespace("shashi")
OTHER = Namespace("shashi", "work")
CHILD_TABLES = ["memory_versions", "memory_uses", "evidence_links", "label_history", "idempotency", "embeddings"]


def open_memory(tmp_path, ns: Namespace = NS) -> MemoryService:
    return MemoryService(SqliteMemoryStore.open(tmp_path, ns))


def db_file(tmp_path) -> Path:
    return tmp_path / "shashi" / "personal.db"


def add(memory, text="Shashi likes cycling"):
    return memory.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)


ORPHANS = {
    "memory_versions": "INSERT INTO memory_versions VALUES ('nobody', 1, 'x', 0, 'human', 'why')",
    "memory_uses": "INSERT INTO memory_uses VALUES ('nobody', 0, 'retrieved')",
    "evidence_links": "INSERT INTO evidence_links VALUES ('nobody', 'nothing', 'supports', 'observed', 'strong', 1, 0)",
    "label_history": "INSERT INTO label_history VALUES ('nobody', 'x', 0, 'human')",
    "idempotency": "INSERT INTO idempotency VALUES ('k', 'add', 'nobody', 'f', 0)",
    "embeddings": "INSERT INTO embeddings VALUES (999, 'm', '1', 1, x'00000000')",
}


# --- foreign keys ------------------------------------------------------------


def test_every_child_table_is_listed_here(tmp_path):
    db = open_memory(tmp_path).store._db
    with_keys = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
                 if db.execute(f"PRAGMA foreign_key_list({r[0]})").fetchall()}
    # the person model tables (version 8) have their own foreign-key tests in test_person_model.py
    assert with_keys - set(NEWER_TABLES) == set(CHILD_TABLES) == set(ORPHANS)


def test_foreign_keys_are_on_and_clean(tmp_path):
    memory = open_memory(tmp_path)
    add(memory)
    assert memory.store._db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert memory.store._db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("table", CHILD_TABLES)
def test_a_row_pointing_at_nothing_is_refused(tmp_path, table):
    db = open_memory(tmp_path).store._db
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        db.execute(ORPHANS[table])


def test_no_code_opens_a_database_without_foreign_keys():
    """Named exceptions: these files hold no relations, or switch the rule on themselves."""
    allowed = {
        "eq_memory/migrations/__init__.py": r"db = sqlite3\.connect\(path, \*\*kwargs\)",  # the factory itself
        "eq_consent/ledger.py": None,  # no references between tables
        "eq_core/diagnostics.py": None,  # no references between tables
        "eq_safety/resources/registry.py": r"PRAGMA foreign_keys = ON",
    }
    for path in SRC.rglob("*.py"):
        name = path.relative_to(SRC).as_posix()
        text = path.read_text(encoding="utf-8")
        raw = len(re.findall(r"sqlite3\.connect\(", text))
        if not raw:
            continue
        assert name in allowed, f"{name} opens a database directly; use eq_memory.migrations.connect"
        if name.startswith("eq_memory/"):
            assert raw == 1
        if allowed[name] is None:
            assert "REFERENCES" not in text, f"{name} now has relations: switch foreign keys on"
        else:
            assert re.search(allowed[name], text), name


# --- namespace ---------------------------------------------------------------


def test_a_memory_from_another_namespace_cannot_be_written(tmp_path):
    memory = open_memory(tmp_path)
    add(memory)
    db = memory.store._db
    with pytest.raises(sqlite3.IntegrityError, match="another namespace"):
        db.execute("UPDATE memories SET namespace = ?", (str(OTHER),))
    columns = [r[1] for r in db.execute("PRAGMA table_info(memories)") if r[1] != "slot_id"]
    values = {"namespace": str(OTHER), "memory_id": "copy"}
    select = ", ".join(f"'{values[c]}'" if c in values else c for c in columns)
    with pytest.raises(sqlite3.IntegrityError, match="another namespace"):
        db.execute(f"INSERT INTO memories ({', '.join(columns)}) SELECT {select} FROM memories")


def test_the_namespace_of_a_file_cannot_change(tmp_path):
    db = open_memory(tmp_path).store._db
    with pytest.raises(sqlite3.IntegrityError, match="cannot change"):
        db.execute("UPDATE meta SET value = ? WHERE key = 'namespace'", (str(OTHER),))


def test_a_memory_row_cannot_be_removed_only_tombstoned(tmp_path):
    memory = open_memory(tmp_path)
    record = add(memory)
    with pytest.raises(sqlite3.IntegrityError, match="tombstoned"):
        memory.store._db.execute("DELETE FROM memories")
    memory.delete(record.memory_id, Actor.HUMAN, "user_requested")
    assert memory.store._db.execute("SELECT content FROM memories").fetchone()[0] in (None, "")
    assert memory.store._db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("statement", [
    "INSERT OR REPLACE INTO meta VALUES ('namespace', 'shashi/work')",
    "DELETE FROM meta WHERE key = 'namespace'",
    "UPDATE meta SET key = 'old' WHERE key = 'namespace'",
    "UPDATE OR REPLACE meta SET key = 'namespace' WHERE key = 'schema_version'",
])
def test_the_namespace_row_cannot_be_replaced_removed_or_renamed(tmp_path, statement):
    db = open_memory(tmp_path).store._db
    with pytest.raises(sqlite3.IntegrityError, match="cannot change"):
        db.execute(statement)
    assert db.execute("SELECT value FROM meta WHERE key = 'namespace'").fetchone()[0] == str(NS)


@pytest.mark.parametrize("recursive", [True, False])
def test_a_memory_cannot_be_overwritten_by_replace(tmp_path, recursive):
    """Also from a connection that did not come from our factory."""
    memory = open_memory(tmp_path)
    record = add(memory)
    memory.store.close()
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        db.execute(f"PRAGMA recursive_triggers = {int(recursive)}")
        columns = [r[1] for r in db.execute("PRAGMA table_info(memories)")]
        with pytest.raises(sqlite3.IntegrityError, match="never deleted or replaced"):
            db.execute(f"INSERT OR REPLACE INTO memories SELECT {', '.join(columns)} FROM memories")
        assert db.execute("SELECT memory_id FROM memories").fetchone()[0] == record.memory_id


def test_repeated_failed_upgrades_keep_one_backup(tmp_path):
    make_v4_with(tmp_path, f"UPDATE memories SET namespace = '{OTHER}'")
    for _ in range(3):
        with pytest.raises(migrations.MigrationError):
            open_memory(tmp_path)
    assert len(migrations.list_backups(db_file(tmp_path))) == 1


# Every public method of the store is named here, so a new one cannot be added without an isolation answer.
READS_BY_ID = {"get", "list_versions", "list_uses", "list_labels", "list_audit", "evidence_for", "beliefs_using",
                "journal_for", "claims_resting_only_on", "claim_words",
                "activities_resting_only_on", "activity_words"}
READS_BY_OTHER = {"find_by_content_key", "get_idempotency", "get_by_slots", "uses_for", "get_embeddings",
                  "get_turn", "list_turns", "get_setting", "journal_get"}
READS_ALL = {"iter_ids", "count", "iter_records", "iter_embeddings", "count_embeddings",
             "index_version", "embedding_model", "memory_ties", "count_expirable_turns", "list_pinned", "journal_open", "path"}
NOT_A_READ = {"open", "close", "transaction", "insert", "replace", "put_idempotency", "scrub_idempotency",
              "add_version", "purge_versions", "add_use", "put_evidence", "add_label", "add_audit",
              "bump_index_version", "set_embedding_model", "put_embedding", "delete_embedding",
              "clear_embeddings", "insert_turn", "redact_turn", "erase_turn", "erase_conversation_turns",
              "expire_turns", "put_setting", "pin_conversation", "unpin_conversation", "connection",
              "deletion_salt", "journal_start", "journal_step", "journal_finish", "forget_claim",
              "forget_activity", "forget_open_questions", "forget_candidates", "recount_support", "add_memory_statement",
              "restore_untied", "put_back"}


def test_every_store_method_is_covered_by_the_isolation_test():
    public = {name for name in dir(SqliteMemoryStore) if not name.startswith("_")}
    assert public == READS_BY_ID | READS_BY_OTHER | READS_ALL | NOT_A_READ


def test_two_spaces_with_the_same_text_never_cross(tmp_path):
    mine, work = open_memory(tmp_path), open_memory(tmp_path, OTHER)
    a, b = add(mine, "same words"), add(work, "same words")
    for store, own, foreign in ((mine.store, a, b), (work.store, b, a)):
        for name in sorted(READS_BY_ID - {"get"}):
            assert list(getattr(store, name)(foreign.memory_id)) == [], name
        assert store.get(foreign.memory_id) is None
        assert list(store.iter_ids()) == [own.memory_id]
        assert [r.memory_id for r in store.iter_records()] == [own.memory_id]
        assert store.count() == 1
        key = store._db.execute("SELECT content_key FROM memories").fetchone()[0]
        assert store.find_by_content_key(key).memory_id == own.memory_id
        assert store.uses_for([foreign.memory_id]).get(foreign.memory_id, []) == []
        assert store.get_idempotency("no-such-key") is None
        slots = [r.slot_id for r in store.iter_records()]
        assert [r.memory_id for r in store.get_by_slots(slots).values()] == [own.memory_id]
        assert set(store.get_embeddings(slots)) <= set(slots)
        assert [slot for slot, _ in store.iter_embeddings()] == []
        assert store.count_embeddings() == 0 and store.embedding_model() is None


def test_sql_stays_in_the_store_and_the_migrations():
    for path in (SRC / "eq_memory").rglob("*.py"):
        name = path.relative_to(SRC / "eq_memory").as_posix()
        if name == "sqlite_store.py" or name.startswith("migrations/"):
            continue
        found = re.findall(r"""["'](?:SELECT|INSERT|UPDATE|DELETE) """, path.read_text(encoding="utf-8"))
        assert not found, name


# --- upgrading a file that already has data ----------------------------------


def _add_audit_v4(store, row) -> None:
    """How the release before the hash chain wrote an audit row."""
    store._db.execute("INSERT INTO audit_log (memory_id, action, actor, reason, at) VALUES (?, ?, ?, ?, ?)",
                      (row.memory_id, row.action, row.actor.value, row.reason, row.at))


def make_v4_with(tmp_path, *statements) -> None:
    """A file as the previous step left it (no foreign keys), with extra rows in it."""
    folder = tmp_path / "v4"
    folder.mkdir()
    for path in migrations.FOLDER.glob("0004_*.sql"):
        shutil.copy(path, folder / path.name)
    real = migrations.FOLDER
    migrations.FOLDER = folder
    real_add_audit = SqliteMemoryStore.add_audit
    SqliteMemoryStore.add_audit = _add_audit_v4
    patch = pytest.MonkeyPatch()
    write_no_lineage(patch)
    try:
        memory = open_memory(tmp_path)
        belief = memory.add_memory("Shashi is a morning person", Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.SYSTEM)
        note = add(memory)
        memory.link_evidence(belief.memory_id, note.memory_id, EvidenceRole.SUPPORTS,
                             EvidenceKind.OBSERVED, Strength.STRONG, Actor.SYSTEM)
        memory.store.close()
    finally:
        migrations.FOLDER = real
        SqliteMemoryStore.add_audit = real_add_audit
        patch.undo()
    with closing(sqlite3.connect(db_file(tmp_path))) as db, db:
        for statement in statements:
            db.execute(statement)


def count(db, table: str) -> int:
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_the_upgrade_moves_orphan_rows_aside_and_keeps_the_good_ones(tmp_path):
    make_v4_with(tmp_path, *ORPHANS.values())
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        before = {t: count(db, t) for t in CHILD_TABLES}
    memory = open_memory(tmp_path)
    db = memory.store._db
    assert migrations.version_of(db) == migrations.latest_version()
    for table in CHILD_TABLES:
        assert count(db, f"quarantine_{table}") == 1, table
        assert count(db, table) == before[table] - 1, table
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    assert len(migrations.list_backups(db_file(tmp_path))) == 1


def test_a_clean_file_upgrades_with_nothing_set_aside_and_keeps_its_indexes(tmp_path):
    make_v4_with(tmp_path)
    db = open_memory(tmp_path).store._db
    assert [count(db, f"quarantine_{t}") for t in CHILD_TABLES] == [0] * len(CHILD_TABLES)
    indexes = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {"memory_uses_id", "evidence_by_evidence", "idempotency_memory"} <= indexes


def test_the_upgrade_is_undone_if_a_memory_is_in_the_wrong_namespace(tmp_path):
    make_v4_with(tmp_path, f"UPDATE memories SET namespace = '{OTHER}'")
    with pytest.raises(migrations.MigrationError, match="another namespace"):
        open_memory(tmp_path)
    with closing(sqlite3.connect(db_file(tmp_path))) as db:
        assert migrations.version_of(db) == 4
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'quarantine_%'").fetchone()[0] == 0
