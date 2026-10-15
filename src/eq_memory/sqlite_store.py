"""SQLite implementation of the memory store. The only SQLite-specific module.

One database file per namespace: <base_dir>/<user_id>/<memory_space>.db.
The directory is owner-only (0700) and the file is owner-only (0600).
`secure_delete` is on so deleted content is overwritten in the file, not left
in free pages.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from eq_memory.model import (
    SCHEMA_VERSION,
    Actor,
    AuditRow,
    ConfidenceBand,
    EmotionalLabel,
    EvidenceKind,
    EvidenceLink,
    EvidenceRole,
    ImportanceBy,
    Kind,
    Lifetime,
    MemoryRecord,
    Namespace,
    SourceType,
    Status,
    Strength,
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
    deleted_at INTEGER
);
CREATE INDEX memories_kind ON memories (kind, status);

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

_COLUMNS = [
     "memory_id", "namespace", "kind", "content", "source_type", "source_ref",
     "created_at", "importance", "importance_by", "protected", "dont_raise",
     "restricted", "emotional_label", "lifetime", "expires_at", "status",
     "confidence_band", "support_count", "contradict_count", "accessibility", "version",
     "schema_version", "updated_at", "deleted_at",
]


def _to_row(r: MemoryRecord) -> list:
    return [
        r.memory_id, r.namespace, r.kind.value, r.content, r.source_type.value,
        r.source_ref, r.created_at, r.importance, r.importance_by.value,
        int(r.protected), int(r.dont_raise), int(r.restricted),
        r.emotional_label.value if r.emotional_label else None, r.lifetime.value,
        r.expires_at, r.status.value, r.confidence_band.value, r.support_count,
        r.contradict_count, r.accessibility, r.version, r.schema_version,
        r.updated_at, r.deleted_at,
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
    )


class SqliteMemoryStore:
    def __init__(self, namespace: Namespace, connection: sqlite3.Connection) -> None:
        self.namespace = namespace
        self._db = connection
        self._depth = 0

    @classmethod
    def open(cls, base_dir: Path, namespace: Namespace) -> SqliteMemoryStore:
        user_dir = Path(base_dir) / namespace.user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(user_dir, 0o700)
        path = user_dir / f"{namespace.memory_space}.db"
        is_new = not path.exists()
        db = sqlite3.connect(path, isolation_level=None)  # we manage transactions
        db.row_factory = sqlite3.Row
        os.chmod(path, 0o600)
        db.execute("PRAGMA secure_delete = ON")
        db.execute("PRAGMA journal_mode = DELETE")
        if is_new:
            db.executescript(_SCHEMA)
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
            if int(meta.get("schema_version", 0)) != SCHEMA_VERSION:
                db.close()
                raise ValueError("Unsupported schema version; migration needed")
        return cls(namespace, db)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self._depth:  # nested: join the outer transaction
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self._db.execute("BEGIN")
        self._depth = 1
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        else:
            self._db.execute("COMMIT")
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
        self._db.execute(
            "INSERT INTO audit_log (memory_id, action, actor, reason, at) "
            "VALUES (?, ?, ?, ?, ?)",
            (row.memory_id, row.action, row.actor.value, row.reason, row.at),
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

    def close(self) -> None:
        self._db.close()
