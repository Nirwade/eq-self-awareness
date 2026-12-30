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
import os
import re
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from eq_memory import migrations
from eq_memory.export import export_paths, exports_containing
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

SHORTEST_RUN = 3  # words
LONGEST_RUN = 6
MAX_FINGERPRINTS = 5000
_WORD = re.compile(r"\w+", re.UNICODE)
_DATABASE_LIKE = re.compile(r"\.(db|db-journal|db-wal|db-shm|tvim|tvim\.ver)$|\.restoring")


def _hash(salt: str, words: Sequence[str]) -> str:
    return hashlib.sha256((salt + "|" + " ".join(words)).encode("utf-8")).hexdigest()[:20]


def _run_length(words: int) -> int:
    """Six words, or the whole text when it is shorter; nothing under three."""
    return min(words, LONGEST_RUN) if words >= SHORTEST_RUN else 0


def fingerprints(texts: Sequence[str], salt: str) -> list[str]:
    """Salted hashes of runs of words ("length:hash"). They stand in for the text, so a sweep can still look for it
    after a restart, and do not reveal it to anyone who lacks the salt. Runs are long on purpose: short ones such
    as "in the morning" are everywhere and would raise false alarms."""
    found: dict[str, None] = {}
    for text in texts:
        words = _WORD.findall(text.lower())
        n = _run_length(len(words))
        for i in range(len(words) - n + 1 if n else 0):
            found[f"{n}:{_hash(salt, words[i : i + n])}"] = None
            if len(found) >= MAX_FINGERPRINTS:
                return list(found)
    return list(found)


def _sizes(wanted: set[str]) -> dict[int, set[str]]:
    sizes: dict[int, set[str]] = {}
    for item in wanted:
        length, _, digest = item.rpartition(":")
        sizes.setdefault(int(length or SHORTEST_RUN), set()).add(digest)  # no length: written by the first version
    return sizes


def matches_in(data: bytes, salt: str, wanted: set[str]) -> int:
    """How many places in this file's text hold a run of words that is in `wanted`."""
    words = _WORD.findall(data.decode("utf-8", errors="ignore").lower())
    return sum(1 for n, digests in _sizes(wanted).items()
               for i in range(len(words) - n + 1) if _hash(salt, words[i : i + n]) in digests)


def not_shared_with(wanted: set[str], texts: Sequence[str], salt: str) -> set[str]:
    """`wanted` without the runs that also occur in `texts` (kept memories may rightly say the same thing)."""
    kept: set[str] = set()
    for n, digests in _sizes(wanted).items():
        for text in texts:
            words = _WORD.findall(text.lower())
            kept.update(f"{n}:{h}" for i in range(len(words) - n + 1)
                        if (h := _hash(salt, words[i : i + n])) in digests)
    return wanted - kept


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
    activities_resting_only_on_it: tuple[str, ...] = ()  # forgotten together with the claims, or kept with them
    forgot_activities: bool = False
    exported_copies: tuple[str, ...] = ()  # files the person exported that hold it; the system cannot reach them


