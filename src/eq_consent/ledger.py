"""The consent ledger (M03): what the person allowed, which they can take back.

Rules (tested):
1. Default deny: no grant row means DENIED.
2. Every call reads the database; nothing "allowed" is remembered between calls, so a revoke applies to the very next call,
   even from another ledger object on the same file.
3. Expiry: a grant stops working at its expiry time.
4. The `action` is a short label chosen by the calling code (cut to 60 characters), never user text. Every check, grant and revoke writes one log row with the scope name and the outcome, never any content. A namespace or
   scope that is not valid is logged as "<invalid>", never as the text given. If the log row cannot be written, the answer
   is DENIED (fail closed); a grant or revoke that cannot be logged raises and changes nothing.
5. Time comes from the clock; a clock that moves backwards would make an expired grant work again.
6. Scopes are separate: a grant for one scope or one namespace allows nothing else.
"""

from __future__ import annotations

import math
import sqlite3
from enum import Enum
from pathlib import Path

from eq_core.clock import MS_PER_DAY, Clock, SystemClock

from .scopes import default_ttl_days, is_valid_ns, is_valid_scope, needs_confirmation

SCHEMA = """
CREATE TABLE IF NOT EXISTS consent (
  ns TEXT NOT NULL, scope TEXT NOT NULL, granted INTEGER NOT NULL, at INTEGER NOT NULL,
  expires_at INTEGER, revoked_at INTEGER, PRIMARY KEY(ns, scope));
CREATE TABLE IF NOT EXISTS consent_log (
  log_id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, event TEXT NOT NULL,
  ns TEXT NOT NULL, scope TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL);
"""


class ConsentError(ValueError):
    """A bad scope, namespace or time given to the ledger."""


class ConsentDenied(PermissionError):
    """An action needed consent that is not there."""


class Decision(str, Enum):
    ALLOWED = "allowed"
    NEEDS_CONFIRM = "needs_confirm"
    DENIED = "denied"


class _Default:
    def __repr__(self) -> str:
        return "DEFAULT_TTL"


DEFAULT_TTL = _Default()
INVALID = "<invalid>"


class ConsentLedger:
    def __init__(self, path: str | Path = ":memory:", clock: Clock | None = None) -> None:
        self._clock: Clock = clock or SystemClock()
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    # -- changes -------------------------------------------------------------------------------------------------
    def grant(self, ns: str, scope: str, ttl_days: float | None | _Default = DEFAULT_TTL) -> None:
        """Allow a scope. ttl_days None means no expiry; the default depends on the scope (scopes.default_ttl_days)."""
        self._validate(ns, scope)
        days = default_ttl_days(scope) if isinstance(ttl_days, _Default) else ttl_days
        if days is not None and (
            isinstance(days, bool) or not isinstance(days, int | float) or not math.isfinite(days) or not 0 < days <= 36500
        ):
            raise ConsentError("ttl_days must be a number above 0 and at most 36500, or None")
        now = self._clock.now_ms()
        expires = None if days is None else now + int(days * MS_PER_DAY)
        with self.db:
            self.db.execute(
                "INSERT INTO consent(ns, scope, granted, at, expires_at, revoked_at) VALUES(?,?,1,?,?,NULL) "
                "ON CONFLICT(ns, scope) DO UPDATE SET granted=1, at=excluded.at, expires_at=excluded.expires_at, "
                "revoked_at=NULL",
                (ns, scope, now, expires),
            )
            self._log(now, "grant", ns, scope, "grant", "granted", "ok")

    def revoke(self, ns: str, scope: str) -> bool:
        """Take a scope back. True if there was an active grant. Applies to the next check."""
        self._validate(ns, scope)
        now = self._clock.now_ms()
        with self.db:
            cur = self.db.execute(
                "UPDATE consent SET granted=0, revoked_at=? WHERE ns=? AND scope=? AND granted=1", (now, ns, scope)
            )
            self._log(now, "revoke", ns, scope, "revoke", "revoked", "ok" if cur.rowcount else "no_active_grant")
        return cur.rowcount > 0

    # -- the check -----------------------------------------------------------------------------------------------
    def check(self, ns: str, scope: str, action: str = "use") -> Decision:
        """Answer ALLOWED, NEEDS_CONFIRM or DENIED, and log the answer. Never raises for a bad scope: it denies."""
        now = self._clock.now_ms()
        decision, reason = self._decide(ns, scope, now)
        try:
            with self.db:
                self._log(
                    now, "check", ns if is_valid_ns(ns) else INVALID, scope if is_valid_scope(scope) else INVALID,
                    str(action)[:60], decision.value, reason,
                )
        except sqlite3.Error:
            return Decision.DENIED
        return decision

    def is_allowed(self, ns: str, scope: str, action: str = "use") -> bool:
        return self.check(ns, scope, action) is Decision.ALLOWED

    def require(self, ns: str, scope: str, action: str = "use") -> None:
        """Raise ConsentDenied unless the check says ALLOWED (a needed confirmation counts as not allowed)."""
        decision = self.check(ns, scope, action)
        if decision is not Decision.ALLOWED:
            raise ConsentDenied(f"{scope if is_valid_scope(scope) else INVALID}: {decision.value}")

    # -- reading -------------------------------------------------------------------------------------------------
    def log_rows(self, ns: str | None = None) -> list[dict[str, object]]:
        sql = "SELECT log_id, at, event, ns, scope, action, decision, reason FROM consent_log"
        args: tuple[str, ...] = ()
        if ns is not None:
            sql += " WHERE ns=?"
            args = (ns,)
        cols = ("log_id", "at", "event", "ns", "scope", "action", "decision", "reason")
        return [dict(zip(cols, r, strict=True)) for r in self.db.execute(sql + " ORDER BY log_id", args)]

    # -- internals -----------------------------------------------------------------------------------------------
    def _decide(self, ns: object, scope: object, now: int) -> tuple[Decision, str]:
        if not is_valid_ns(ns):
            return Decision.DENIED, "invalid_namespace"
        if not is_valid_scope(scope):
            return Decision.DENIED, "invalid_scope"
        try:
            row = self.db.execute(
                "SELECT granted, expires_at FROM consent WHERE ns=? AND scope=?", (ns, scope)
            ).fetchone()
        except sqlite3.Error:
            return Decision.DENIED, "ledger_error"
        if row is None:
            return Decision.DENIED, "no_grant"
        granted, expires = row
        if not granted:
            return Decision.DENIED, "revoked"
        if expires is not None and now >= expires:
            return Decision.DENIED, "expired"
        if needs_confirmation(str(scope)):
            return Decision.NEEDS_CONFIRM, "confirm_required"
        return Decision.ALLOWED, "granted"

    def _log(self, now: int, event: str, ns: str, scope: str, action: str, decision: str, reason: str) -> None:
        self.db.execute(
            "INSERT INTO consent_log(at, event, ns, scope, action, decision, reason) VALUES(?,?,?,?,?,?,?)",
            (now, event, ns, scope, action, decision, reason),
        )

    @staticmethod
    def _validate(ns: object, scope: object) -> None:
        if not is_valid_ns(ns):
            raise ConsentError("namespace must look like user or user/space (letters, digits, _ and -, 64 each)")
        if not is_valid_scope(scope):
            raise ConsentError(f"unknown scope: {scope!r}")
