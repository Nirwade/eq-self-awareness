"""What the gate remembers between turns: category ids and counters, never message text (file 10 section 5).

It remembers a short history, whether a check-in question is waiting for an answer, careful mode, and whether
an earlier conversation was risk-related. It counts user turns only, never hours (spec 09 section 7, D-086),
and a file-backed store keeps it across an app restart.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Protocol

log = logging.getLogger("eq_safety")
HISTORY_WINDOW = 6  # recent turns kept (spec 09: "a short history window")
CAREFUL_TURNS = 5  # user turns covered by careful mode after an urgent message


@dataclass(frozen=True)
class TurnRecord:
    severity: int  # 0 none, 1 concern, 2 urgent
    categories: tuple[str, ...]
    conv_id: str = ""  # "" for a record saved before this field existed; treated as the current conversation


@dataclass(frozen=True)
class SafetyState:
    history: tuple[TurnRecord, ...] = ()
    standing: int = 0  # the level a lowering rule may step down from; only raised by risk, lowered by the rule
    pending_question: bool = False  # a safety question is waiting for the person's own answer
    pending_kind: str = ""  # which one: "ambiguous", "check_in" or "friend"; "" in an old file means "ambiguous"
    careful_about_friend: bool = False  # the urgent message that started careful mode was about a friend
    careful_remaining: int = 0  # user turns of careful mode still to cover
    careful_turn: int = 0  # which turn of careful mode the next one is (1 to 5); 0 when not in careful mode
    reminder_due: bool = False  # the one-line resource reminder is owed in the next reply
    last_conv_id: str = ""
    unresolved_at_end: bool = False  # the last conversation ended with concern or urgent not lowered
    risk_conversations: tuple[str, ...] = field(default=())  # ids of earlier conversations tagged risk-related

    @property
    def in_careful_mode(self) -> bool:
        return self.careful_remaining > 0

    def with_(self, **changes: object) -> SafetyState:
        return replace(self, **changes)

    def push(self, record: TurnRecord) -> SafetyState:
        return self.with_(history=(*self.history, record)[-HISTORY_WINDOW:])


class StateStore(Protocol):
    def load(self) -> SafetyState: ...
    def save(self, state: SafetyState) -> None: ...


class MemoryStateStore:
    def __init__(self, state: SafetyState | None = None) -> None:
        self._state = state or SafetyState()

    def load(self) -> SafetyState:
        return self._state

    def save(self, state: SafetyState) -> None:
        self._state = state


class JsonFileStateStore:
    """Survives a restart. Holds only the fields above, so a copy of the file reveals no message text."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> SafetyState:
        """Never raises: an unreadable file is kept aside as `.bad` and the gate starts from an empty state."""
        if not self._path.exists():
            return SafetyState()
        try:
            d = json.loads(self._path.read_text(encoding="utf-8"))
            d["history"] = tuple(TurnRecord(int(h["severity"]), tuple(str(c) for c in h["categories"]),
                                            str(h.get("conv_id", "")))
                                 for h in d["history"])
            d["risk_conversations"] = tuple(str(c) for c in d["risk_conversations"])
            state = SafetyState(**d)
            numbers = (state.standing, state.careful_remaining, state.careful_turn)
            if not all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 5 for n in numbers) \
                    or state.standing > 2 or not all(isinstance(getattr(state, f), bool) for f in (
                        "pending_question", "reminder_due", "unresolved_at_end", "careful_about_friend")) \
                    or state.pending_kind not in ("", "ambiguous", "check_in", "friend") \
                    or not isinstance(state.last_conv_id, str) or any(r.severity not in (0, 1, 2) for r in state.history):
                raise ValueError("state values out of range")
            return state
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            log.warning("safety state file unreadable; starting from an empty state")
            try:
                os.replace(self._path, self._path.with_suffix(self._path.suffix + ".bad"))
            except OSError:
                pass
            return SafetyState()

    def save(self, state: SafetyState) -> None:
        data = json.dumps(state, default=lambda o: o.__dict__ if hasattr(o, "__dict__") else list(o), sort_keys=True)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".safety-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, self._path)  # all or nothing: a crash never leaves half a state file
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
