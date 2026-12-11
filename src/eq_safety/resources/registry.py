"""The local registry of crisis resources (file 13 section 4). Reading it never touches the network.

`CrisisRegistry.resources` is the only way to get an entry out, and it returns one only when there is proof it was
checked: its domain is on the allow-list for the country, and the latest result of every required check is a pass.
Entries that are only seeds are marked `unreviewed_seed` and are left out unless the caller says this is personal use.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from eq_core.clock import Clock

STALE_AFTER_MS = 90 * 24 * 60 * 60 * 1000  # file 13 rule V5: 90 days (a starting value)
# Which checks of file 13 section 5 must have passed before an entry may be shown. A seed has no second source yet.
REQUIRED_CHECKS = {"verified": ("V1", "V2", "V3", "V7"), "unreviewed_seed": ("V1", "V7")}
KINDS = ("emergency", "crisis_line", "text_line", "chat", "directory")  # also the order entries are returned in
VERIFICATIONS = ("verified", "pending", "rejected", "unreviewed_seed")
STATUSES = ("active", "stale", "retired")
CLOCK_SLACK_MS = 24 * 60 * 60 * 1000  # a check time further ahead of now than this is not believed
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z][a-z0-9-]*[a-z0-9]")

SCHEMA = """
CREATE TABLE IF NOT EXISTS crisis_resources (
  resource_id TEXT PRIMARY KEY,
  country_code TEXT NOT NULL,
  region TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('emergency','crisis_line','text_line','chat','directory')),
  name TEXT NOT NULL, contact TEXT NOT NULL,
  hours TEXT, languages TEXT,
  source_url TEXT NOT NULL, source_domain TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  retrieved_at INTEGER NOT NULL, last_verified_at INTEGER NOT NULL,
  verification TEXT NOT NULL CHECK (verification IN ('verified','pending','rejected','unreviewed_seed')),
  status TEXT NOT NULL CHECK (status IN ('active','stale','retired')),
  reviewer_approval_id TEXT
);
CREATE TABLE IF NOT EXISTS crisis_resource_checks (
  check_id TEXT PRIMARY KEY, resource_id TEXT NOT NULL REFERENCES crisis_resources(resource_id),
  at INTEGER NOT NULL, rule TEXT NOT NULL, outcome TEXT NOT NULL, detail_hash TEXT
);
CREATE TABLE IF NOT EXISTS crisis_source_allowlist (
  country_code TEXT NOT NULL, domain TEXT NOT NULL, kind TEXT NOT NULL,
  approved_by TEXT NOT NULL, approved_at INTEGER NOT NULL, PRIMARY KEY (country_code, domain)
);
CREATE TABLE IF NOT EXISTS crisis_packs (
  country_code TEXT PRIMARY KEY, version INTEGER NOT NULL, content_hash TEXT NOT NULL, installed_at INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class CrisisResource:
    resource_id: str
    country_code: str
    region: str | None
    kind: str
    name: str
    contact: str
    hours: str | None
    languages: str | None
    source_url: str
    last_verified_at: int
    unreviewed_seed: bool  # True: not yet verified; the interface must say so
    reviewer_approved: bool  # True: the public-use reviewer approved it (D-087)
    stale: bool  # True: not re-checked for 90 days; the presenter must say it may be out of date


def https_host(url: str) -> str | None:
    """The host of a plain https address, or None for anything that could mislead.

    Refused: other schemes, user names, ports, backslashes, spaces, non-English letters (look-alike hosts),
    bare IP addresses and addresses with no host.
    """
    if not url.isascii() or not url.isprintable() or " " in url or "\\" in url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host = parts.netloc.lower()
    return host if parts.scheme == "https" and _HOST.fullmatch(host) else None


def url_is_on_domain(url: str, domain: str) -> bool:
    """A plain https address whose host is exactly `domain`: no look-alikes or subdomains."""
    return https_host(url) == domain.lower()


class CrisisRegistry:
    """Safe to call from several threads (the chat server answers each request on its own thread)."""

    def __init__(self, path: Path, *, clock: Clock, busy_timeout: float = 5.0) -> None:
        self._clock = clock
        self._lock = threading.RLock()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # busy_timeout: how long to wait, in seconds, while another program holds the file locked
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=busy_timeout)
        self._db.row_factory = sqlite3.Row
        os.chmod(path, 0o600)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """All of the changes inside happen, or none of them."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")  # can fail too (another program is reading), and must then undo
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    @contextmanager
    def _one_view(self) -> Iterator[None]:
        """Several reads that all see the same state, even while another program is installing a pack."""
        with self._lock:
            if self._db.in_transaction:  # already inside `transaction()`
                yield
                return
            self._db.execute("BEGIN")
            try:
                yield
            finally:
                self._db.execute("ROLLBACK")  # nothing was written

    def pack_version(self, country_code: str) -> int | None:
        with self._lock:
            row = self._db.execute("SELECT version FROM crisis_packs WHERE country_code = ?",
                                   (country_code,)).fetchone()
        return None if row is None else row["version"]

    def resources(self, country_code: str, *, personal_use: bool = False) -> list[CrisisResource]:
        """The entries that may be shown for a country, emergency numbers first. Empty when there are none.

        Without `personal_use=True` only verified entries that the public-use reviewer approved are returned.
        """
        code = str(country_code).strip().upper()
        now = self._clock.now_ms()
        with self._one_view():
            rows = self._db.execute(
                "SELECT * FROM crisis_resources WHERE country_code = ? AND status IN ('active','stale') "
                "AND verification IN ('verified','unreviewed_seed') ORDER BY resource_id", (code,)).fetchall()
            allowed = {r["domain"].lower() for r in self._db.execute(
                "SELECT domain FROM crisis_source_allowlist WHERE country_code = ?", (code,))}
            found = [self._as_resource(r, now) for r in rows
                     if r["source_domain"].lower() in allowed
                     and url_is_on_domain(r["source_url"], r["source_domain"])
                     and (r["kind"] not in ("chat", "directory") or https_host(r["contact"]) in allowed)
                     and self._has_verification_record(r)]
        if not personal_use:
            found = [r for r in found if not r.unreviewed_seed and r.reviewer_approved]
        return sorted(found, key=lambda r: (KINDS.index(r.kind), r.resource_id))

    def _has_verification_record(self, row: sqlite3.Row) -> bool:
        """Stored evidence, every required check passed, and no check's latest result is a failure.

        V5 is about age, not trust: a failed one marks nothing here, because old entries are shown as stale.
        """
        if not row["content_hash"] or not row["last_verified_at"]:
            return False
        latest: dict[str, str] = {}
        # a failure recorded at the same moment as a pass wins
        for check in self._db.execute(
                "SELECT rule, outcome FROM crisis_resource_checks WHERE resource_id = ? "
                "ORDER BY at, (outcome <> 'pass'), check_id", (row["resource_id"],)):
            latest[check["rule"]] = check["outcome"]
        if any(outcome != "pass" for rule, outcome in latest.items() if rule != "V5"):
            return False
        return all(latest.get(rule) == "pass" for rule in REQUIRED_CHECKS[row["verification"]])

    @staticmethod
    def _as_resource(row: sqlite3.Row, now: int) -> CrisisResource:
        return CrisisResource(
            resource_id=row["resource_id"], country_code=row["country_code"], region=row["region"], kind=row["kind"],
            name=row["name"], contact=row["contact"], hours=row["hours"], languages=row["languages"],
            source_url=row["source_url"], last_verified_at=row["last_verified_at"],
            unreviewed_seed=row["verification"] == "unreviewed_seed",
            reviewer_approved=bool(row["reviewer_approval_id"]),
            stale=(row["status"] == "stale" or now - row["last_verified_at"] > STALE_AFTER_MS
                   or row["last_verified_at"] - now > CLOCK_SLACK_MS))
