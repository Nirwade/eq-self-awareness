"""Training manifest gate. This is the only code that writes `training_manifest` rows.

A candidate row can be added only when `use_in_training` is allowed at that moment. The row is added with eligible = 0:
becoming eligible needs a written approval record, which is a later task (T-S2-11). A refused add writes no row.
"""

from __future__ import annotations

from .ledger import ConsentDenied, ConsentError, ConsentLedger

SCHEMA = """
CREATE TABLE IF NOT EXISTS training_manifest (
  example_id TEXT PRIMARY KEY, source_memory_id TEXT, consent_scope TEXT NOT NULL,
  eligible INTEGER NOT NULL DEFAULT 0, approved_by TEXT, approved_at INTEGER,
  dataset_version TEXT, used_in_model TEXT, deleted INTEGER NOT NULL DEFAULT 0);
"""
SCOPE = "use_in_training"


class TrainingManifestGate:
    def __init__(self, ledger: ConsentLedger) -> None:
        self._ledger = ledger
        ledger.db.executescript(SCHEMA)
        ledger.db.commit()

    def add_candidate(self, ns: str, example_id: str, source_memory_id: str | None = None) -> None:
        """Add a not-yet-eligible row, or raise ConsentDenied (no row written)."""
        if not isinstance(example_id, str) or not example_id:
            raise ConsentError("example_id must be a non-empty string")
        self._ledger.require(ns, SCOPE, "manifest_add")
        with self._ledger.db:
            self._ledger.db.execute(
                "INSERT OR IGNORE INTO training_manifest(example_id, source_memory_id, consent_scope, eligible) "
                "VALUES(?,?,?,0)",
                (example_id, source_memory_id, SCOPE),
            )

    def count(self) -> int:
        return int(self._ledger.db.execute("SELECT COUNT(*) FROM training_manifest").fetchone()[0])


__all__ = ["ConsentDenied", "TrainingManifestGate"]
