"""Numbered changes to a memory database, each protected by a backup (file 08 section 8).

A migration is a file `NNNN_name.sql` in this folder. Rules:

- Numbers are consecutive and start after `BASE_VERSION`. An applied file is never edited: its checksum is
  stored and a changed file stops the upgrade. There is no downgrade; the backup is the way back.
- Before anything changes, the database must pass its integrity checks and a verified backup is written.
- All pending migrations run in one transaction. Any failure rolls all of them back; if the file is then
  damaged, the backup is restored.
- A table's row count must stay the same unless the file declares `-- may-change-rows: table_a, table_b`.
  Rows moved into `quarantine_<table>` still count: nothing is silently dropped.
- Backups are personal data: they are owner-only; a deleted memory is wiped from them; ones older than
  `BACKUP_DAYS` days are removed the next time the database is opened (nothing runs while EQ is closed).
- The live file's deletions are the record: backups are brought in line with it after each delete and again at
  every open, and a restore carries them over. So a crash or a failed wipe cannot bring a memory back.
- A restore needs the database to itself: every open store holds a shared lock on `<name>.db.lock`.
- "Locked" or "busy" is never treated as "damaged": nothing is replaced because someone else is using it.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import logging
import os
import re
import shutil
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from eq_memory import audit
from eq_memory.migrations import recount

log = logging.getLogger("eq_memory")
BASE_VERSION = 3  # the last version made by the older code in sqlite_store.py
BACKUP_DAYS = 7
FOLDER = Path(__file__).parent
_FILE_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")
_MAY_CHANGE = re.compile(r"^--\s*may-change-rows:\s*(.+)$", re.MULTILINE)
# A file that rebuilds a table others point at. References are still checked before the upgrade is saved.
_KEYS_OFF = re.compile(r"^--\s*foreign-keys:\s*off\s*$", re.MULTILINE)


class MigrationError(ValueError):
    """The database was left as it was before (or restored), and the upgrade did not happen."""


@dataclass(frozen=True)
class Migration:
    number: int
    name: str
    sql: str
    checksum: str
    may_change_rows: frozenset[str]


def load(folder: Path | None = None) -> list[Migration]:
    found = []
    for path in sorted((folder or FOLDER).glob("*.sql")):
        match = _FILE_NAME.match(path.name)
        if not match:
            raise MigrationError(f"Migration file name not understood: {path.name}")
        data = path.read_bytes()
        sql = data.decode("utf-8")
        allowed = {t.strip() for line in _MAY_CHANGE.findall(sql) for t in line.split(",") if t.strip()}
        found.append(Migration(int(match[1]), match[2], sql, hashlib.sha256(data).hexdigest(), frozenset(allowed)))
    numbers = [m.number for m in found]
    if numbers != list(range(BASE_VERSION + 1, BASE_VERSION + 1 + len(found))):
        raise MigrationError(f"Migration numbers must be consecutive from {BASE_VERSION + 1}, found {numbers}")
    return found


def latest_version(folder: Path | None = None) -> int:
    return BASE_VERSION + len(load(folder))


def connect(path: Path | str, **kwargs) -> sqlite3.Connection:
    """The only way this package opens a database: with foreign keys enforced (file 08 section 1)."""
    db = sqlite3.connect(path, **kwargs)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA recursive_triggers = ON")  # so REPLACE cannot slip past a no-delete trigger
    except BaseException:
        db.close()
        raise
    return db


def _statements(sql: str) -> list[str]:
    """Split a script into statements. `executescript` cannot be used: it ends the open transaction."""
    statements, buffer = [], ""
    for piece in re.split(r"(?<=;)", sql):  # a ";" inside a string or a trigger does not end the statement
        buffer += piece
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    rest = "\n".join(x for x in buffer.splitlines() if x.strip() and not x.strip().startswith("--"))
    if rest:
        raise MigrationError("A migration ends with an unfinished statement")
    return statements


def version_of(db: sqlite3.Connection) -> int:
    row = db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    return int(row[0]) if row else 0


def check_health(db: sqlite3.Connection) -> None:
    """Raise if the file is damaged or a foreign key points nowhere."""
    try:
        integrity = [row[0] for row in db.execute("PRAGMA integrity_check")]
        broken_keys = db.execute("PRAGMA foreign_key_check").fetchall()
    except sqlite3.OperationalError:
        raise  # locked or busy: says nothing about damage
    except sqlite3.DatabaseError as error:
        raise MigrationError(f"The database cannot be read: {error}") from error
    if integrity != ["ok"]:
        raise MigrationError("The database failed its integrity check")
    if broken_keys:
        raise MigrationError(f"The database has {len(broken_keys)} broken references")


def _healthy_file(path: Path) -> bool:
    try:
        with closing(connect(path)) as db:
            check_health(db)
            return version_of(db) > 0
    except (sqlite3.DatabaseError, MigrationError, ValueError):
        return False


def is_damaged(path: Path) -> bool:
    """True only when the file is shown to be bad. A locked or busy file is not damaged."""
    try:
        with closing(connect(path)) as db:
            check_health(db)
        return False
    except sqlite3.OperationalError:
        return False
    except (sqlite3.DatabaseError, MigrationError, ValueError):
        return True


def _busy(error: BaseException) -> bool:
    return isinstance(error, sqlite3.OperationalError) and any(w in str(error) for w in ("locked", "busy"))


def use_lock(db_path: Path) -> int:
    """A shared lock held for as long as a store is open, so a restore cannot swap the file underneath it."""
    handle = os.open(f"{db_path}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(handle)
        raise MigrationError("The database is being restored; try again in a moment") from None
    return handle


def _alone(handle: int) -> None:
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise MigrationError("The database is in use; close EQ first. Nothing was changed") from None


def _row_counts(db: sqlite3.Connection) -> dict[str, int]:
    names = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    return {n: db.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}


# --- backups -----------------------------------------------------------------


def backup_folder(db_path: Path) -> Path:
    return Path(db_path).parent / "backups"


def list_backups(db_path: Path) -> list[Path]:
    """Backups of this one database, oldest first."""
    pattern = re.compile(re.escape(Path(db_path).stem) + r"-v\d+-(\d+)\.db$")
    folder = backup_folder(db_path)
    found = [(int(m[1]), p) for p in (folder.glob("*.db") if folder.exists() else []) if (m := pattern.match(p.name))]
    return [p for _, p in sorted(found)]


def _new_backup_path(db_path: Path, version: int, clock: Callable[[], float]) -> Path:
    folder = backup_folder(db_path)
    folder.mkdir(exist_ok=True)
    os.chmod(folder, 0o700)
    stamp = int(clock() * 1000)
    while True:
        path = folder / f"{Path(db_path).stem}-v{version}-{stamp}.db"
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))  # owner-only from the start
            return path
        except FileExistsError:
            stamp += 1


def make_backup(db_path: Path, *, clock: Callable[[], float] = time.time) -> Path:
    """Copy the committed state with SQLite's backup API, then open the copy and check it."""
    with closing(connect(db_path)) as source:
        target_path = _new_backup_path(db_path, version_of(source), clock)
        try:
            with closing(connect(target_path)) as target:
                source.backup(target)
            if not _healthy_file(target_path):
                raise MigrationError("The backup did not pass its checks")
        except BaseException:
            target_path.unlink(missing_ok=True)
            raise
    return target_path


