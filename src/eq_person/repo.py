"""All SQL of the person model lives here (file 08 section 2). Callers pass the store's connection."""

from __future__ import annotations

import sqlite3

from eq_memory.migrations import recount
from eq_person.model import (
    Candidate,
    CandidateEvidence,
    CandidateStatus,
    Claim,
    ClaimStatus,
    Event,
    EvidenceRow,
    HistoryRow,
    Layer,
    Polarity,
    SourceType,
)


def _claim(row: sqlite3.Row) -> Claim:
    return Claim(row["claim_id"], row["key"], row["value"], row["context"], bool(row["transient"]),
                 bool(row["exclusive"]), Layer(row["layer"]),
                 ClaimStatus(row["status"]), row["alpha"], row["beta"], bool(row["user_confirmed"]),
                 row["created_at"], row["updated_at"], row["expires_at"], row["replaced_by"],
                 row["ends_at"])


def insert_claim(db: sqlite3.Connection, claim: Claim) -> None:
    db.execute(
        "INSERT INTO person_claims (claim_id, key, value, context, transient, exclusive, layer, status, alpha, beta, "
        "user_confirmed, created_at, updated_at, expires_at, replaced_by, ends_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (claim.claim_id, claim.key, claim.value, claim.context, int(claim.transient), int(claim.exclusive),
         claim.layer.value, claim.status.value, claim.alpha,
         claim.beta, int(claim.user_confirmed), claim.created_at, claim.updated_at, claim.expires_at,
         claim.replaced_by, claim.ends_at))


def update_claim(db: sqlite3.Connection, claim: Claim) -> None:
    db.execute(
        "UPDATE person_claims SET layer = ?, status = ?, alpha = ?, beta = ?, user_confirmed = ?, updated_at = ?, "
        "expires_at = ?, replaced_by = ?, ends_at = ? WHERE claim_id = ?",
        (claim.layer.value, claim.status.value, claim.alpha, claim.beta, int(claim.user_confirmed), claim.updated_at,
         claim.expires_at, claim.replaced_by, claim.ends_at, claim.claim_id))


def get_claim(db: sqlite3.Connection, claim_id: str) -> Claim | None:
    row = db.execute("SELECT * FROM person_claims WHERE claim_id = ?", (claim_id,)).fetchone()
    return _claim(row) if row else None


def find_active(db: sqlite3.Connection, key: str, value: str, context: str) -> Claim | None:
    row = db.execute("SELECT * FROM person_claims WHERE key = ? AND value = ? AND context = ? AND status = 'active'",
                     (key, value, context)).fetchone()
    return _claim(row) if row else None


def find_active_slot(db: sqlite3.Connection, key: str, context: str) -> Claim | None:
    """The active claim that holds a one-value slot, whatever its value."""
    row = db.execute("SELECT * FROM person_claims WHERE key = ? AND context = ? AND status = 'active' "
                     "AND exclusive = 1", (key, context)).fetchone()
    return _claim(row) if row else None


def list_claims(db: sqlite3.Connection, key: str | None = None) -> list[Claim]:
    """Every claim with that key (or all), closed ones included, oldest first."""
    if key is None:
        rows = db.execute("SELECT * FROM person_claims ORDER BY created_at, claim_id").fetchall()
    else:
        rows = db.execute("SELECT * FROM person_claims WHERE key = ? ORDER BY created_at, claim_id", (key,)).fetchall()
    return [_claim(r) for r in rows]


def ended_ids(db: sqlite3.Connection, now: int) -> list[str]:
    """Active claims whose end date has passed."""
    return [r[0] for r in db.execute(
        "SELECT claim_id FROM person_claims WHERE status = 'active' AND ends_at IS NOT NULL AND ends_at <= ?", (now,))]


def timed_out_ids(db: sqlite3.Connection, now: int) -> list[str]:
    return [r[0] for r in db.execute(
        "SELECT claim_id FROM person_claims WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at <= ?",
        (now,))]


