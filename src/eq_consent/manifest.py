"""Training manifest gate. This is the only code that writes `training_manifest` rows.

A candidate row can be added only when `use_in_training` is allowed at that moment. The row is added with eligible = 0:
a row can be eligible only with both a consent record and an approval record, which the database enforces. Nothing
here makes a row eligible: the approval step is not built (T-S7). A refused add writes no row.

Consent that runs out by time writes nothing, so whoever later reads eligible rows must check consent again then.
"""

from __future__ import annotations

import sqlite3

from .ledger import ConsentDenied, ConsentError, ConsentLedger

SCOPE = "use_in_training"

# The database itself refuses an eligible row without both records (T-S2-11). The consent record is the ledger's own
# grant for this namespace, in force at the approval time; the approval record is approved_by and approved_at.
_TABLE = f"""
CREATE TABLE IF NOT EXISTS training_manifest (
  ns TEXT NOT NULL, example_id TEXT NOT NULL, source_memory_id TEXT, consent_scope TEXT NOT NULL,
  eligible INTEGER NOT NULL DEFAULT 0, approved_by TEXT, approved_at INTEGER,
  dataset_version TEXT, used_in_model TEXT, deleted INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (ns, example_id),
  CHECK (eligible IN (0, 1)),
  CHECK (eligible = 0 OR (
    ns <> '' AND deleted = 0 AND consent_scope = '{SCOPE}'
    AND approved_by IS NOT NULL AND length(trim(approved_by)) > 0
    AND approved_at IS NOT NULL AND typeof(approved_at) = 'integer')));
"""
_NO_CONSENT = """NOT EXISTS (
    SELECT 1 FROM consent c WHERE c.ns = {row}.ns AND c.scope = {row}.consent_scope AND c.granted = 1
      AND c.at <= {row}.approved_at AND (c.expires_at IS NULL OR c.expires_at > {row}.approved_at))"""
_GUARDS = [
    f"""
CREATE TRIGGER IF NOT EXISTS training_manifest_consent_{event} BEFORE {event.upper()} ON training_manifest
WHEN NEW.eligible = 1 AND {_NO_CONSENT.format(row="NEW")}
BEGIN SELECT RAISE(ABORT, 'eligible needs a consent record in force at the approval time'); END
"""
    for event in ("insert", "update")
] + [
    # A grant taken back, replaced, renewed or removed ends eligibility. Granting again does not bring it back.
    f"""
CREATE TRIGGER IF NOT EXISTS training_manifest_after_consent_{event} AFTER {event.upper()} ON consent
BEGIN UPDATE training_manifest SET eligible = 0
  WHERE eligible = 1 AND {_NO_CONSENT.format(row="training_manifest")}; END
"""
    for event in ("insert", "update", "delete")
]

# A table made before T-S2-11 has no namespace and no guard. Its rows are kept, never eligible: nobody can say whose
# consent they had, and '' is not a namespace anyone can grant.
_UPGRADE = [
    "ALTER TABLE training_manifest RENAME TO training_manifest_v0",
    _TABLE,
    """INSERT INTO training_manifest
  SELECT '', example_id, source_memory_id, consent_scope, 0, approved_by, approved_at, dataset_version,
         used_in_model, deleted FROM training_manifest_v0""",
    "DROP TABLE training_manifest_v0",
]


def _prepare(db: sqlite3.Connection) -> None:
    """Make or upgrade the table and its guards, all or nothing. The old shape is looked for under the write lock,
    so two programs opening at once cannot both upgrade."""
    db.commit()
    db.execute("BEGIN IMMEDIATE")
    try:
        columns = [r[1] for r in db.execute("PRAGMA table_info(training_manifest)")]
        for statement in [*(_UPGRADE if columns and "ns" not in columns else [_TABLE]), *_GUARDS]:
            db.execute(statement)
        db.commit()
    except BaseException:
        db.rollback()
        raise


class TrainingManifestGate:
    def __init__(self, ledger: ConsentLedger) -> None:
        self._ledger = ledger
        _prepare(ledger.db)

    def add_candidate(self, ns: str, example_id: str, source_memory_id: str | None = None) -> None:
        """Add a not-yet-eligible row, or raise ConsentDenied (no row written)."""
        if not isinstance(example_id, str) or not example_id:
            raise ConsentError("example_id must be a non-empty string")
        self._ledger.require(ns, SCOPE, "manifest_add")
        with self._ledger.db:
            self._ledger.db.execute(
                "INSERT OR IGNORE INTO training_manifest(ns, example_id, source_memory_id, consent_scope, eligible) "
                "VALUES(?,?,?,?,0)",
                (ns, example_id, source_memory_id, SCOPE),
            )

    def count(self) -> int:
        return int(self._ledger.db.execute("SELECT COUNT(*) FROM training_manifest").fetchone()[0])


__all__ = ["ConsentDenied", "TrainingManifestGate"]