def _remove_copy(path: Path) -> None:
    path.unlink(missing_ok=True)
    Path(f"{path}-journal").unlink(missing_ok=True)


def _leftover(db_path: Path) -> Path:
    """The working copy a restore uses; one found later is left over from a crash."""
    return Path(f"{db_path}.restoring")


def discard_leftover(db_path: Path) -> None:
    """A crashed restore can leave the working copy and its journal; both may hold deleted text."""
    _remove_copy(_leftover(db_path))


def purge_backups(db_path: Path, *, older_than_days: float = 0, clock: Callable[[], float] = time.time) -> int:
    """Delete this database's backups older than the given age (0 = all of them)."""
    limit = (clock() - older_than_days * 86400) * 1000
    removed = 0
    for path in list_backups(db_path):
        if older_than_days <= 0 or int(path.stem.rsplit("-", 1)[1]) < limit:
            _remove_copy(path)
            removed += 1
    return removed


def tidy(db_path: Path, *, clock: Callable[[], float] = time.time) -> None:
    """Run at open. Old backups go only while the live file is sound: otherwise they may be all there is."""
    discard_leftover(db_path)
    if list_backups(db_path) and _healthy_file(db_path):  # locked or unreadable: not checked, so keep all
        purge_backups(db_path, older_than_days=BACKUP_DAYS, clock=clock)
    reconcile_backups(db_path)


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}


def deleted_ids(path: Path) -> list[str]:
    """Which memories this file says were deleted. Empty if it cannot be read."""
    try:
        with closing(connect(path)) as db:
            return [r[0] for r in db.execute("SELECT memory_id FROM memories WHERE status = 'deleted'")]
    except (sqlite3.Error, ValueError):
        return []


