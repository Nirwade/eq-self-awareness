"""Pure lifecycle rules: time state, identical-content key, request fingerprints.

No database code. One place decides what "past", "present" and "future" mean, so
every retrieval path agrees (D-063), and one place decides what "identical" means (D-064).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from eq_memory.model import RuleViolation, TimeState

_SPACES = re.compile(r"\s+")
_TRAILING = " .,;:!?"
GONE = "deleted"  # fingerprint of an operation whose memory was deleted


def time_state(start_time: int | None, expires_at: int | None, now: int) -> TimeState:
    """Future before the start, past from the expiry moment on, otherwise present."""
    if start_time is not None and now < start_time:
        return TimeState.FUTURE
    if expires_at is not None and now >= expires_at:
        return TimeState.PAST
    return TimeState.PRESENT


def check_window(start_time: int | None, expires_at: int | None) -> None:
    if start_time is not None and expires_at is not None and expires_at <= start_time:
        raise RuleViolation("A memory must expire after it starts")


def normalise_text(text: str) -> str:
    """Case, spacing and trailing punctuation do not make a fact different. Wording does."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return _SPACES.sub(" ", folded).strip().rstrip(_TRAILING)


def content_key(content: str, kind: str, start_time: int | None, expires_at: int | None) -> str:
    """Two memories are identical only if text, kind and time window all match."""
    parts = [normalise_text(content), kind, str(start_time), str(expires_at)]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def fingerprint(*parts: object) -> str:
    """Identifies what a request asked for, so a reused key with a different request is caught."""
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()
