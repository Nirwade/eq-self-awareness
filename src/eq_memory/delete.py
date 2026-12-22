"""Deleting a memory: one atomic step, then layers, then a sweep, with a journal (file 08 sections 7, 9, 10).

The order:
  1. In ONE transaction: write the journal row, remove the memory's words and old versions, remove its vector, take
     away its evidence, and (only if asked) forget the claims that rest on nothing else. After the commit every
     part held in the database is consistent, or nothing changed.
  2. Then each layer outside the database, in order, each safe to repeat: the search index file, the backups.
     The journal records how far it got.
  3. Then a sweep for the deleted words in every place we manage. Only a clean sweep ends as `done`.

If the program stops anywhere, `recover()` reads the journal at the next start and finishes the job.
What the sweep cannot show is in file 08 section 10; this module never says "completely erased".
"""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from eq_memory import migrations
from eq_memory.model import (
    Actor,
    DeleteReason,
    JournalState,
    MemoryRecord,
    NotFound,
    RuleViolation,
    Status,
)

if TYPE_CHECKING:
    from eq_memory.retrieval import MemorySearch

WORDS_PER_FINGERPRINT = 3  # shorter text has no fingerprint of its own: a word or two is found everywhere
MAX_FINGERPRINTS = 5000
_WORD = re.compile(r"\w+", re.UNICODE)


def _hash(salt: str, words: Sequence[str]) -> str:
    return hashlib.sha256((salt + "|" + " ".join(words)).encode("utf-8")).hexdigest()[:20]


def fingerprints(texts: Sequence[str], salt: str) -> list[str]:
    """Salted hashes of every run of three words. They stand in for the text, so a sweep can still look for it
    after a restart, and do not reveal it to anyone who lacks the salt."""
    found: dict[str, None] = {}
    for text in texts:
        words = _WORD.findall(text.lower())
        for i in range(len(words) - WORDS_PER_FINGERPRINT + 1):
            found[_hash(salt, words[i : i + WORDS_PER_FINGERPRINT])] = None
            if len(found) >= MAX_FINGERPRINTS:
                return list(found)
    return list(found)


def matches_in(data: bytes, salt: str, wanted: set[str]) -> int:
    """How many places in this file's text hold a run of three words that is in `wanted`."""
    words = _WORD.findall(data.decode("utf-8", errors="ignore").lower())
    n = WORDS_PER_FINGERPRINT
    return sum(1 for i in range(len(words) - n + 1) if _hash(salt, words[i : i + n]) in wanted)


@dataclass(frozen=True)
class Layer:
    """One place outside the main transaction that may hold what was deleted. `apply` must be safe to repeat."""

    name: str
    apply: Callable[[MemorySearch, MemoryRecord], None]


def _index_layer(search: MemorySearch, record: MemoryRecord) -> None:
    search.index.remove(record.slot_id)
    search._save_index()


def _backups_layer(search: MemorySearch, record: MemoryRecord) -> None:
    path = search.store.path
    if path is not None:
        migrations.reconcile_backups(path)


def default_layers() -> list[Layer]:
    return [Layer("vector_index", _index_layer), Layer("backups", _backups_layer)]


@dataclass(frozen=True)
class DeletionResult:
    record: MemoryRecord
    journal_id: int | None
    state: JournalState | None
    sweep: str
    claims_resting_only_on_it: tuple[str, ...] = ()
    forgotten_claims: tuple[str, ...] = ()
    found_in: tuple[str, ...] = field(default=())