def leftover_path(db_path: Path) -> Path:
    return _leftover(db_path)


def holds_deleted(path: Path, memory_ids: list[str], claim_ids: list[str]) -> bool:
    """Whether this database file still has anything of these deleted memories or forgotten claims in its rows.
    Raises if it cannot be read, so a caller never takes an unreadable file for a clean one. Opened read-only: a
    file that has just vanished must not be created again, empty, and then reported as clean."""
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    with closing(connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as db:
        if any(_still_holds(db, m) for m in memory_ids):
            return True
        return bool(claim_ids) and bool(_columns(db, "person_claims")) and any(
            _claim_still_holds(db, c) for c in claim_ids)


def forgotten_claim_ids(path: Path) -> list[str]:
    """Which claims this file says were forgotten (their words replaced by a marker). Empty if it cannot be read."""
    try:
        with closing(connect(path)) as db:
            if "forgotten_at" not in _columns(db, "person_claims"):
                return []
            return [r[0] for r in db.execute("SELECT claim_id FROM person_claims WHERE forgotten_at IS NOT NULL")]
    except (sqlite3.Error, ValueError):
        return []


def forgotten_activity_ids(path: Path) -> list[str]:
    """Which activities this file says were forgotten. Empty if it cannot be read."""
    try:
        with closing(connect(path)) as db:
            if not _columns(db, "activities"):
                return []
            return [r[0] for r in db.execute("SELECT activity_id FROM activities WHERE forgotten_at IS NOT NULL")]
    except (sqlite3.Error, ValueError):
        return []


def blanked_mention_ids(path: Path) -> list[int]:
    """Activity mentions whose text this file has removed: a forgotten activity, or a question from a deleted memory."""
    try:
        with closing(connect(path)) as db:
            if not _columns(db, "activity_mentions"):
                return []
            return [r[0] for r in db.execute("SELECT mention_id FROM activity_mentions WHERE reading = ''")]
    except (sqlite3.Error, ValueError):
        return []


def wipe_activity(db: sqlite3.Connection, activity_id: str, now: int) -> bool:
    """Remove an activity's words, keeping its row and its history entries. False if there was nothing to do."""
    row = db.execute("SELECT 1 FROM activities WHERE activity_id = ? AND forgotten_at IS NULL", (activity_id,)).fetchone()
    if row is None:
        return False
    db.execute("DELETE FROM activity_items WHERE activity_id = ?", (activity_id,))
    db.execute("UPDATE activity_mentions SET reading = '' WHERE activity_id = ?", (activity_id,))
    if _columns(db, "activity_projects"):  # an older backup has no project links
        db.execute("UPDATE activity_projects SET folder = '', github = '', rule = '' WHERE activity_id = ?",
                   (activity_id,))
    db.execute("UPDATE activities SET name = 'forgotten', project = '', stopped_at = '', status = 'unknown', "
               "updated_at = ?, forgotten_at = ? WHERE activity_id = ?", (now, now, activity_id))
    return True


def removed_turns(path: Path) -> list[tuple]:
    """Turns whose text was erased, expired or redacted in this file: its backups must match. Empty if it cannot
    be read."""
    try:
        with closing(connect(path)) as db:
            if not _columns(db, "turns"):
                return []
            return db.execute("SELECT text, retention, erased_at, erased_reason, turn_id FROM turns "
                              "WHERE retention <> 'keep'").fetchall()
    except (sqlite3.Error, ValueError):
        return []


def _apply_turns(db: sqlite3.Connection, turns: list[tuple]) -> int:
    """Give these turns the text they have in the live file. Returns how many changed."""
    if not turns or not _columns(db, "turns"):
        return 0
    changed = 0
    for text, retention, erased_at, reason, turn_id in turns:
        changed += db.execute(
            "UPDATE turns SET text = ?, retention = ?, erased_at = ?, erased_reason = ? WHERE turn_id = ? "
            "AND retention IN ('keep', 'redacted') AND (text <> ? OR retention <> ?)",
            (text, retention, erased_at, reason, turn_id, text, retention)).rowcount
    return changed


def _claim_still_holds(db: sqlite3.Connection, claim_id: str) -> bool:
    row = db.execute("SELECT value, status FROM person_claims WHERE claim_id = ?", (claim_id,)).fetchone()
    return row is not None and (row[0] != "forgotten" or row[1] == "active")


def _wipe_claim(db: sqlite3.Connection, claim_id: str) -> None:
    """Forget a claim in a copy. The copy's own guards are taken off for this one change and put back."""
    guards = db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'person_claims' "
                        "AND name <> 'person_claims_no_delete'").fetchall()
    for name, _sql in guards:
        db.execute(f'DROP TRIGGER "{name}"')
    try:
        sets = "key = 'forgotten', value = 'forgotten', context = '', status = CASE WHEN status = 'active' THEN 'retracted' ELSE status END"
        if "forgotten_at" in _columns(db, "person_claims"):
            sets += ", forgotten_at = COALESCE(forgotten_at, updated_at)"
        db.execute(f"UPDATE person_claims SET {sets} WHERE claim_id = ?", (claim_id,))
    finally:
        for _name, sql in guards:
            db.execute(sql)


