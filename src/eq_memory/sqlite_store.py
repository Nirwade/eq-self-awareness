"""SQLite implementation of the memory store. The only SQLite-specific module.

One database file per namespace: <base_dir>/<user_id>/<memory_space>.db.
The directory is owner-only (0700) and the file is owner-only (0600).
`secure_delete` is on so deleted content is overwritten in the file, not left
in free pages.
"""

from __future__ import annotations

import json
import os
import sqlite3
import weakref
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import numpy as np

from eq_memory import audit, migrations
from eq_memory.migrations import recount
from eq_memory.model import (
    SCHEMA_VERSION,
    Actor,
    AuditRow,
    ConfidenceBand,
    DeleteReason,
    EmotionalLabel,
    ErasedReason,
    EvidenceKind,
    EvidenceLink,
    EvidenceRole,
    IdempotencyRow,
    ImportanceBy,
    JournalRow,
    JournalState,
    Kind,
    Lifetime,
    MemoryRecord,
    ModelMismatch,
    Namespace,
    Retention,
    SourceType,
    Status,
    Strength,
    TurnRole,
    TurnRow,
    UseKind,
    UseRow,
    VersionRow,
)

_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE memories (
    slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT NOT NULL UNIQUE,
    namespace TEXT NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_ref TEXT,
    created_at INTEGER NOT NULL,
    importance INTEGER NOT NULL CHECK (importance BETWEEN 1 AND 10),
    importance_by TEXT NOT NULL,
    protected INTEGER NOT NULL,
    dont_raise INTEGER NOT NULL,
    restricted INTEGER NOT NULL,
    emotional_label TEXT,
    lifetime TEXT NOT NULL,
    expires_at INTEGER,
    status TEXT NOT NULL,
    confidence_band TEXT NOT NULL,
    support_count INTEGER NOT NULL,
    contradict_count INTEGER NOT NULL,
    accessibility REAL,
    version INTEGER NOT NULL,
    schema_version INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    deleted_at INTEGER,
    start_time INTEGER,
    content_key TEXT
);
CREATE INDEX memories_kind ON memories (kind, status);
CREATE INDEX memories_content_key ON memories (content_key);

CREATE TABLE memory_versions (
    memory_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    content TEXT NOT NULL,
    changed_at INTEGER NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (memory_id, version)
);

CREATE TABLE memory_uses (
    memory_id TEXT NOT NULL,
    used_at INTEGER NOT NULL,
    how TEXT NOT NULL
);
CREATE INDEX memory_uses_id ON memory_uses (memory_id, used_at);

CREATE TABLE evidence_links (
    belief_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    role TEXT NOT NULL,
    evidence_kind TEXT NOT NULL,
    strength TEXT NOT NULL,
    active INTEGER NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (belief_id, evidence_id)
);
CREATE INDEX evidence_by_evidence ON evidence_links (evidence_id);

CREATE TABLE label_history (
    memory_id TEXT NOT NULL,
    label TEXT,
    at INTEGER NOT NULL,
    by TEXT NOT NULL
);