def _diagnostics_path() -> Path:
    """The same answer as `eq_core.diagnostics.default_path` (a test keeps them equal; this package may not import
    eq_core)."""
    override = os.environ.get("EQ_DIAG_DB")
    if override:
        return Path(override)
    root = next((p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").exists()), Path.cwd())
    return root / "data" / "diagnostics.noindex" / "diagnostics.db"


def outside_locations() -> list[Path]:
    """Places the policy lists that are not in the data folder: the diagnostics file and the model server's logs.
    They are only read, never changed."""
    diagnostics = _diagnostics_path()
    logs = sorted((Path.home() / ".ollama" / "logs").glob("*.log"))
    return [diagnostics, Path(f"{diagnostics}-journal"), *logs]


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
        self.extra_locations: list[Path] = outside_locations()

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
        with self.store.transaction():  # the memory and everything tied to it: all of them or none (design 29)
            others = self.search.memory.tied_to(memory_id)
            first = self._from_database(before, actor, why, forget_claims, idempotency_key, now)
            rest = [self._from_database(self.store.get(i), actor, why, forget_claims, None, now) for i in others]
            self.store.restore_untied(now)
        self._after("database")
        record, journal_id, sole, activities = first
        state, sweep, found = self._finish(journal_id)
        for other in rest:
            other_state, other_sweep, other_found = self._finish(other[1])
            if other_found:
                state, sweep, found = other_state, other_sweep, [*found, *other_found]
            sole, activities = sole + other[2], activities + other[3]
        sole, activities = list(dict.fromkeys(sole)), list(dict.fromkeys(activities))
        copies = dict.fromkeys(p for i in (memory_id, *others) for p in exports_containing(self.store.path, i))
        return DeletionResult(record, journal_id, state, sweep, tuple(sole),
                              tuple(sole) if forget_claims else (), tuple(found),
                              tuple(activities), forget_claims, tuple(copies))

    def _from_database(
        self, before: MemoryRecord, actor: Actor, why: DeleteReason, forget_claims: bool,
        idempotency_key: str | None, now: int,
    ) -> tuple[MemoryRecord, int, list[str], list[str]]:
        """One memory's part of the database step. Joins the caller's transaction."""
        memory_id = before.memory_id
        salt = self.store.deletion_salt()
        sole = self.store.claims_resting_only_on(memory_id)
        texts = [before.content, *(v.content for v in self.store.list_versions(memory_id))]
        activities = self.store.activities_resting_only_on(memory_id)
        if forget_claims:
            texts += [self.store.claim_words(claim_id) for claim_id in sole]
            texts += [self.store.activity_words(activity_id) for activity_id in activities]
        wanted = fingerprints(texts, salt)
        journal_id = self.store.journal_start(memory_id, why.value, wanted, forget_claims, now)
        record = self.search.memory.delete(memory_id, actor, why, idempotency_key=idempotency_key, tied=False)
        self.store.delete_embedding(record.slot_id)
        self.store.bump_index_version()
        if forget_claims:
            for claim_id in sole:
                self.store.forget_claim(claim_id, now)
            for activity_id in activities:
                self.store.forget_activity(activity_id, now)
        self.store.forget_open_questions(memory_id)  # read from it and never answered: nothing to keep
        self.store.forget_candidates(memory_id)  # a guess nobody confirmed goes with its only source
        self.store.journal_step(journal_id, 1, now)
        return record, journal_id, list(sole), list(activities)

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
        stored = set(row.fingerprints)
        wanted = not_shared_with(stored, self._kept_texts(), self.store.deletion_salt()) if stored else stored
        found = self._sweep(row.memory_id, wanted)
        state = JournalState.NEEDS_REVIEW if found else JournalState.DONE
        sweep = ("found in: " + ", ".join(found)) if found else (
            "clean" if wanted
            else "not run: the same words are in a kept memory (the database rows were checked)" if stored
            else "not run: the deleted text was too short to fingerprint (the database rows were checked)")
        with self.store.transaction():
            current = self.store.journal_get(journal_id)
            if current is not None and current.state is not JournalState.STARTED:
                return current.state, current.sweep, found  # finished by another connection while we swept
            self.store.journal_finish(journal_id, state, sweep, 2 + len(self.layers), self._clock())
        self._after("sweep")
        return state, sweep, found

    # --- the sweep ---------------------------------------------------------------------------------------------------

    def _kept_texts(self) -> list[str]:
        texts: list[str] = []
        for memory_id in self.store.iter_ids():
            record = self.store.get(memory_id)
            if record is not None and record.status is not Status.DELETED:
                texts.append(record.content)
                texts += [v.content for v in self.store.list_versions(memory_id)]
        return texts

    def _database_files(self) -> list[tuple[str, Path]]:
        """This memory area's database, a restore's leftover copy, and its backups."""
        path = self.store.path
        if path is None:
            return []
        places = [("database", path), ("restore leftover", migrations.leftover_path(path))]
        places += [(f"backup {p.name}", p) for p in migrations.list_backups(path)]
        return [(name, p) for name, p in places if p.exists()]

    def _locations(self) -> list[tuple[str, Path]]:
        """Every file under the data folder that can hold text of this memory area, plus any extra ones.

        Left out: other memory areas' databases (they may rightly say the same words), and files the person
        exported (they are theirs; the result names them)."""
        path = self.store.path
        if path is None:
            return []
        places = self._database_files()
        places += [(f"{name} journal", Path(f"{p}-journal")) for name, p in places]
        ours = {p.resolve() for _name, p in places}
        exported = {Path(p) for p in export_paths(path)}
        folder = path.parent.parent
        for file in sorted(folder.rglob("*")):
            if not file.is_file() or file.resolve() in ours or file.resolve() in exported:
                continue
            if _DATABASE_LIKE.search(file.name) and not (file.parent == path.parent and file.name.startswith(
                    f"{path.stem}.tvim")):
                continue
            places.append((str(file.relative_to(folder)), file))
        places += [(str(extra), extra) for extra in self.extra_locations]
        return [(name, p) for name, p in places if p.exists()]

    def _sweep(self, memory_id: str, wanted: set[str]) -> list[str]:
        """Two looks in every place we manage: the database rows themselves (exact, whatever the length of the
        text), and the files' bytes for runs of the deleted words. Returns the places that still hold something."""
        found: dict[str, None] = {}
        path = self.store.path
        claims = migrations.forgotten_claim_ids(path) if path is not None else []
        for name, file in self._database_files():
            try:
                if migrations.holds_deleted(file, [memory_id], claims):
                    found[name] = None
            except FileNotFoundError:
                continue
            except (sqlite3.Error, ValueError, OSError):
                found[f"{name} (cannot be read)"] = None
        if wanted:
            salt = self.store.deletion_salt()
            for name, file in self._locations():
                try:
                    data = file.read_bytes()
                except FileNotFoundError:
                    continue  # another connection finished with its journal file between the check and the read
                except OSError:
                    found[f"{name} (cannot be read)"] = None
                    continue
                if matches_in(data, salt, wanted):
                    found[name] = None
        return list(found)


def statement(result: DeletionResult) -> str:
    """What may be told to the person after a deletion (file 08 section 10: G1 to G3, and the exceptions)."""
    if result.journal_id is None:
        return "That memory had already been deleted."
    lines = ["It can no longer be found or shown.",
             "It was removed from the database, the search index and the backups this program manages."]
    if result.state is JournalState.DONE and result.sweep == "clean":
        lines.append("A check of those places found no copy of its text. Small fragments of it could be missed.")
    elif result.state is JournalState.DONE:
        lines.append("Its words could not be searched for on their own, so only the database records were checked.")
    else:
        lines = ["It can no longer be found or shown.",
                 f"It is not confirmed removed everywhere; please check: {', '.join(result.found_in)}."]
    if result.claims_resting_only_on_it and not result.forgotten_claims:
        lines.append(f"{len(result.claims_resting_only_on_it)} fact(s) learned only from it are still kept.")
    if result.activities_resting_only_on_it and not result.forgot_activities:
        lines.append(f"{len(result.activities_resting_only_on_it)} activity record(s) from it alone are still kept.")
    if result.exported_copies:
        lines.append("You exported it before; these files are yours and were not changed: "
                     + ", ".join(result.exported_copies) + ".")
    lines.append("This does not cover copies outside this program: Time Machine or other backups, your own copies, "
                 "what another program still holds in memory, or what the disk may still hold.")
    return " ".join(lines)