# Candidates that used this memory and have no other source left (a turn, or a memory not deleted), and that still
# hold their words. Sources deleted one after another count: the last deletion takes the words.
_CANDIDATES_ONLY_ON = (
    "status <> 'forgotten' "
    "AND EXISTS (SELECT 1 FROM claim_candidate_evidence e WHERE e.candidate_id = claim_candidates.candidate_id "
    "AND e.memory_id = ?) "
    "AND NOT EXISTS (SELECT 1 FROM claim_candidate_evidence e WHERE e.candidate_id = claim_candidates.candidate_id "
    "AND (e.turn_id IS NOT NULL OR (e.memory_id IS NOT ? AND EXISTS (SELECT 1 FROM memories m "
    "WHERE m.memory_id = e.memory_id AND m.status <> 'deleted'))))")


def wipe_candidates(db: sqlite3.Connection, memory_id: str) -> int:
    """Remove the words of every candidate left without a source once this memory goes. A candidate is a guess nobody confirmed, so
    it never outlives its only source."""
    if not _columns(db, "claim_candidates"):  # an older backup
        return 0
    return db.execute(
        "UPDATE claim_candidates SET key = 'forgotten', value = 'forgotten', context = '', status = 'forgotten' "
        f"WHERE {_CANDIDATES_ONLY_ON}", (memory_id, memory_id)).rowcount


def _still_holds(db: sqlite3.Connection, memory_id: str) -> bool:
    if _columns(db, "claim_candidates") and db.execute(
            f"SELECT 1 FROM claim_candidates WHERE {_CANDIDATES_ONLY_ON}", (memory_id, memory_id)).fetchone():
        return True
    row = db.execute("SELECT status, content FROM memories WHERE memory_id = ?", (memory_id,)).fetchone()
    if row is not None and (row[0] != "deleted" or row[1] != ""):
        return True
    if db.execute("SELECT 1 FROM memory_versions WHERE memory_id = ?", (memory_id,)).fetchone():
        return True
    return db.execute("SELECT 1 FROM evidence_links WHERE active = 1 AND (evidence_id = ? OR belief_id = ?)",
                      (memory_id, memory_id)).fetchone() is not None


def _recount(db: sqlite3.Connection, belief_id: str) -> None:
    """The same rule as the service uses when evidence goes away (D-044)."""
    from eq_memory.model import EvidenceKind, EvidenceLink, EvidenceRole, Strength
    from eq_memory.service import band_for

    links = [EvidenceLink(r[0], r[1], EvidenceRole(r[2]), EvidenceKind(r[3]), Strength(r[4]), bool(r[5]), r[6])
             for r in db.execute("SELECT belief_id, evidence_id, role, evidence_kind, strength, active, added_at "
                                 "FROM evidence_links WHERE belief_id = ?", (belief_id,))]
    band, supports, contradicts = band_for(links)
    db.execute("UPDATE memories SET confidence_band = ?, support_count = ?, contradict_count = ?, "
               "status = CASE WHEN ? = 0 AND status = 'active' THEN 'flagged' ELSE status END "
               "WHERE memory_id = ? AND status != 'deleted'",
               (band.value, supports, contradicts, supports, belief_id))


def _wipe_one(db: sqlite3.Connection, memory_id: str) -> None:
    columns = _columns(db, "memories")  # older backups have fewer
    blank = {"content": "''", "source_ref": "NULL", "content_key": "NULL", "status": "'deleted'"}
    sets = ", ".join(f"{c} = {v}" for c, v in blank.items() if c in columns)
    if _columns(db, "embeddings"):
        db.execute("DELETE FROM embeddings WHERE slot_id IN (SELECT slot_id FROM memories WHERE memory_id = ?)",
                   (memory_id,))
    db.execute(f"UPDATE memories SET {sets} WHERE memory_id = ?", (memory_id,))
    db.execute("DELETE FROM memory_versions WHERE memory_id = ?", (memory_id,))
    wipe_candidates(db, memory_id)
    if _columns(db, "idempotency"):
        db.execute("UPDATE idempotency SET fingerprint = 'deleted' WHERE memory_id = ?", (memory_id,))
    beliefs = [r[0] for r in db.execute(
        "SELECT belief_id FROM evidence_links WHERE evidence_id = ? AND active = 1", (memory_id,))]
    db.execute("UPDATE evidence_links SET active = 0 WHERE evidence_id = ? OR belief_id = ?",
               (memory_id, memory_id))
    for belief_id in beliefs:
        _recount(db, belief_id)


