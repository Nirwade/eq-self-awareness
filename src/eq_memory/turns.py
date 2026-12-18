"""The turn log: raw conversation text kept for a limited, changeable time (file 08 section 6, D-076).

Turn text is not kept forever. A setting says for how many days (default 90, 7 to 365). Older turns lose their
text but the row stays, so a memory that cites the turn as its source keeps working and only gains the flag
"source text expired". A conversation can be pinned to keep its text beyond the period.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from eq_memory.model import (
    Actor,
    AuditRow,
    ErasedReason,
    Namespace,
    NotFound,
    Retention,
    RuleViolation,
    TurnRole,
    TurnRow,
)
from eq_memory.service import _now_ms
from eq_memory.sqlite_store import SqliteMemoryStore

DAY_MS = 86_400_000
RETENTION_KEY = "conversation_text_retention_days"
LAST_SWEEP_KEY = "last_turn_expiry_at"
DEFAULT_RETENTION_DAYS = 90
MIN_RETENTION_DAYS = 7
MAX_RETENTION_DAYS = 365
_ERASED = {Retention.ERASED, Retention.EXPIRED}
_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")  # ids go into the permanent audit log, so their shape is fixed
_LATEST_MS = 253_402_300_799_000  # 9999-12-31, the last day this log can write



class ConfirmationRequired(RuleViolation):
    """Shortening the retention erases text for good. The person must confirm the count first."""

    def __init__(self, count: int) -> None:
        super().__init__(f"This would erase the text of {count} turn(s). Confirm that number to go ahead.")
        self.count = count


def _day(at: int) -> str:
    return datetime.fromtimestamp(at / 1000, tz=UTC).strftime("%Y-%m-%d")


def _check_id(value: object, what: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise RuleViolation(f"A {what} is 1 to 128 letters, digits or . _ : -")


def _check_days(days: object) -> int:
    if isinstance(days, bool) or not isinstance(days, int):
        raise RuleViolation("Retention must be a whole number of days")
    if not MIN_RETENTION_DAYS <= days <= MAX_RETENTION_DAYS:
        raise RuleViolation(f"Retention must be from {MIN_RETENTION_DAYS} to {MAX_RETENTION_DAYS} days")
    return days


class TurnLog:
    def __init__(self, store: SqliteMemoryStore, clock: Callable[[], int] = _now_ms) -> None:
        self.store = store
        self._clock = clock

    @classmethod
    def open(cls, base_dir: Path, namespace: Namespace, clock: Callable[[], int] = _now_ms) -> TurnLog:
        """Open the log and run the expiry job if it is due (the startup run)."""
        log = cls(SqliteMemoryStore.open(base_dir, namespace), clock)
        try:
            log.run_expiry_if_due()
        except BaseException:
            log.close()
            raise
        return log

    def close(self) -> None:
        self.store.close()

    # --- turns ----------------------------------------------------------------

    def add_turn(self, conv_id: str, role: TurnRole, text: str, *, turn_id: str | None = None,
                 at: int | None = None) -> TurnRow:
        """Record a turn. Repeating a turn id returns the first one and never brings erased text back."""
        _check_id(conv_id, "conversation id")
        if turn_id is not None:
            _check_id(turn_id, "turn id")
        if not text.strip():
            raise RuleViolation("A turn needs text")
        when = self._clock() if at is None else at
        if isinstance(when, bool) or not isinstance(when, int) or not 0 <= when <= _LATEST_MS:
            raise RuleViolation("A turn's time must be milliseconds since 1970, up to the year 9999")
        turn = TurnRow(turn_id or f"turn_{when:012x}{secrets.token_hex(6)}", conv_id, role, text, when, _day(when))
        with self.store.transaction():
            existing = self.store.get_turn(turn.turn_id)
            if existing is not None:
                if existing.retention is Retention.KEEP and existing.text != text:
                    raise RuleViolation("This turn id already holds different text")
                return existing
            self.store.insert_turn(turn)
        return turn

    def get(self, turn_id: str) -> TurnRow:
        turn = self.store.get_turn(turn_id)
        if turn is None:
            raise NotFound(turn_id)
        return turn

    def list(self, conv_id: str) -> list[TurnRow]:
        return self.store.list_turns(conv_id)

    def redact(self, turn_id: str, new_text: str) -> TurnRow:
        """Replace part of a turn's text (for example a detail that should not be kept)."""
        if not new_text.strip():
            raise RuleViolation("Redacted text cannot be empty; erase the turn instead")
        with self.store.transaction():
            if not self.store.redact_turn(turn_id, new_text):
                self.get(turn_id)
                raise RuleViolation("This turn's text is already erased")
            self._audit("turn_redacted", Actor.HUMAN, turn_id)
        return self.get(turn_id)

    def erase_turn(self, turn_id: str) -> TurnRow:
        """The person erases one turn's text now."""
        with self.store.transaction():
            if self.store.erase_turn(turn_id, ErasedReason.USER, self._clock()):
                self._audit("turn_erased", Actor.HUMAN, turn_id)
            else:
                self.get(turn_id)  # missing is an error; already erased is fine
        return self.get(turn_id)

    def delete_conversation(self, conv_id: str) -> int:
        """Erase all text of a conversation now, pinned or not, and unpin it. Returns the turns erased."""
        _check_id(conv_id, "conversation id")
        with self.store.transaction():
            erased = self.store.erase_conversation_turns(conv_id, self._clock())
            self.store.unpin_conversation(conv_id)
            self._audit("conversation_erased", Actor.HUMAN, conv_id, f"{erased} turn(s)")
        return erased

    # --- retention setting ----------------------------------------------------

    def retention_days(self) -> int:
        stored = self.store.get_setting(RETENTION_KEY)
        return DEFAULT_RETENTION_DAYS if stored is None else int(stored)

    def would_erase(self, days: int, now: int | None = None) -> int:
        """How many turns would lose their text if the retention were `days` now."""
        return self.store.count_expirable_turns((self._clock() if now is None else now) - _check_days(days) * DAY_MS)

    def set_retention_days(self, days: int, *, confirm_erasing: int | None = None) -> int:
        """Change the setting. Shortening it erases text that cannot come back, so the person must first
        see the count (`would_erase`) and send it back as `confirm_erasing`. Lengthening never needs it
        and never restores text that already expired. Returns the number of turns erased by the change."""
        days = _check_days(days)
        now = self._clock()
        with self.store.transaction():
            count = self.would_erase(days, now) if days < self.retention_days() else 0
            if count and (isinstance(confirm_erasing, bool) or confirm_erasing != count):
                raise ConfirmationRequired(count)
            self.store.put_setting(RETENTION_KEY, str(days))
            self._audit("retention_changed", Actor.HUMAN, None, f"{days} days")
            return self._expire(now) if count else 0

    # --- expiry job -----------------------------------------------------------

    def run_expiry(self, now: int | None = None) -> int:
        """Erase the text of every unpinned turn older than the setting. Returns how many."""
        moment = self._clock() if now is None else now
        with self.store.transaction():
            erased = self._expire(moment)
            self.store.put_setting(LAST_SWEEP_KEY, str(moment))
        return erased

    def run_expiry_if_due(self, now: int | None = None) -> int | None:
        """Run the job at startup and then at most once a day. None when it was not due."""
        moment = self._clock() if now is None else now
        last = self.store.get_setting(LAST_SWEEP_KEY)
        if last is not None and 0 <= moment - int(last) < DAY_MS:
            return None
        return self.run_expiry(moment)

    def _expire(self, now: int) -> int:
        erased = self.store.expire_turns(now - self.retention_days() * DAY_MS, now)
        if erased:
            self._audit("turns_expired", Actor.SYSTEM, None, f"{erased} turn(s)")
        return erased

    # --- pinned conversations -------------------------------------------------

    def pin(self, conv_id: str) -> bool:
        _check_id(conv_id, "conversation id")
        with self.store.transaction():
            added = self.store.pin_conversation(conv_id, self._clock())
            if added:
                self._audit("conversation_pinned", Actor.HUMAN, conv_id)
        return added

    def unpin(self, conv_id: str) -> bool:
        """Text older than the setting is erased at the next expiry run."""
        with self.store.transaction():
            removed = self.store.unpin_conversation(conv_id)
            if removed:
                self._audit("conversation_unpinned", Actor.HUMAN, conv_id)
        return removed

    def pinned(self) -> list[str]:
        return [conv_id for conv_id, _ in self.store.list_pinned()]

    # --- what memories need to know -------------------------------------------

    def source_text_expired(self, source_ref: str | None) -> bool:
        """True if the memory's source is a turn whose text has gone. The memory itself is untouched (D-076)."""
        turn = self.store.get_turn(source_ref) if source_ref else None
        return turn is not None and turn.retention in _ERASED

    def memory_source_text_expired(self, memory_id: str) -> bool:
        record = self.store.get(memory_id)
        if record is None:
            raise NotFound(memory_id)
        return self.source_text_expired(record.source_ref)

    def _audit(self, action: str, actor: Actor, target: str | None, note: str = "") -> None:
        # ids and counts only, never turn text: the audit log is permanent
        self.store.add_audit(AuditRow(None, action, actor, f"{target or ''} {note}".strip(), self._clock()))