class Deletion:
    """Deletes memories with a journal. `after_step` is only for tests: it is called with each step's name, and a
    test that raises there stands in for a crash."""

    def __init__(
        self, search: MemorySearch, layers: Sequence[Layer] | None = None,
        after_step: Callable[[str], None] | None = None, clock: Callable[[], int] | None = None,
    ) -> None:
        self.search = search
        self.store = search.store
        self.layers = list(default_layers() if layers is None else layers)
        self._after = after_step or (lambda _name: None)
        self._clock = clock or (lambda: int(time.time() * 1000))

    def register(self, layer: Layer) -> None:
        """Add a place that can hold deleted text (a cache, a summary table). It runs after the existing layers."""
        if any(existing.name == layer.name for existing in self.layers):
            raise ValueError(f"layer {layer.name!r} is already registered")
        self.layers.append(layer)

    # --- deleting ----------------------------------------------------------------------------------------------------

    def delete(
        self, memory_id: str, actor: Actor, reason: DeleteReason | str,
        *, forget_claims: bool = False, idempotency_key: str | None = None,
    ) -> DeletionResult:
        """Delete a memory. Claims that rest only on it are listed in the result and kept, unless `forget_claims`."""
        try:
            why = DeleteReason(reason)
        except ValueError:
            raise RuleViolation("Delete reason must be one of: " + ", ".join(r.value for r in DeleteReason)) from None
        before = self.store.get(memory_id)
        if before is None:
            raise NotFound(memory_id)
        if before.status is Status.DELETED:  # already gone (or a retry): the memory service decides what that means
            record = self.search.memory.delete(memory_id, actor, why, idempotency_key=idempotency_key)
            return DeletionResult(record, None, None, "already deleted")
        now = self._clock()
        with self.store.transaction():
            salt = self.store.deletion_salt()
            texts = [before.content, *(v.content for v in self.store.list_versions(memory_id))]
            wanted = fingerprints(texts, salt)
            sole = self.store.claims_resting_only_on(memory_id)
            journal_id = self.store.journal_start(memory_id, why.value, wanted, forget_claims, now)
            record = self.search.memory.delete(memory_id, actor, why, idempotency_key=idempotency_key)
            self.store.delete_embedding(record.slot_id)
            self.store.bump_index_version()
            if forget_claims:
                for claim_id in sole:
                    self.store.forget_claim(claim_id, now)
            self.store.journal_step(journal_id, 1, now)
        self._after("database")
        state, sweep, found = self._finish(journal_id)
        return DeletionResult(record, journal_id, state, sweep, tuple(sole),
                              tuple(sole) if forget_claims else (), tuple(found))

    # --- finishing, and recovering -----------------------------------------------------------------------------------

    def recover(self) -> list[int]:
        """Finish every deletion a stop left half done. Returns the journal ids it finished."""
        finished = []
        for row in self.store.journal_open():
            self._finish(row.journal_id)
            finished.append(row.journal_id)
        return finished

    def _finish(self, journal_id: int) -> tuple[JournalState, str, list[str]]:
        row = self.store.journal_get(journal_id)
        assert row is not None
        if row.state is not JournalState.STARTED:  # another connection finished it already
            return row.state, row.sweep, []
        record = self.store.get(row.memory_id)
        assert record is not None
        for position, layer in enumerate(self.layers):
            step = 2 + position
            if row.step >= step:
                continue  # done before the stop
            layer.apply(self.search, record)
            with self.store.transaction():
                self.store.journal_step(journal_id, step, self._clock())
            self._after(layer.name)
        found = self._sweep(set(row.fingerprints))
        state = JournalState.NEEDS_REVIEW if found else JournalState.DONE
        sweep = ("found in: " + ", ".join(found)) if found else (
            "clean" if row.fingerprints else "not run: the deleted text was too short to fingerprint")
        with self.store.transaction():
            current = self.store.journal_get(journal_id)
            if current is not None and current.state is not JournalState.STARTED:
                return current.state, current.sweep, found  # finished by another connection while we swept
            self.store.journal_finish(journal_id, state, sweep, 2 + len(self.layers), self._clock())
        self._after("sweep")
        return state, sweep, found

    # --- the sweep ---------------------------------------------------------------------------------------------------

    def _locations(self) -> list[tuple[str, Path]]:
        path = self.store.path
        if path is None:
            return []
        places = [("database", path), ("database journal", Path(f"{path}-journal"))]
        places += [(f"backup {p.name}", p) for p in migrations.list_backups(path)]
        return [(name, p) for name, p in places if p.exists()]

    def _sweep(self, wanted: set[str]) -> list[str]:
        """Look for the deleted words in every place we manage. Returns the places that still hold some."""
        if not wanted:
            return []
        salt = self.store.deletion_salt()
        found = []
        for name, path in self._locations():
            try:
                data = path.read_bytes()
            except FileNotFoundError:
                continue  # another connection finished with its journal file between the check and the read
            if matches_in(data, salt, wanted):
                found.append(name)
        return found