def forgotten_details(path: Path) -> dict:
    """What the Forget control removed or reworded that the lists above do not cover: guesses, single activity
    items, and the new wording of memories. Empty if it cannot be read."""
    empty: dict = {"candidates": [], "items": [], "rewrites": []}
    try:
        with closing(connect(path)) as db:
            if not _columns(db, "forget_items"):
                return empty
            def ids(kind: str) -> list[str]:
                return [r[0] for r in db.execute(
                    "SELECT id FROM forget_items WHERE kind = ? AND choice = 'erased'", (kind,))]
            rewrites = db.execute(
                "SELECT m.memory_id, m.content, m.version, m.content_key, m.slot_id, e.model_name, e.model_version, "
                "e.dim, e.vector FROM forget_items f JOIN memories m ON m.memory_id = f.id "
                "LEFT JOIN embeddings e ON e.slot_id = m.slot_id "
                "WHERE f.kind = 'memory' AND f.choice = 'rewritten' AND m.status <> 'deleted'").fetchall()
            return {"candidates": ids("candidate"), "items": ids("activity_item"),
                    "rewrites": [tuple(r) for r in rewrites]}
    except (sqlite3.Error, ValueError):
        return empty


def _apply_details(db: sqlite3.Connection, details: dict) -> int:
    changed = 0
    for candidate_id in details["candidates"] if _columns(db, "claim_candidates") else []:
        changed += db.execute(
            "UPDATE claim_candidates SET key = 'forgotten', value = 'forgotten', context = '', status = 'forgotten' "
            "WHERE candidate_id = ? AND status <> 'forgotten'", (candidate_id,)).rowcount
    for item_id in details["items"] if _columns(db, "activity_items") else []:
        changed += db.execute("DELETE FROM activity_items WHERE item_id = ?", (item_id,)).rowcount
    for memory_id, content, version, key, slot_id, name, model, dim, vector in details["rewrites"]:
        old = db.execute("SELECT content FROM memories WHERE memory_id = ? AND status <> 'deleted'",
                         (memory_id,)).fetchone()
        if old is None:
            continue
        stale = db.execute("DELETE FROM memory_versions WHERE memory_id = ?", (memory_id,)).rowcount
        if old[0] != content:
            sets = {"content": content, "version": version, "content_key": key}
            sets = {c: v for c, v in sets.items() if c in _columns(db, "memories")}
            db.execute(f"UPDATE memories SET {', '.join(f'{c} = ?' for c in sets)} WHERE memory_id = ?",
                       (*sets.values(), memory_id))
            if vector is not None and _columns(db, "embeddings"):
                db.execute("INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?, ?, ?)",
                           (slot_id, name, model, dim, vector))
            stale += 1
        changed += stale
    return changed


def apply_deletions(path: Path, memory_ids: list[str], claim_ids: list[str] | None = None,
                    turns: list[tuple] | None = None, activity_ids: list[str] | None = None,
                    mention_ids: list[int] | None = None, details: dict | None = None) -> None:
    """Remove these memories, forget these claims and remove this turn text in a copy of the database. Raises if the
    copy cannot be changed."""
    with closing(connect(path)) as db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("PRAGMA temp_store = MEMORY")  # VACUUM must not leave a copy in the system temp folder
        # One explicit transaction, DDL included: a stop in the middle must not leave the copy without its guard
        # triggers (the claim wipe takes them off for one change and puts them back).
        db.execute("BEGIN IMMEDIATE")
        try:
            found = [m for m in memory_ids if _still_holds(db, m)]
            for memory_id in found:
                _wipe_one(db, memory_id)
            claims = ([c for c in claim_ids if _claim_still_holds(db, c)]
                      if claim_ids and _columns(db, "person_claims") else [])
            for claim_id in claims:
                _wipe_claim(db, claim_id)
            changed = _apply_turns(db, turns or [])
            if activity_ids and _columns(db, "activities"):
                changed += sum(wipe_activity(db, a, 0) for a in activity_ids)
            if mention_ids and _columns(db, "activity_mentions"):  # a question older than its activity, or unanswered
                changed += sum(db.execute("UPDATE activity_mentions SET reading = '' WHERE mention_id = ? "
                                          "AND reading <> ''", (m,)).rowcount for m in mention_ids)
            if details:
                changed += _apply_details(db, details)
            changed += recount.recount(db, int(time.time() * 1000))  # the copy counts what the live file counts
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        if found or claims or changed:
            db.execute("VACUUM")  # leave no copy of it in free pages


