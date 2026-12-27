"""Counting what claims rest on, without erased support (design 27 section 6, task T-S2-16).

Claim evidence cannot be edited. Support whose source was erased is listed by id in `no_longer_counts`, and every
count skips what is listed. A source is erased when its memory is deleted or its message's text was erased by the
person. Text that expired or was redacted still counts (D-076). The same code runs on the live file and on copies
(backups, restored files), so they agree. Works on a plain connection; the caller holds the transaction.
"""

from __future__ import annotations

import sqlite3

DEMOTE_BELOW = 0.4  # spec 09 section 9; the same number as eq_person.model.DEMOTE_BELOW

_LIVE = "AND evidence_id NOT IN (SELECT evidence_id FROM no_longer_counts)"
# One count per source type, polarity and day. The row counted at the time stands for its day; if its source was
# erased, another row of the same day does.
_TOTAL = ("SELECT IFNULL(SUM(w), 0) FROM (SELECT COALESCE(MAX(CASE WHEN counted = 1 THEN weight END), MAX(weight)) "
          f"AS w FROM claim_evidence WHERE claim_id = ? AND polarity = ? {_LIVE} GROUP BY source_type, day)")
_ERASED = (
    "SELECT e.evidence_id, CASE WHEN e.turn_id IS NULL THEN 'memory_deleted' ELSE 'turn_erased' END, ? "
    "FROM claim_evidence e WHERE (EXISTS (SELECT 1 FROM memories m WHERE m.memory_id = e.memory_id "
    "AND m.status = 'deleted') OR EXISTS (SELECT 1 FROM turns t WHERE t.turn_id = e.turn_id "
    "AND t.retention = 'erased')) AND e.evidence_id NOT IN (SELECT evidence_id FROM no_longer_counts)")


def totals(db: sqlite3.Connection, claim_id: str) -> tuple[float, float]:
    """alpha and beta: the prior of 1 and 1 plus the evidence that still counts."""
    alpha, beta = (db.execute(_TOTAL, (claim_id, polarity)).fetchone()[0] for polarity in ("support", "contradict"))
    return 1.0 + alpha, 1.0 + beta


def recount(db: sqlite3.Connection, now: int) -> int:
    """List the support whose source has been erased and recount the claims that used it. Returns how many rows were
    newly listed. A closed claim keeps its numbers; an active one that falls below 0.4 is superseded."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'no_longer_counts'").fetchone():
        return 0  # a copy from before version 15: it is recounted when it is upgraded
    found = db.execute(_ERASED, (now,)).fetchall()
    if not found:
        return 0
    db.executemany("INSERT INTO no_longer_counts (evidence_id, reason, at) VALUES (?, ?, ?)",
                   [tuple(row) for row in found])
    claims = {db.execute("SELECT claim_id FROM claim_evidence WHERE evidence_id = ?", (row[0],)).fetchone()[0]
              for row in found}
    for claim_id in sorted(claims):
        row = db.execute("SELECT status, layer FROM person_claims WHERE claim_id = ?", (claim_id,)).fetchone()
        if row[0] != "active":
            continue
        alpha, beta = totals(db, claim_id)
        demoted = alpha / (alpha + beta) < DEMOTE_BELOW
        db.execute("UPDATE person_claims SET alpha = ?, beta = ?, status = ? WHERE claim_id = ?",
                   (alpha, beta, "superseded" if demoted else "active", claim_id))
        if demoted:
            db.execute("INSERT INTO claim_history (claim_id, event, at, layer, alpha, beta) "
                       "VALUES (?, 'demoted', ?, ?, ?, ?)", (claim_id, now, row[1], alpha, beta))
    return len(found)