def counted_already(db: sqlite3.Connection, claim_id: str, source: SourceType, polarity: Polarity, day: str) -> bool:
    return db.execute(
        "SELECT 1 FROM claim_evidence WHERE claim_id = ? AND source_type = ? AND polarity = ? AND day = ? "
        "AND counted = 1", (claim_id, source.value, polarity.value, day)).fetchone() is not None


def add_evidence(db: sqlite3.Connection, claim_id: str, source: SourceType, polarity: Polarity, weight: float,
                 day: str, at: int, counted: bool, turn_id: str | None, memory_id: str | None) -> None:
    db.execute(
        "INSERT INTO claim_evidence (claim_id, source_type, polarity, weight, day, at, counted, turn_id, memory_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (claim_id, source.value, polarity.value, weight, day, at, int(counted), turn_id, memory_id))


def totals(db: sqlite3.Connection, claim_id: str) -> tuple[float, float]:
    """alpha and beta from the evidence that still counts, on top of the prior of 1 and 1."""
    return recount.totals(db, claim_id)


def support_days(db: sqlite3.Connection, claim_id: str) -> list[str]:
    return [r[0] for r in db.execute(
        "SELECT DISTINCT day FROM claim_evidence WHERE claim_id = ? AND polarity = 'support' "
        "AND evidence_id NOT IN (SELECT evidence_id FROM no_longer_counts) ORDER BY day", (claim_id,))]


def last_support_at(db: sqlite3.Connection, claim_id: str) -> int | None:
    return db.execute("SELECT MAX(at) FROM claim_evidence WHERE claim_id = ? AND polarity = 'support'",
                      (claim_id,)).fetchone()[0]


def last_user_statement_at(db: sqlite3.Connection, claim_id: str) -> int | None:
    """When the person last said this themselves (confirmations and weaker evidence do not count)."""
    return db.execute("SELECT MAX(at) FROM claim_evidence WHERE claim_id = ? AND polarity = 'support' "
                      "AND source_type = 'user_stated'", (claim_id,)).fetchone()[0]


def list_evidence(db: sqlite3.Connection, claim_id: str) -> list[EvidenceRow]:
    rows = db.execute(
        "SELECT e.*, (t.retention IN ('erased', 'expired')) AS gone FROM claim_evidence e "
        "LEFT JOIN turns t ON t.turn_id = e.turn_id WHERE e.claim_id = ? ORDER BY e.evidence_id", (claim_id,))
    return [EvidenceRow(r["evidence_id"], r["claim_id"], SourceType(r["source_type"]), Polarity(r["polarity"]),
                        r["weight"], r["day"], r["at"], bool(r["counted"]), r["turn_id"], r["memory_id"],
                        bool(r["gone"])) for r in rows]


def add_history(db: sqlite3.Connection, claim: Claim, event: Event, at: int, replaced_by: str | None = None) -> None:
    db.execute(
        "INSERT INTO claim_history (claim_id, event, at, layer, alpha, beta, replaced_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (claim.claim_id, event.value, at, claim.layer.value, claim.alpha, claim.beta, replaced_by))


def list_history(db: sqlite3.Connection, claim_id: str) -> list[HistoryRow]:
    rows = db.execute("SELECT * FROM claim_history WHERE claim_id = ? ORDER BY history_id", (claim_id,))
    return [HistoryRow(r["history_id"], r["claim_id"], Event(r["event"]), r["at"], Layer(r["layer"]), r["alpha"],
                       r["beta"], r["replaced_by"]) for r in rows]


# --- pattern questions (D-104) ------------------------------------------------------------------------------------------


def last_pattern_question(db: sqlite3.Connection, claim_id: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM claim_pattern_questions WHERE claim_id = ? ORDER BY question_id DESC LIMIT 1",
                      (claim_id,)).fetchone()


def add_pattern_question(db: sqlite3.Connection, claim_id: str, asked_at: int, declined_at: int | None = None) -> None:
    db.execute("INSERT INTO claim_pattern_questions (claim_id, asked_at, declined_at) VALUES (?, ?, ?)",
               (claim_id, asked_at, declined_at))


def decline_pattern_question(db: sqlite3.Connection, question_id: int, declined_at: int) -> None:
    db.execute("UPDATE claim_pattern_questions SET declined_at = ? WHERE question_id = ?", (declined_at, question_id))


# --- pending candidates (spec 09 section 9b) ----------------------------------------------------------------------------


def _candidate(row: sqlite3.Row) -> Candidate:
    return Candidate(row["candidate_id"], row["key"], row["value"], row["context"], CandidateStatus(row["status"]),
                     row["created_at"], row["updated_at"], row["asked_at"], row["claim_id"])


def get_candidate(db: sqlite3.Connection, candidate_id: str) -> Candidate | None:
    row = db.execute("SELECT * FROM claim_candidates WHERE candidate_id = ?", (candidate_id,)).fetchone()
    return _candidate(row) if row else None


def find_pending(db: sqlite3.Connection, key: str, value: str, context: str) -> Candidate | None:
    row = db.execute("SELECT * FROM claim_candidates WHERE key = ? AND value = ? AND context = ? "
                     "AND status = 'pending'", (key, value, context)).fetchone()
    return _candidate(row) if row else None


def rejected_from(db: sqlite3.Connection, key: str, value: str, context: str, turn_id: str | None,
                  memory_id: str | None) -> bool:
    """Whether the person already turned down this value on this very source."""
    return db.execute(
        "SELECT 1 FROM claim_candidates c JOIN claim_candidate_evidence e ON e.candidate_id = c.candidate_id "
        "WHERE c.key = ? AND c.value = ? AND c.context = ? AND c.status = 'rejected' AND e.turn_id IS ? "
        "AND e.memory_id IS ?", (key, value, context, turn_id, memory_id)).fetchone() is not None


def list_candidates(db: sqlite3.Connection, status: CandidateStatus | None = None) -> list[Candidate]:
    rows = db.execute("SELECT * FROM claim_candidates WHERE ? IS NULL OR status = ? ORDER BY created_at, rowid",
                      (status, status)).fetchall()
    return [_candidate(r) for r in rows]


def insert_candidate(db: sqlite3.Connection, candidate: Candidate) -> None:
    db.execute("INSERT INTO claim_candidates (candidate_id, key, value, context, status, created_at, updated_at) "
               "VALUES (?, ?, ?, ?, ?, ?, ?)",
               (candidate.candidate_id, candidate.key, candidate.value, candidate.context, candidate.status.value,
                candidate.created_at, candidate.updated_at))


def update_candidate(db: sqlite3.Connection, candidate: Candidate) -> None:
    db.execute("UPDATE claim_candidates SET status = ?, updated_at = ?, asked_at = ?, claim_id = ? "
               "WHERE candidate_id = ?", (candidate.status.value, candidate.updated_at, candidate.asked_at,
                                          candidate.claim_id, candidate.candidate_id))


def add_candidate_evidence(db: sqlite3.Connection, candidate_id: str, source: SourceType, at: int,
                           turn_id: str | None, memory_id: str | None) -> None:
    """One row per source of the guess: the same message read again adds nothing."""
    db.execute(
        "INSERT INTO claim_candidate_evidence (candidate_id, source_type, at, turn_id, memory_id) "
        "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM claim_candidate_evidence WHERE candidate_id = ? "
        "AND source_type = ? AND turn_id IS ? AND memory_id IS ?)",
        (candidate_id, source.value, at, turn_id, memory_id, candidate_id, source.value, turn_id, memory_id))


def candidate_evidence(db: sqlite3.Connection, candidate_id: str) -> list[CandidateEvidence]:
    rows = db.execute("SELECT * FROM claim_candidate_evidence WHERE candidate_id = ? ORDER BY evidence_id",
                      (candidate_id,))
    return [CandidateEvidence(SourceType(r["source_type"]), r["at"], r["turn_id"], r["memory_id"]) for r in rows]