def reconcile_backups(db_path: Path) -> None:
    """Make every backup forget what the live file has deleted (file 08 section 8 item 7). Never raises.

    A damaged copy is removed. One that only cannot be changed now (locked, disk full) is kept and tried
    again at the next open; until then a restore still applies the deletions to what it restores.
    """
    backups = list_backups(db_path)
    limits = _limit_tables(db_path) if backups else None
    for path in backups:  # a removed limit must not stay, with its words, in a copy
        try:
            _mirror_limits(path, limits, create=False)
        except (sqlite3.OperationalError, OSError):
            log.warning("a backup could not be wiped yet; it will be tried again")
        except Exception:  # noqa: BLE001, S110  damaged: the loop below, or the next restore, deals with it
            pass
    memory_ids = deleted_ids(db_path) if backups else []
    claim_ids = forgotten_claim_ids(db_path) if backups else []
    turns = removed_turns(db_path) if backups else []
    activity_ids = forgotten_activity_ids(db_path) if backups else []
    mention_ids = blanked_mention_ids(db_path) if backups else []
    details = forgotten_details(db_path) if backups else None
    if not (memory_ids or claim_ids or turns or activity_ids or mention_ids or (details and any(details.values()))):
        return
    for path in backups:
        try:
            if Path(f"{path}-journal").exists() and is_damaged(path):
                _remove_copy(path)  # a damaged file kept with its journal cannot be wiped
                continue
            apply_deletions(path, memory_ids, claim_ids, turns, activity_ids, mention_ids, details)
        except (sqlite3.OperationalError, OSError):
            log.warning("a backup could not be wiped yet; it will be tried again")
        except Exception:  # noqa: BLE001  damaged: it cannot be wiped, so it must not be kept
            try:
                _remove_copy(path)
            except OSError:
                log.warning("a damaged backup could not be removed")


# --- restore -----------------------------------------------------------------


_LIMIT_TABLES = ("use_limits", "use_limit_items")


def _limit_tables(path: Path) -> dict[str, list[tuple]] | None:
    """The limits this file holds, or None if it cannot say."""
    try:
        with closing(connect(path)) as db:
            if not _columns(db, "use_limits"):
                return None
            return {t: [tuple(r) for r in db.execute(f"SELECT * FROM {t}")] for t in _LIMIT_TABLES}
    except (sqlite3.Error, ValueError):
        return None


def _mirror_limits(path: Path, tables: dict[str, list[tuple]] | None, *, create: bool) -> None:
    """Give a copy the limits of the live file. `create` also makes the tables in an older copy."""
    if tables is None:
        return
    with closing(connect(path)) as db:
        db.execute("PRAGMA secure_delete = ON")
        have = bool(_columns(db, "use_limits"))
        if not have and not (create and any(tables.values())):
            return
        if have and all([tuple(r) for r in db.execute(f"SELECT * FROM {t}")] == rows for t, rows in tables.items()):
            return
        with db:
            if not have:
                [migration] = [m for m in load() if m.name.endswith("limits")]
                for statement in _statements(migration.sql):
                    db.execute(statement)
            for table, rows in tables.items():
                db.execute(f"DELETE FROM {table}")
                for row in rows:
                    db.execute(f"INSERT INTO {table} VALUES ({', '.join('?' * len(row))})", row)
        db.execute("VACUUM")



def _forget_requests(path: Path) -> list[tuple]:
    from eq_memory import sqlite_store  # it imports this package

    try:
        with closing(connect(path)) as db:
            return sqlite_store.forget_requests_in(db) if _columns(db, "forget_requests") else []
    except (sqlite3.Error, ValueError):
        return []


def _keep_requests(path: Path, tables: list[tuple]) -> None:
    with closing(connect(path)) as db, db:
        if not _columns(db, "forget_requests"):
            return  # an older copy: it gets the tables when it is upgraded, and the request must be made again
        for table, rows in tables:
            for row in rows:
                db.execute(f"INSERT OR REPLACE INTO {table} VALUES ({', '.join('?' * len(row))})", row)