CREATE TABLE audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    at INTEGER NOT NULL
);
"""

_IDEMPOTENCY_SCHEMA = """
CREATE TABLE idempotency (
    key TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    memory_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX idempotency_memory ON idempotency (memory_id);
"""

_EMBEDDINGS_SCHEMA = """
CREATE TABLE embeddings (
    slot_id INTEGER PRIMARY KEY,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL
);
"""

_COLUMNS = [
     "memory_id", "namespace", "kind", "content", "source_type", "source_ref",
     "created_at", "importance", "importance_by", "protected", "dont_raise",
     "restricted", "emotional_label", "lifetime", "expires_at", "status",
     "confidence_band", "support_count", "contradict_count", "accessibility", "version",
     "schema_version", "updated_at", "deleted_at", "start_time", "content_key",
]


def _to_row(r: MemoryRecord) -> list:
    return [
        r.memory_id, r.namespace, r.kind.value, r.content, r.source_type.value,
        r.source_ref, r.created_at, r.importance, r.importance_by.value,
        int(r.protected), int(r.dont_raise), int(r.restricted),
        r.emotional_label.value if r.emotional_label else None, r.lifetime.value,
        r.expires_at, r.status.value, r.confidence_band.value, r.support_count,
        r.contradict_count, r.accessibility, r.version, r.schema_version,
        r.updated_at, r.deleted_at, r.start_time, r.content_key,
    ]


def _from_row(row: sqlite3.Row) -> MemoryRecord:
    return MemoryRecord(
        slot_id=row["slot_id"],
        memory_id=row["memory_id"],
        namespace=row["namespace"],
        kind=Kind(row["kind"]),
        content=row["content"],
        source_type=SourceType(row["source_type"]),
        source_ref=row["source_ref"],
        created_at=row["created_at"],
        importance=row["importance"],
        importance_by=ImportanceBy(row["importance_by"]),
        protected=bool(row["protected"]),
        dont_raise=bool(row["dont_raise"]),
        restricted=bool(row["restricted"]),
        emotional_label=(
            EmotionalLabel(row["emotional_label"]) if row["emotional_label"] else None
        ),
        lifetime=Lifetime(row["lifetime"]),
        expires_at=row["expires_at"],
        status=Status(row["status"]),
        confidence_band=ConfidenceBand(row["confidence_band"]),
        support_count=row["support_count"],
        contradict_count=row["contradict_count"],
        accessibility=row["accessibility"],
        version=row["version"],
        schema_version=row["schema_version"],
        updated_at=row["updated_at"],
        deleted_at=row["deleted_at"],
        start_time=row["start_time"],
        content_key=row["content_key"],
    )


def _migrate_2_to_3(db: sqlite3.Connection) -> None:
    from eq_memory.lifecycle import content_key

    db.execute("BEGIN")
    db.execute("ALTER TABLE memories ADD COLUMN start_time INTEGER")
    db.execute("ALTER TABLE memories ADD COLUMN content_key TEXT")
    db.execute("CREATE INDEX memories_content_key ON memories (content_key)")
    for statement in _IDEMPOTENCY_SCHEMA.strip().split(";"):  # executescript would end the transaction
        if statement.strip():
            db.execute(statement)
    rows = db.execute(
        "SELECT slot_id, content, kind, expires_at FROM memories WHERE status != 'deleted'"
    ).fetchall()
    for row in rows:
        key = content_key(row["content"], row["kind"], None, row["expires_at"])
        db.execute("UPDATE memories SET content_key = ? WHERE slot_id = ?", (key, row["slot_id"]))
    db.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(SCHEMA_VERSION),))
    db.execute("COMMIT")


class SqliteMemoryStore:
    def __init__(self, namespace: Namespace, connection: sqlite3.Connection, path: Path | None = None) -> None:
        self.namespace = namespace
        self._db = connection
        self._path = path
        self._lock: weakref.finalize | None = None  # held while open, so no restore can swap the file
        self._deleted = False  # a delete in the open transaction: backups are brought in line after it commits
        self._depth = 0

    @classmethod
    def open(cls, base_dir: Path, namespace: Namespace) -> SqliteMemoryStore:
        user_dir = Path(base_dir) / namespace.user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(user_dir, 0o700)
        path = user_dir / f"{namespace.memory_space}.db"
        lock = migrations.use_lock(path)
        try:
            db = cls._connect(path, namespace, lock)
        except BaseException:
            os.close(lock)
            raise
        store = cls(namespace, db, path)
        store._lock = weakref.finalize(store, os.close, lock)  # released on close, or if never closed
        return store

    @staticmethod
    def _connect(path: Path, namespace: Namespace, lock: int) -> sqlite3.Connection:
        is_new = not path.exists()
        db = migrations.connect(path, isolation_level=None)  # we manage transactions
        db.row_factory = sqlite3.Row
        os.chmod(path, 0o600)
        db.execute("PRAGMA secure_delete = ON")
        db.execute("PRAGMA temp_store = MEMORY")  # sorting and indexing never write text to a system temp folder
        db.execute("PRAGMA journal_mode = DELETE")
        if is_new:
            db.executescript(_SCHEMA + _IDEMPOTENCY_SCHEMA + _EMBEDDINGS_SCHEMA)
            db.executemany(
                "INSERT INTO meta VALUES (?, ?)",
                [("namespace", str(namespace)), ("schema_version", str(SCHEMA_VERSION))],
            )
        else:
            meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
            if meta.get("namespace") != str(namespace):
                db.close()
                raise ValueError(
                    f"{path} belongs to namespace {meta.get('namespace')!r}, "
                    f"not {str(namespace)!r}"
                )
            found = int(meta.get("schema_version", 0))
            if not 1 <= found <= migrations.latest_version():
                db.close()
                raise ValueError("Unsupported schema version; migration needed")
            if found < SCHEMA_VERSION:  # the two older upgrades below also get a backup first
                migrations.check_health(db)
                migrations.make_backup(path)
            if found == 1:  # v1 -> v2: add the embeddings table
                db.execute("BEGIN")
                db.execute(_EMBEDDINGS_SCHEMA.strip())
                db.execute("COMMIT")
                found = 2
            if found == 2:  # v2 -> v3: start time, identical-content key, idempotency
                _migrate_2_to_3(db)
        try:
            migrations.upgrade(db, path, take_backup=not is_new, lock=lock)
            migrations.tidy(path)
        except BaseException:
            db.close()
            raise
        return db

    @property
    def connection(self) -> sqlite3.Connection:
        """The open connection, for the repository of another package (the person model). Keep SQL in repo.py files."""
        return self._db

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self._depth:  # nested: join the outer transaction
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self._db.execute("BEGIN IMMEDIATE")  # wait for other writers now; a later upgrade would fail at once
        self._depth = 1
        try:
            yield
        except BaseException:
            self._deleted = False
            self._db.execute("ROLLBACK")
            raise
        else:
            self._db.execute("COMMIT")
            self._anchor()  # per commit, not only at close: not every program closes its store
            self._wipe_backups()
        finally:
            self._depth = 0

    def insert(self, record: MemoryRecord) -> MemoryRecord:
        marks = ", ".join("?" for _ in _COLUMNS)
        cursor = self._db.execute(
            f"INSERT INTO memories ({', '.join(_COLUMNS)}) VALUES ({marks})",
            _to_row(record),
        )
        return MemoryRecord(**{**record.__dict__, "slot_id": cursor.lastrowid})

    def get(self, memory_id: str) -> MemoryRecord | None:
        row = self._db.execute(
            "SELECT * FROM memories WHERE memory_id = ?", (memory_id,)
        ).fetchone()
        return _from_row(row) if row else None

    def replace(self, record: MemoryRecord) -> None:
        sets = ", ".join(f"{c} = ?" for c in _COLUMNS[1:])
        values = _to_row(record)
        self._db.execute(
            f"UPDATE memories SET {sets} WHERE memory_id = ?",
            values[1:] + [record.memory_id],
        )

    def find_by_content_key(self, key: str) -> MemoryRecord | None:
        row = self._db.execute(
            "SELECT * FROM memories WHERE content_key = ? AND status != 'deleted' "
            "ORDER BY slot_id LIMIT 1", (key,)
        ).fetchone()
        return _from_row(row) if row else None

    def get_idempotency(self, key: str) -> IdempotencyRow | None:
        row = self._db.execute("SELECT * FROM idempotency WHERE key = ?", (key,)).fetchone()
        return IdempotencyRow(**dict(row)) if row else None

    def put_idempotency(self, row: IdempotencyRow) -> None:
        self._db.execute(
            "INSERT INTO idempotency (key, action, memory_id, fingerprint, at) VALUES (?,?,?,?,?)",
            (row.key, row.action, row.memory_id, row.fingerprint, row.at),
        )

    def scrub_idempotency(self, memory_id: str, marker: str) -> None:
        """Keep the keys of a deleted memory but drop what they say about its content."""
        self._db.execute(
            "UPDATE idempotency SET fingerprint = ? WHERE memory_id = ?", (marker, memory_id)
        )

    def get_by_slots(self, slot_ids: list[int]) -> dict[int, MemoryRecord]:
        found: dict[int, MemoryRecord] = {}
        for start in range(0, len(slot_ids), 500):  # stay under SQLite's variable limit
            chunk = slot_ids[start : start + 500]
            marks = ", ".join("?" for _ in chunk)
            rows = self._db.execute(
                f"SELECT * FROM memories WHERE slot_id IN ({marks})", chunk
            ).fetchall()
            found.update({r["slot_id"]: _from_row(r) for r in rows})
        return found

    def iter_ids(self) -> Iterator[str]:
        for row in self._db.execute("SELECT memory_id FROM memories ORDER BY slot_id"):
            yield row["memory_id"]

    def count(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]

    def add_version(self, row: VersionRow) -> None:
        self._db.execute(
            "INSERT INTO memory_versions VALUES (?, ?, ?, ?, ?, ?)",
            (row.memory_id, row.version, row.content, row.changed_at,
             row.changed_by.value, row.reason),
        )

    def list_versions(self, memory_id: str) -> list[VersionRow]:
        rows = self._db.execute(
            "SELECT * FROM memory_versions WHERE memory_id = ? ORDER BY version",
            (memory_id,),
        ).fetchall()
        return [
            VersionRow(r["memory_id"], r["version"], r["content"], r["changed_at"],
                       Actor(r["changed_by"]), r["reason"])
            for r in rows
        ]

    def purge_versions(self, memory_id: str) -> None:
        self._db.execute("DELETE FROM memory_versions WHERE memory_id = ?", (memory_id,))
        self._deleted = True  # only called by delete: a backup must not keep what was deleted
        if not self._depth:
            self._wipe_backups()

    def _turn_text_removed(self, rows: int) -> None:
        """A backup must not keep turn text that was removed. Wiped once the transaction has committed."""
        if rows:
            self._deleted = True
            if not self._depth:
                self._wipe_backups()

    def _wipe_backups(self) -> None:
        if self._deleted and self._path is not None:
            migrations.reconcile_backups(self._path)
        self._deleted = False

    def add_use(self, row: UseRow) -> None:
        self._db.execute(
            "INSERT INTO memory_uses VALUES (?, ?, ?)",
            (row.memory_id, row.used_at, row.how.value),
        )

    def list_uses(self, memory_id: str) -> list[UseRow]:
        rows = self._db.execute(
            "SELECT * FROM memory_uses WHERE memory_id = ? ORDER BY used_at",
            (memory_id,),
        ).fetchall()
        return [UseRow(r["memory_id"], r["used_at"], UseKind(r["how"])) for r in rows]

    def uses_for(self, memory_ids: list[str]) -> dict[str, list[int]]:
        found: dict[str, list[int]] = {}
        for start in range(0, len(memory_ids), 500):
            chunk = memory_ids[start : start + 500]
            marks = ", ".join("?" for _ in chunk)
            rows = self._db.execute(
                f"SELECT memory_id, used_at FROM memory_uses WHERE memory_id IN ({marks}) "
                "ORDER BY used_at",
                chunk,
            ).fetchall()
            for r in rows:
                found.setdefault(r["memory_id"], []).append(r["used_at"])
        return found

    def iter_records(self) -> Iterator[MemoryRecord]:
        for row in self._db.execute("SELECT * FROM memories ORDER BY slot_id"):
            yield _from_row(row)

    def put_evidence(self, link: EvidenceLink) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO evidence_links VALUES (?, ?, ?, ?, ?, ?, ?)",
            (link.belief_id, link.evidence_id, link.role.value,
             link.evidence_kind.value, link.strength.value, int(link.active),
             link.added_at),
        )

    @staticmethod
    def _link(r: sqlite3.Row) -> EvidenceLink:
        return EvidenceLink(
            r["belief_id"], r["evidence_id"], EvidenceRole(r["role"]),
            EvidenceKind(r["evidence_kind"]), Strength(r["strength"]),
            bool(r["active"]), r["added_at"],
        )

    def evidence_for(self, belief_id: str) -> list[EvidenceLink]:
        rows = self._db.execute(
            "SELECT * FROM evidence_links WHERE belief_id = ?", (belief_id,)
        ).fetchall()
        return [self._link(r) for r in rows]

    def beliefs_using(self, evidence_id: str) -> list[EvidenceLink]:
        rows = self._db.execute(
            "SELECT * FROM evidence_links WHERE evidence_id = ?", (evidence_id,)
        ).fetchall()
        return [self._link(r) for r in rows]

    def add_label(self, memory_id: str, label: str | None, at: int, by: str) -> None:
        self._db.execute(
            "INSERT INTO label_history VALUES (?, ?, ?, ?)", (memory_id, label, at, by)
        )

    def list_labels(self, memory_id: str) -> list[tuple[str | None, int, str]]:
        rows = self._db.execute(
            "SELECT label, at, by FROM label_history WHERE memory_id = ? ORDER BY at",
            (memory_id,),
        ).fetchall()
        return [(r["label"], r["at"], r["by"]) for r in rows]

    def add_audit(self, row: AuditRow) -> None:
        with self.transaction():  # read the last hash and append under one lock
            last = self._db.execute(
                "SELECT audit_id, row_hash FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
            audit_id, prev = (last["audit_id"] + 1, last["row_hash"]) if last else (1, audit.FIRST)
            values = (audit_id, row.memory_id, row.action, row.actor.value, row.reason, row.at)
            self._db.execute(
                "INSERT INTO audit_log (audit_id, memory_id, action, actor, reason, at, prev_hash, row_hash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (*values, prev, audit.row_hash(prev, *values)),
            )

    def list_audit(self, memory_id: str | None = None) -> list[AuditRow]:
        if memory_id is None:
            rows = self._db.execute("SELECT * FROM audit_log ORDER BY audit_id").fetchall()
        else:
            rows = self._db.execute(
                "SELECT * FROM audit_log WHERE memory_id = ? ORDER BY audit_id",
                (memory_id,),
            ).fetchall()
        return [
            AuditRow(r["memory_id"], r["action"], Actor(r["actor"]), r["reason"], r["at"])
            for r in rows
        ]

    def index_version(self) -> int:
        row = self._db.execute("SELECT value FROM meta WHERE key = 'index_version'").fetchone()
        return int(row["value"]) if row else 0

    def bump_index_version(self) -> int:
        """Called inside the same transaction as any vector change; the index file must catch up."""
        version = self.index_version() + 1
        self._db.execute(
            "INSERT INTO meta (key, value) VALUES ('index_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(version),)
        )
        return version

    def embedding_model(self) -> tuple[str, str, int] | None:
        rows = dict(self._db.execute(
            "SELECT key, value FROM meta WHERE key LIKE 'embedding_%'"
        ).fetchall())
        if "embedding_model" not in rows:
            return None
        return rows["embedding_model"], rows["embedding_version"], int(rows["embedding_dim"])

    def set_embedding_model(self, name: str, version: str, dim: int) -> None:
        self._db.executemany(
            "INSERT OR REPLACE INTO meta VALUES (?, ?)",
            [("embedding_model", name), ("embedding_version", version),
             ("embedding_dim", str(dim))],
        )

    def put_embedding(
        self, slot_id: int, vector: np.ndarray, model_name: str, model_version: str
    ) -> None:
        current = self.embedding_model()
        vector = np.ascontiguousarray(vector, dtype=np.float32)
        if current is None:
            self.set_embedding_model(model_name, model_version, int(vector.shape[0]))
        elif current[:2] != (model_name, model_version):
            raise ModelMismatch(
                f"Namespace uses {current[0]} {current[1]}, got {model_name} {model_version}"
            )
        elif current[2] != vector.shape[0]:
            raise ModelMismatch(f"Expected dimension {current[2]}, got {vector.shape[0]}")
        self._db.execute(
            "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?, ?, ?)",
            (slot_id, model_name, model_version, int(vector.shape[0]), vector.tobytes()),
        )

    def get_embeddings(self, slot_ids: list[int]) -> dict[int, np.ndarray]:
        found: dict[int, np.ndarray] = {}
        for start in range(0, len(slot_ids), 500):
            chunk = slot_ids[start : start + 500]
            marks = ", ".join("?" for _ in chunk)
            rows = self._db.execute(
                f"SELECT slot_id, vector FROM embeddings WHERE slot_id IN ({marks})", chunk
            ).fetchall()
            found.update(
                {r["slot_id"]: np.frombuffer(r["vector"], dtype=np.float32) for r in rows}
            )
        return found

    def delete_embedding(self, slot_id: int) -> None:
        self._db.execute("DELETE FROM embeddings WHERE slot_id = ?", (slot_id,))

    def clear_embeddings(self) -> None:
        self._db.execute("DELETE FROM embeddings")
        self._db.execute("DELETE FROM meta WHERE key LIKE 'embedding_%'")

    def iter_embeddings(self) -> Iterator[tuple[int, np.ndarray]]:
        for row in self._db.execute("SELECT slot_id, vector FROM embeddings ORDER BY slot_id"):
            yield row["slot_id"], np.frombuffer(row["vector"], dtype=np.float32)

    def count_embeddings(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]

    # --- turn log, settings and pins (file 08 section 6, D-076) -------------------

    def insert_turn(self, turn: TurnRow) -> None:
        self._db.execute(
            "INSERT INTO turns (turn_id, conv_id, role, text, at, day, retention, erased_at, erased_reason) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (turn.turn_id, turn.conv_id, turn.role.value, turn.text, turn.at, turn.day, turn.retention.value,
             turn.erased_at, turn.erased_reason.value if turn.erased_reason else None),
        )

    def get_turn(self, turn_id: str) -> TurnRow | None:
        row = self._db.execute("SELECT * FROM turns WHERE turn_id = ?", (turn_id,)).fetchone()
        return _turn_from_row(row) if row else None

    def list_turns(self, conv_id: str) -> list[TurnRow]:
        rows = self._db.execute("SELECT * FROM turns WHERE conv_id = ? ORDER BY at, rowid", (conv_id,)).fetchall()
        return [_turn_from_row(r) for r in rows]

    def redact_turn(self, turn_id: str, text: str) -> bool:
        """Replace the text of a turn that still has text. False if it is erased, expired or missing."""
        cursor = self._db.execute(
            "UPDATE turns SET text = ?, retention = 'redacted' WHERE turn_id = ? AND retention IN ('keep', 'redacted')",
            (text, turn_id))
        self._turn_text_removed(cursor.rowcount)
        return cursor.rowcount == 1

    def erase_turn(self, turn_id: str, reason: ErasedReason, now: int) -> bool:
        """Empty the text of one turn. False if it has no text left or does not exist."""
        cursor = self._db.execute(
            "UPDATE turns SET text = '', retention = 'erased', erased_at = ?, erased_reason = ? "
            "WHERE turn_id = ? AND retention IN ('keep', 'redacted')", (now, reason.value, turn_id))
        if cursor.rowcount:
            recount.recount(self._db, now)  # in the same transaction as the erasing
        self._turn_text_removed(cursor.rowcount)
        return cursor.rowcount == 1

    def erase_conversation_turns(self, conv_id: str, now: int) -> int:
        cursor = self._db.execute(
            "UPDATE turns SET text = '', retention = 'erased', erased_at = ?, erased_reason = 'conversation_deleted' "
            "WHERE conv_id = ? AND retention IN ('keep', 'redacted')", (now, conv_id))
        if cursor.rowcount:
            recount.recount(self._db, now)  # in the same transaction as the erasing
        self._turn_text_removed(cursor.rowcount)
        return cursor.rowcount

    def count_expirable_turns(self, older_than: int) -> int:
        """Turns with text, older than the moment given, in conversations that are not pinned."""
        return self._db.execute(
            "SELECT COUNT(*) FROM turns WHERE at < ? AND retention IN ('keep', 'redacted') "
            "AND conv_id NOT IN (SELECT conv_id FROM pinned_conversations)", (older_than,)).fetchone()[0]

    def expire_turns(self, older_than: int, now: int) -> int:
        cursor = self._db.execute(
            "UPDATE turns SET text = '', retention = 'expired', erased_at = ?, erased_reason = 'retention' "
            "WHERE at < ? AND retention IN ('keep', 'redacted') "
            "AND conv_id NOT IN (SELECT conv_id FROM pinned_conversations)", (now, older_than))
        self._turn_text_removed(cursor.rowcount)
        return cursor.rowcount

    def get_setting(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def put_setting(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, value))

    def pin_conversation(self, conv_id: str, now: int) -> bool:
        """True if it was not pinned before."""
        cursor = self._db.execute(
            "INSERT INTO pinned_conversations (conv_id, pinned_at) VALUES (?, ?) ON CONFLICT (conv_id) DO NOTHING",
            (conv_id, now))
        return cursor.rowcount == 1

    def unpin_conversation(self, conv_id: str) -> bool:
        return self._db.execute("DELETE FROM pinned_conversations WHERE conv_id = ?", (conv_id,)).rowcount == 1

    def list_pinned(self) -> list[tuple[str, int]]:
        rows = self._db.execute("SELECT conv_id, pinned_at FROM pinned_conversations ORDER BY pinned_at, conv_id")
        return [(r["conv_id"], r["pinned_at"]) for r in rows]

    def _anchor(self) -> None:
        """Note the newest audit row outside the database. Never moves past a log that no longer matches."""
        try:
            if self._path is None or self._db.in_transaction:
                return
            last = self._db.execute(
                "SELECT audit_id, row_hash FROM audit_log ORDER BY audit_id DESC LIMIT 1").fetchone()
            old = audit.read_anchor(self._path)
            if old is not None:
                kept = self._db.execute("SELECT row_hash FROM audit_log WHERE audit_id = ?", (old[0],)).fetchone()
                if kept is None or kept["row_hash"] != old[1]:
                    return  # leave the evidence for `audit-verify`
            if last is not None and old != (last["audit_id"], last["row_hash"]):
                audit.write_anchor(self._path, last["audit_id"], last["row_hash"])
        except (OSError, ValueError, sqlite3.Error):
            return  # closing must not fail; `audit-verify` still checks the chain

    def close(self) -> None:
        self._anchor()
        self._db.close()
        if self._lock is not None:
            self._lock()

    # --- deletion journal and forgotten claims (file 08 section 7, task T-S2-09) ------------------------------------------

    @property
    def path(self) -> Path | None:
        return self._path

    def forget_activity(self, activity_id: str, now: int) -> bool:
        """Remove an activity's words here and, once committed, from the backups."""
        done = migrations.wipe_activity(self._db, activity_id, now)
        self._turn_text_removed(int(done))
        return done

    def activities_resting_only_on(self, memory_id: str) -> list[str]:
        """Activities that used this memory and have no other live source (a turn, or a memory not deleted)."""
        rows = self._db.execute(
            "SELECT a.activity_id FROM activities a WHERE a.forgotten_at IS NULL "
            "AND EXISTS (SELECT 1 FROM activity_mentions m WHERE m.activity_id = a.activity_id AND m.memory_id = ?) "
            "AND NOT EXISTS (SELECT 1 FROM activity_mentions m WHERE m.activity_id = a.activity_id "
            "AND (m.turn_id IS NOT NULL OR (m.memory_id IS NOT ? AND NOT EXISTS (SELECT 1 FROM memories s "
            "WHERE s.memory_id = m.memory_id AND s.status = 'deleted')))) ORDER BY a.activity_id",
            (memory_id, memory_id)).fetchall()
        return [r[0] for r in rows]

    def activity_words(self, activity_id: str) -> str:
        row = self._db.execute("SELECT name, project, stopped_at FROM activities WHERE activity_id = ?",
                               (activity_id,)).fetchone()
        items = self._db.execute("SELECT text FROM activity_items WHERE activity_id = ? ORDER BY item_id",
                                 (activity_id,)).fetchall()
        return " ".join([*(row or ()), *(r[0] for r in items)])

    def forget_open_questions(self, memory_id: str) -> None:
        """Blank what was read from this memory and is still waiting for the person's answer."""
        cursor = self._db.execute("UPDATE activity_mentions SET reading = '' WHERE memory_id = ? "
                                  "AND activity_id IS NULL AND reading <> ''", (memory_id,))
        self._turn_text_removed(cursor.rowcount)

    def forget_candidates(self, memory_id: str) -> None:
        """Blank the guesses that rest only on this memory."""
        self._turn_text_removed(migrations.wipe_candidates(self._db, memory_id))

    def claim_words(self, claim_id: str) -> str:
        row = self._db.execute("SELECT key, value, context FROM person_claims WHERE claim_id = ?",
                               (claim_id,)).fetchone()
        return " ".join(row) if row else ""

    def deletion_salt(self) -> str:
        """A secret random value for this file, so fingerprints of deleted text cannot be looked up in a word list."""
        row = self._db.execute("SELECT value FROM meta WHERE key = 'deletion_salt'").fetchone()
        if row:
            return row[0]
        salt = os.urandom(16).hex()
        self._db.execute("INSERT INTO meta VALUES ('deletion_salt', ?)", (salt,))
        return salt

    def journal_start(self, memory_id: str, reason: str, fingerprints: list[str], forgot_claims: bool, now: int) -> int:
        cursor = self._db.execute(
            "INSERT INTO deletion_journal (memory_id, reason, fingerprints, forgot_claims, started_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)", (memory_id, reason, json.dumps(fingerprints), int(forgot_claims), now, now))
        return int(cursor.lastrowid)

    def journal_step(self, journal_id: int, step: int, now: int) -> None:
        # Never backwards, and not on a finished row: another connection's recovery may have got further already.
        self._db.execute("UPDATE deletion_journal SET step = MAX(step, ?), updated_at = ? "
                         "WHERE journal_id = ? AND state = 'started'", (step, now, journal_id))

    def journal_finish(self, journal_id: int, state: JournalState, sweep: str, step: int, now: int) -> None:
        self._db.execute("UPDATE deletion_journal SET state = ?, sweep = ?, step = ?, fingerprints = '[]', "
                         "updated_at = ? WHERE journal_id = ?", (state.value, sweep, step, now, journal_id))

    @staticmethod
    def _journal_row(r: sqlite3.Row) -> JournalRow:
        return JournalRow(r["journal_id"], r["memory_id"], DeleteReason(r["reason"]), JournalState(r["state"]),
                          r["step"], tuple(json.loads(r["fingerprints"])), bool(r["forgot_claims"]), r["sweep"],
                          r["started_at"], r["updated_at"])

    def journal_open(self) -> list[JournalRow]:
        rows = self._db.execute("SELECT * FROM deletion_journal WHERE state = 'started' ORDER BY journal_id").fetchall()
        return [self._journal_row(r) for r in rows]

    def journal_get(self, journal_id: int) -> JournalRow | None:
        row = self._db.execute("SELECT * FROM deletion_journal WHERE journal_id = ?", (journal_id,)).fetchone()
        return self._journal_row(row) if row else None

    def journal_for(self, memory_id: str) -> list[JournalRow]:
        rows = self._db.execute("SELECT * FROM deletion_journal WHERE memory_id = ? ORDER BY journal_id",
                                (memory_id,)).fetchall()
        return [self._journal_row(r) for r in rows]

    def claims_resting_only_on(self, memory_id: str) -> list[str]:
        """Claims this memory supports that have no other live supporting source: a turn, or a memory not deleted.
        They still hold their words. Sources deleted one after another count; contradicting evidence does not."""
        rows = self._db.execute(
            "SELECT c.claim_id FROM person_claims c WHERE c.forgotten_at IS NULL "
            "AND EXISTS (SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.claim_id AND e.memory_id = ? "
            "AND e.polarity = 'support') "
            "AND NOT EXISTS (SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.claim_id "
            "AND e.polarity = 'support' AND (e.turn_id IS NOT NULL OR (e.memory_id IS NOT ? AND NOT EXISTS (SELECT 1 FROM memories s "
            "WHERE s.memory_id = e.memory_id AND s.status = 'deleted')))) ORDER BY c.claim_id",
            (memory_id, memory_id)).fetchall()
        return [r[0] for r in rows]

    def memory_ties(self) -> list[tuple[str, str, str]]:
        """(kind, kept or summary, copy or original) for every merge and summary not undone (design 29)."""
        return [(r[0], r[1], r[2]) for r in self._db.execute(
            "SELECT kind, kept_id, other_id FROM memory_merges WHERE kind <> 'refused' AND undone_at IS NULL")]

    def restore_untied(self, now: int) -> None:
        """Where the kept memory or summary of a tie is deleted and its copy or original is not, put that one back as
        it was. Joins the caller's transaction."""
        rows = self._db.execute(
            "SELECT m.row_id, m.other_id, m.was_status, m.was_dont_raise FROM memory_merges m "
            "JOIN memories k ON k.memory_id = m.kept_id AND k.status = 'deleted' "
            "JOIN memories o ON o.memory_id = m.other_id AND o.status <> 'deleted' "
            "WHERE m.kind <> 'refused' AND m.undone_at IS NULL").fetchall()
        for row in rows:
            self.put_back(row["other_id"], row["was_status"], bool(row["was_dont_raise"]), now)
            self._db.execute("UPDATE memory_merges SET undone_at = ? WHERE row_id = ?", (now, row["row_id"]))

    def put_back(self, memory_id: str, status: str, dont_raise: bool, now: int) -> None:
        self._db.execute("UPDATE memories SET status = ?, dont_raise = ?, updated_at = ? "
                         "WHERE memory_id = ? AND status = 'archived'", (status, int(dont_raise), now, memory_id))

    def recount_support(self, now: int) -> None:
        """Take erased support out of the claim counts. Joins the caller's transaction."""
        recount.recount(self._db, now)

    def add_memory_statement(self, memory_id: str, kind: str, at: int) -> None:
        """The person themselves typed, edited or confirmed this memory. An id and a code, no words."""
        self._db.execute("INSERT INTO memory_statements (memory_id, kind, at) VALUES (?, ?, ?)", (memory_id, kind, at))

    def forget_claim(self, claim_id: str, now: int) -> None:
        """Replace a claim's words by a marker. An active claim is closed as retracted. Its id, evidence ids and
        history stay."""
        row = self._db.execute("SELECT status, layer, alpha, beta FROM person_claims WHERE claim_id = ?",
                               (claim_id,)).fetchone()
        if row is None:
            raise KeyError(claim_id)
        if row["status"] == "active":
            self._db.execute(
                "UPDATE person_claims SET key = 'forgotten', value = 'forgotten', context = '', status = 'retracted', "
                "updated_at = ?, forgotten_at = ? WHERE claim_id = ?", (now, now, claim_id))
            self._db.execute(
                "INSERT INTO claim_history (claim_id, event, at, layer, alpha, beta) VALUES (?, 'retracted', ?, ?, ?, ?)",
                (claim_id, now, row["layer"], row["alpha"], row["beta"]))
        else:
            self._db.execute(
                "UPDATE person_claims SET key = 'forgotten', value = 'forgotten', context = '', forgotten_at = ? "
                "WHERE claim_id = ?", (now, claim_id))


def _turn_from_row(row: sqlite3.Row) -> TurnRow:
    return TurnRow(row["turn_id"], row["conv_id"], TurnRole(row["role"]), row["text"], row["at"], row["day"],
                   Retention(row["retention"]), row["erased_at"],
                   ErasedReason(row["erased_reason"]) if row["erased_reason"] else None)


# --- the Forget control (the rules are in forget.py) --------------------------


def forget_request(db: sqlite3.Connection, request_id: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM forget_requests WHERE request_id = ?", (request_id,)).fetchone()


def forget_open_requests(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("SELECT * FROM forget_requests WHERE state = 'open' ORDER BY started_at, rowid").fetchall()


def forget_add_request(db: sqlite3.Connection, request_id: str, kind: str, ident: str, prints: str, now: int) -> None:
    db.execute("INSERT INTO forget_requests (request_id, target_kind, target_id, fingerprints, state, started_at, "
               "updated_at) VALUES (?, ?, ?, ?, 'open', ?, ?)", (request_id, kind, ident, prints, now, now))


def forget_update_request(db: sqlite3.Connection, request_id: str, now: int, *, confirmed: bool = False,
                          done: bool = False) -> None:
    db.execute("UPDATE forget_requests SET updated_at = ?, confirmed = MAX(confirmed, ?), "
               "state = CASE WHEN ? THEN 'done' ELSE state END, "
               "fingerprints = CASE WHEN ? THEN '[]' ELSE fingerprints END WHERE request_id = ?",
               (now, int(confirmed), int(done), int(done), request_id))


def forget_items(db: sqlite3.Connection, request_id: str) -> dict[tuple[str, str], str]:
    rows = db.execute("SELECT kind, id, choice FROM forget_items WHERE request_id = ?", (request_id,))
    return {(r[0], r[1]): r[2] for r in rows}


def forget_set_item(db: sqlite3.Connection, request_id: str, kind: str, ident: str, choice: str) -> None:
    db.execute("INSERT OR REPLACE INTO forget_items VALUES (?, ?, ?, ?)", (request_id, kind, ident, choice))


def forget_add_journal(db: sqlite3.Connection, request_id: str, memory_ids: str, claim_ids: str, prints: str,
                       now: int) -> int:
    cursor = db.execute(
        "INSERT INTO forget_journals (request_id, memory_ids, claim_ids, fingerprints, state, started_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'started', ?, ?)", (request_id, memory_ids, claim_ids, prints, now, now))
    return int(cursor.lastrowid)


def forget_journal(db: sqlite3.Connection, journal_id: int) -> sqlite3.Row:
    return db.execute("SELECT * FROM forget_journals WHERE journal_id = ?", (journal_id,)).fetchone()


def forget_journal_prints(db: sqlite3.Connection, journal_id: int, prints: str) -> None:
    db.execute("UPDATE forget_journals SET fingerprints = ? WHERE journal_id = ?", (prints, journal_id))


def forget_open_journals(db: sqlite3.Connection) -> list[int]:
    return [r[0] for r in db.execute("SELECT journal_id FROM forget_journals WHERE state = 'started' "
                                     "ORDER BY journal_id")]


def forget_finish_journal(db: sqlite3.Connection, journal_id: int, state: str, sweep: str, now: int) -> None:
    db.execute("UPDATE forget_journals SET state = ?, sweep = ?, fingerprints = '[]', updated_at = ? "
               "WHERE journal_id = ?", (state, sweep, now, journal_id))


def forget_requests_in(db: sqlite3.Connection) -> list[tuple[str, list[tuple]]]:
    """Every row of the request tables, to carry into a restored copy: what was held stays held."""
    found = []
    for table in ("forget_requests", "forget_items"):
        found.append((table, [tuple(r) for r in db.execute(f"SELECT * FROM {table}")]))
    rows = db.execute("SELECT key, value FROM settings WHERE key = 'write_requests'")
    found.append(("settings", [tuple(r) for r in rows]))  # requests recognised in the chat, not yet chosen
    return found


def item_texts(db: sqlite3.Connection, kind: str, ident: str) -> list[str]:
    """The words of one derived item, old versions included. Empty when it is gone."""
    if kind == "memory":
        rows = db.execute("SELECT content FROM memories WHERE memory_id = ? AND status <> 'deleted' UNION ALL "
                          "SELECT content FROM memory_versions WHERE memory_id = ?", (ident, ident))
    elif kind == "claim":
        rows = db.execute("SELECT value || ' ' || context FROM person_claims WHERE claim_id = ? "
                          "AND forgotten_at IS NULL", (ident,))
    elif kind == "candidate":
        rows = db.execute("SELECT value || ' ' || context FROM claim_candidates WHERE candidate_id = ? "
                          "AND status <> 'forgotten'", (ident,))
    elif kind == "activity":
        rows = db.execute("SELECT name || ' ' || project || ' ' || stopped_at FROM activities WHERE activity_id = ? "
                          "AND forgotten_at IS NULL", (ident,))
    elif kind == "activity_item":
        rows = db.execute("SELECT text FROM activity_items WHERE item_id = ?", (ident,))
    else:
        return []
    return [r[0] for r in rows]


def item_activity(db: sqlite3.Connection, item_id: str) -> str | None:
    row = db.execute("SELECT activity_id FROM activity_items WHERE item_id = ?", (item_id,)).fetchone()
    return None if row is None else str(row[0])


def blank_candidate(db: sqlite3.Connection, candidate_id: str) -> None:
    db.execute("UPDATE claim_candidates SET key = 'forgotten', value = 'forgotten', context = '', status = 'forgotten' "
               "WHERE candidate_id = ? AND status <> 'forgotten'", (candidate_id,))


def delete_activity_item(db: sqlite3.Connection, item_id: str) -> None:
    db.execute("DELETE FROM activity_items WHERE item_id = ?", (item_id,))


def blank_turn_questions(db: sqlite3.Connection, turn_id: str) -> None:
    db.execute("UPDATE activity_mentions SET reading = '' WHERE turn_id = ? AND activity_id IS NULL", (turn_id,))


def turn_text(db: sqlite3.Connection, turn_id: str) -> str:
    """The text a message still has, or nothing."""
    row = db.execute("SELECT text FROM turns WHERE turn_id = ? AND retention IN ('keep', 'redacted')",
                     (turn_id,)).fetchone()
    return "" if row is None else row[0]


def kept_words(db: sqlite3.Connection) -> list[str]:
    """Words that are meant to stay, so the sweep does not report them."""
    queries = ("SELECT content FROM memories WHERE status <> 'deleted'",
               "SELECT v.content FROM memory_versions v JOIN memories m USING (memory_id) WHERE m.status <> 'deleted'",
               "SELECT key || ' ' || value || ' ' || context FROM person_claims WHERE forgotten_at IS NULL",
               "SELECT name || ' ' || project || ' ' || stopped_at FROM activities WHERE forgotten_at IS NULL",
               "SELECT text FROM activity_items", "SELECT text FROM turns WHERE text <> ''",
               "SELECT subject FROM use_limits")
    return [r[0] for query in queries for r in db.execute(query)]


# --- limits on use (the rules are in limits.py) -------------------------------


def limit_rows(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("SELECT limit_id, subject, vector, uses, source_memory, created_at FROM use_limits "
                      "ORDER BY created_at, rowid").fetchall()


def add_limit(db: sqlite3.Connection, limit_id: str, subject: str, vector: bytes, uses: str, source: str | None,
              at: int) -> None:
    db.execute("INSERT INTO use_limits (limit_id, subject, vector, uses, source_memory, created_at) "
               "VALUES (?, ?, ?, ?, ?, ?)", (limit_id, subject, vector, uses, source, at))


def delete_limit(db: sqlite3.Connection, limit_id: str) -> bool:
    return db.execute("DELETE FROM use_limits WHERE limit_id = ?", (limit_id,)).rowcount == 1


def limit_items(db: sqlite3.Connection) -> dict[str, set[str]]:
    return {r[0]: set(r[1].split()) for r in db.execute("SELECT memory_id, uses FROM use_limit_items ORDER BY rowid")}


def add_limit_item(db: sqlite3.Connection, memory_id: str, uses: set[str], at: int) -> None:
    merged = uses | limit_items(db).get(memory_id, set())
    db.execute("INSERT OR REPLACE INTO use_limit_items (memory_id, uses, created_at) VALUES (?, ?, ?)",
               (memory_id, " ".join(sorted(merged)), at))


def delete_limit_item(db: sqlite3.Connection, memory_id: str) -> bool:
    return db.execute("DELETE FROM use_limit_items WHERE memory_id = ?", (memory_id,)).rowcount == 1


# --- trust status (the rules are in trust.py) ---------------------------------


def gone_nodes(db: sqlite3.Connection) -> set[tuple[str, str]]:
    deleted = db.execute("SELECT 'memory', memory_id FROM memories WHERE status = 'deleted'")
    return {(r[0], r[1]) for r in deleted}


def erased_turn_ids(db: sqlite3.Connection) -> set[str]:
    """Messages whose text the person erased. They still count as where something came from (D-108)."""
    return {r[0] for r in db.execute("SELECT turn_id FROM turns WHERE retention = 'erased'")}


def turn_ids(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute("SELECT turn_id FROM turns")]


def inactive_evidence_groups(db: sqlite3.Connection) -> set[str]:
    """The lineage group ids of support links that are switched off."""
    return {r[0] for r in db.execute(
        "SELECT 'ev:' || belief_id || ':' || evidence_id FROM evidence_links WHERE active = 0")}


def memory_statements(db: sqlite3.Connection) -> list[tuple[str, str]]:
    return [(r[0], r[1]) for r in db.execute("SELECT memory_id, kind FROM memory_statements")]


# --- merges and summaries (the rules are in consolidate.py) -------------------


def add_merge(db: sqlite3.Connection, merge_id: int | None, kind: str, kept: str, other: str, group: str | None,
              was_status: str | None, was_dont_raise: bool | None, at: int) -> int:
    """One row. Without a `merge_id` the row starts a new one; returns it."""
    if merge_id is None:
        merge_id = db.execute("SELECT COALESCE(MAX(merge_id), 0) + 1 FROM memory_merges").fetchone()[0]
    db.execute("INSERT INTO memory_merges (merge_id, kind, kept_id, other_id, group_id, was_status, was_dont_raise, at) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (merge_id, kind, kept, other, group, was_status,
                None if was_dont_raise is None else int(was_dont_raise), at))
    return merge_id


def merge_rows(db: sqlite3.Connection, since: int, merge_id: int | None = None) -> list[sqlite3.Row]:
    """Rows that can still be undone: made at or after `since`, both memories still there."""
    return db.execute(
        "SELECT m.* FROM memory_merges m "
        "JOIN memories k ON k.memory_id = m.kept_id AND k.status <> 'deleted' "
        "JOIN memories o ON o.memory_id = m.other_id AND o.status <> 'deleted' "
        "WHERE m.kind <> 'refused' AND m.undone_at IS NULL AND m.at >= ? AND (? IS NULL OR m.merge_id = ?) "
        "ORDER BY m.merge_id DESC, m.row_id", (since, merge_id, merge_id)).fetchall()


def set_merge_undone(db: sqlite3.Connection, merge_id: int, now: int) -> None:
    db.execute("UPDATE memory_merges SET undone_at = ? WHERE merge_id = ?", (now, merge_id))


def refused_pairs(db: sqlite3.Connection) -> set[frozenset[str]]:
    return {frozenset((r[0], r[1]))
            for r in db.execute("SELECT kept_id, other_id FROM memory_merges WHERE kind = 'refused'")}


# --- lineage (the rules are in lineage.py) ------------------------------------


def insert_lineage(db: sqlite3.Connection, rows: list[tuple]) -> None:
    db.executemany(
        "INSERT INTO lineage_links (output_kind, output_id, input_kind, input_id, group_id, method, maker, "
        "maker_version, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)


def insert_lineage_mark(db: sqlite3.Connection, kind: str, ident: str, at: int) -> None:
    db.execute("INSERT INTO lineage_unknown (kind, id, at) SELECT ?, ?, ? WHERE NOT EXISTS "
               "(SELECT 1 FROM lineage_unknown WHERE kind = ? AND id = ?)", (kind, ident, at, kind, ident))


def lineage_support(db: sqlite3.Connection) -> list[tuple]:
    """Every support link, from the view over all the link tables."""
    return [tuple(r) for r in db.execute(
        "SELECT output_kind, output_id, input_kind, input_id, group_id FROM lineage WHERE group_id IS NOT NULL")]


def lineage_marks(db: sqlite3.Connection) -> set[tuple[str, str]]:
    return {(r[0], r[1]) for r in db.execute("SELECT kind, id FROM lineage_unknown")}


def live_ids(db: sqlite3.Connection, table: str, column: str, condition: str) -> list[str]:
    """For the fixed names in `lineage.DERIVED` only, never for anything a caller was given."""
    return [str(r[0]) for r in db.execute(f"SELECT {column} FROM {table} WHERE {condition}")]


def check_audit(db_path: Path) -> str | None:
    """Recompute the audit chain. Returns the first problem, or None."""
    if not db_path.is_file():
        return "there is no database"
    try:
        anchor = audit.read_anchor(db_path)  # before the rows, so a session ending meanwhile is no alarm
    except (OSError, ValueError) as error:
        return f"the anchor file cannot be read ({error})"
    # mode=rw, not ro: after a crash SQLite must be able to finish its own recovery. Only reads follow.
    with closing(migrations.connect(f"{db_path.resolve().as_uri()}?mode=rw", uri=True)) as db:
        if migrations.version_of(db) < 6:
            return "the audit log is not chained yet; open EQ once to upgrade"
        guards = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'trigger' AND name IN "
                            "('audit_no_update', 'audit_no_delete', 'audit_append_only')").fetchone()[0]
        if guards != 3:
            return "the append-only guard is missing"
        prev, seen = audit.FIRST, {}
        for audit_id, *fields, stored_prev, stored in db.execute(
                "SELECT audit_id, memory_id, action, actor, reason, at, prev_hash, row_hash "
                "FROM audit_log ORDER BY audit_id"):
            try:
                expected = audit.row_hash(prev, audit_id, *fields)
            except (TypeError, ValueError):  # a value no release of EQ writes
                expected = None
            if stored_prev != prev or stored != expected:
                return f"broken at audit row {audit_id}"
            prev = seen[audit_id] = stored
    if anchor is not None and seen.get(anchor[0]) != anchor[1]:
        return f"the log no longer matches the anchor at audit row {anchor[0]}: rows were removed or rewritten"
    return None