def _meta(path: Path, key: str) -> str | None:
    try:
        with closing(connect(path)) as db:
            row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row[0] if row else None
    except (sqlite3.Error, ValueError):
        return None


def _number(text: str | None) -> int:
    return int(text) if text and text.isdigit() else 0


def _refuse_if_locked(db_path: Path) -> None:
    """Catches a writer that does not hold our lock file (an older copy of the program, another tool)."""
    try:
        with closing(connect(db_path, timeout=1, isolation_level=None)) as db:
            db.execute("BEGIN EXCLUSIVE")
            db.execute("ROLLBACK")
    except sqlite3.DatabaseError as error:
        if _busy(error):
            raise MigrationError(f"The database is in use ({error}); nothing was changed") from error
        # anything else is damage: that is what a restore is for


def _sync(path: Path) -> None:
    handle = os.open(path, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def restore(db_path: Path, backup_path: Path, *, namespace: str,
            clock: Callable[[], float] = time.time, lock: int | None = None) -> Path | None:
    """Replace the database with a backup. Returns where the replaced file was saved.

    Refused while the database is open anywhere. `lock` is the caller's own `use_lock`, if it holds one.
    Everything changed after the backup is undone, except deletions, which are carried over while the replaced
    file can still be read. That includes archiving and the don't-raise and restricted marks.
    """
    db_path, backup_path = Path(db_path), Path(backup_path)
    temporary = _leftover(db_path)
    if not backup_path.is_file() or backup_path.resolve() == temporary.resolve() or not _healthy_file(backup_path):
        raise MigrationError("That backup is missing or damaged; nothing was changed")
    if _meta(backup_path, "namespace") != namespace:
        raise MigrationError("That backup belongs to another namespace; nothing was changed")
    if _number(_meta(backup_path, "schema_version")) > latest_version():
        raise MigrationError("That backup is newer than this program; nothing was changed")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    handle = use_lock(db_path) if lock is None else lock
    try:
        _alone(handle)
        return _swap(db_path, backup_path, temporary, clock)
    finally:
        if lock is None:
            os.close(handle)
        else:
            fcntl.flock(handle, fcntl.LOCK_SH)


def _swap(db_path: Path, backup_path: Path, temporary: Path, clock: Callable[[], float]) -> Path | None:
    journal = Path(f"{db_path}-journal")
    old_journal = journal.read_bytes() if journal.exists() else None  # before SQLite can touch it
    if db_path.exists():
        _refuse_if_locked(db_path)
    saved = None
    index_version = _number(_meta(backup_path, "index_version"))
    forgotten = deleted_ids(db_path) if db_path.exists() else []
    forgotten_claims = forgotten_claim_ids(db_path) if db_path.exists() else []
    turns = removed_turns(db_path) if db_path.exists() else []
    activity_ids = forgotten_activity_ids(db_path) if db_path.exists() else []
    mention_ids = blanked_mention_ids(db_path) if db_path.exists() else []
    details = forgotten_details(db_path) if db_path.exists() else None
    requests = _forget_requests(db_path) if db_path.exists() else []
    limits = _limit_tables(db_path) if db_path.exists() else None
    discard_leftover(db_path)
    os.close(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    try:
        shutil.copyfile(backup_path, temporary)
        if db_path.exists():
            index_version = max(index_version, _number(_meta(db_path, "index_version")))
            try:
                saved = make_backup(db_path, clock=clock)
            except Exception as error:  # unreadable in any way: copy its bytes instead
                if _busy(error):
                    raise MigrationError("The database is in use; nothing was changed") from error
                # keep the damaged file and its journal: nothing is thrown away
                saved = _new_backup_path(db_path, 0, clock)
                shutil.copyfile(db_path, saved)
                if old_journal is not None:
                    handle = os.open(f"{saved}-journal", os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
                    with os.fdopen(handle, "wb") as out:
                        out.write(old_journal)
        with closing(connect(temporary)) as db, db:
            db.execute("INSERT OR REPLACE INTO meta VALUES ('index_version', ?)", (str(index_version + 1),))
        apply_deletions(temporary, forgotten, forgotten_claims, turns, activity_ids, mention_ids,
                        details)  # what was deleted since the backup stays deleted
        _keep_requests(temporary, requests)  # and what was held stays held
        _mirror_limits(temporary, limits, create=True)  # and limits stay as they are now
        if not _healthy_file(temporary):
            raise MigrationError("The restored copy did not pass its checks; nothing was changed")
        _sync(temporary)
        # The search index describes the replaced file. Remove it, so it is rebuilt from the restored vectors.
        for suffix in (".tvim", ".tvim.ver"):
            db_path.with_suffix(suffix).unlink(missing_ok=True)
        journal.unlink(missing_ok=True)  # it belongs to the file being replaced
        audit.remove_anchor(db_path)  # first: a crash must not leave a newer anchor beside the older log
        os.replace(temporary, db_path)
        _sync(db_path.parent)
    finally:
        discard_leftover(db_path)
    return saved


# --- upgrade -----------------------------------------------------------------


def _verify_applied(db: sqlite3.Connection, migrations: list[Migration], current: int) -> None:
    if current <= BASE_VERSION:
        return
    stored = dict(db.execute("SELECT number, checksum FROM migrations_applied").fetchall())
    for m in migrations:
        if m.number <= current and stored.get(m.number) != m.checksum:
            raise MigrationError(f"Migration {m.number} does not match what was applied to this database")


def _apply(db: sqlite3.Connection, migration: Migration, clock: Callable[[], float]) -> None:
    before = _row_counts(db)
    for statement in _statements(migration.sql):
        db.execute(statement)
    after = _row_counts(db)
    for table, count in before.items():
        moved = after.get(f"quarantine_{table}", 0) - before.get(f"quarantine_{table}", 0)
        kept = after[table] + moved if table in after else None
        if table not in migration.may_change_rows and kept != count:
            raise MigrationError(f"Migration {migration.number} changed the rows of {table}")
    db.execute("INSERT OR REPLACE INTO migrations_applied VALUES (?, ?, ?, ?)",
               (migration.number, migration.name, migration.checksum, int(clock() * 1000)))
    db.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(migration.number),))


def _drop_if_repeat(db_path: Path, saved: Path) -> None:
    """A rolled-back upgrade changed nothing: keep one backup of that version, not one per attempt."""
    version = saved.name.rsplit("-", 1)[0]
    if any(b != saved and b.name.rsplit("-", 1)[0] == version for b in list_backups(db_path)):
        saved.unlink(missing_ok=True)


def upgrade(db: sqlite3.Connection, db_path: Path, *, folder: Path | None = None, take_backup: bool = True,
            clock: Callable[[], float] = time.time, lock: int | None = None) -> Path | None:
    """Bring an open database (autocommit mode) to the latest version. Returns the backup made, if any.

    `take_backup=False` is only for a file that was just created and holds no memories.
    """
    migrations = load(folder)
    latest = BASE_VERSION + len(migrations)
    current = version_of(db)
    if current > latest:
        raise MigrationError("This database is newer than this program; downgrade is not supported")
    _verify_applied(db, migrations, current)
    if current == latest:
        return None
    check_health(db)
    db.create_function("audit_hash", 7, audit.row_hash, deterministic=True)  # used by 0006
    saved = None
    keys_off = any(_KEYS_OFF.search(m.sql) for m in migrations if m.number > current)
    if keys_off:
        db.execute("PRAGMA foreign_keys = OFF")  # has no effect once a transaction has begun
    db.execute("BEGIN IMMEDIATE")  # no one else can write between the backup and the change
    try:
        current = version_of(db)  # another process may have upgraded while we waited for the lock
        pending = [m for m in migrations if m.number > current]
        if pending and take_backup:
            saved = make_backup(db_path, clock=clock)
        for migration in pending:
            _apply(db, migration, clock)
        check_health(db)
        db.execute("COMMIT")
    except BaseException as error:
        if db.in_transaction:
            db.execute("ROLLBACK")
        if saved and is_damaged(db_path):
            _put_back(db, db_path, saved, lock)
        elif saved:
            _drop_if_repeat(db_path, saved)
        if isinstance(error, Exception):
            raise MigrationError(f"Upgrade failed and was undone: {error}") from error
        raise
    finally:
        if keys_off:
            with contextlib.suppress(sqlite3.ProgrammingError):  # closed while the backup was put back
                db.execute("PRAGMA foreign_keys = ON")
    if saved and is_damaged(db_path):
        _put_back(db, db_path, saved, lock)
        raise MigrationError("The upgraded database failed its checks; the backup was restored")
    return saved


def _put_back(db: sqlite3.Connection, db_path: Path, saved: Path, lock: int | None) -> None:
    namespace = _meta(saved, "namespace")
    db.close()
    try:
        restore(db_path, saved, namespace=namespace or "", lock=lock)
    except MigrationError as error:
        raise MigrationError(f"The database is damaged and could not be restored ({error}). "
                             f"Restore this backup by hand: {saved}") from error
