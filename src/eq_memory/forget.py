"""The Forget control (design 27 section 6, D-108, task T-S2-17).

The person picks a memory or a fact. Everything it could mean is held at once: not returned by search, the person
model or the chat. One preview says what goes and what stays. Nothing is erased until the person confirms, and the
whole set then goes under one journal, which is finished at the next open if a stop interrupts it.

The walk follows recorded lineage only. The same fact said somewhere with no link is not found: an item whose words
mention it is held for the person to decide, and items close in meaning are only shown.

The request keeps ids, and salted hashes of words. It never keeps the words.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from eq_memory import limits, lineage, migrations, sqlite_store, ties, trust
from eq_memory.export import exports_containing
from eq_memory.model import (
    Actor,
    AuditRow,
    DeleteReason,
    ErasedReason,
    Kind,
    RuleViolation,
    SourceType,
    Status,
)

if TYPE_CHECKING:
    from eq_memory.retrieval import MemorySearch
    from eq_memory.sqlite_store import SqliteMemoryStore

Node = tuple[str, str]

RELATED_AT = 0.5  # cosine similarity. Only decides what is shown, never what is held or erased
KEPT_MARK = " (kept by your choice)"
_WORD = re.compile(r"\w+")
# Words too common to show that two sentences speak of the same fact.
_COMMON = frozenset("""
    a about after all also am an and any are around as at back be because been before being but by can could day did
    do does doing done down each every for from get gets go goes going got had has have having he her here him his how
    i if in into is it its just keep keeps know like likes live lives made make makes many may me might more most much
    must my need needs new no not now of off on once one only or other our out over own really said say says she should
    so some still such take than that the their them then there these they thing things this those time to too two up
    upstairs downstairs us use uses very want wants was way we week well were what when where which while who why will
    with work worked working works would year yes you your another likely probably
""".split())  # noqa: SIM905  a list this long reads better as text


class UnknownTarget(ValueError):
    """There is no such item, or no such request."""


@dataclass(frozen=True)
class Preview:
    request_id: str
    stamp: str
    target: Node
    erase: frozenset[Node]
    messages: frozenset[str]
    stays: frozenset[Node]
    mentions: frozenset[Node]
    related: frozenset[Node] = frozenset()


@dataclass(frozen=True)
class Outcome:
    changed: bool
    preview: Preview | None = None
    journal_id: int | None = None
    state: str | None = None
    statement: str = ""


# --- the walk ----------------------------------------------------------------------------------------------------------


def _hashes(salt: str, texts: list[str]) -> set[str]:
    words = {w for text in texts for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _COMMON}
    return {hashlib.sha256(f"{salt}:{w}".encode()).hexdigest()[:20] for w in words}


def _live_nodes(store: SqliteMemoryStore) -> list[Node]:
    return [(kind, ident) for kind, (table, column, condition) in lineage.DERIVED.items()
            for ident in sqlite_store.live_ids(store.connection, table, column, condition)]


def _fallen(store: SqliteMemoryStore, roots: set[Node]) -> set[Node]:
    """What has no support left once `roots` go. An input erased before counts as gone too, so forgetting two sources
    one after the other takes what rested on both. Only what was built on `roots` is considered. Two items that only
    support each other, with no real source at all, are left alone (D-108)."""
    support: dict[Node, dict[str, set[Node]]] = {}
    for out_kind, out_id, in_kind, in_id, group in sqlite_store.lineage_support(store.connection):
        support.setdefault((out_kind, out_id), {}).setdefault(group, set()).add((in_kind, in_id))
    unsourced = {node for node, found in trust.statuses(store, list(support)).items()
                 if found.status is trust.TrustStatus.UNVERIFIED}
    spared = set()
    for root in roots & unsourced:
        above = lineage.ancestors(store, root)
        spared |= {node for node in above if node in unsourced and node in lineage.descendants(store, root)}
    built_on = set().union(*(lineage.descendants(store, root) for root in roots)) - spared - roots
    live = set(_live_nodes(store))
    inputs_used = {node for groups in support.values() for inputs in groups.values() for node in inputs}
    erased_before = {node for node in inputs_used if node[0] != "turn" and node not in live}  # messages stay (D-108)
    gone = roots | erased_before
    fallen: set[Node] = set()
    changed = True
    while changed:
        changed = False
        for output in built_on - fallen:
            groups = support.get(output, {})
            if groups and all(inputs & gone for inputs in groups.values()):
                fallen.add(output)
                gone.add(output)
                changed = True
    return fallen


def _walk(store: SqliteMemoryStore, request: sqlite3.Row) -> Preview:
    """What one open request means now."""
    db = store.connection
    items = sqlite_store.forget_items(db, request["request_id"])
    target = (request["target_kind"], request["target_id"])
    confirmed = bool(request["confirmed"])
    chosen = {node for node, choice in items.items() if choice == "chosen"}
    kept = {node for node, choice in items.items() if choice in ("kept", "copy")}
    roots = chosen if confirmed else chosen | {target}
    live = set(_live_nodes(store))
    tied = store.memory_ties()
    # What was asked for includes its merged copies and, for a summary, its originals (design 29).
    roots = roots | {("memory", i) for i in ties.asked_for(tied, [i for k, i in roots if k == "memory"])}
    going = roots | _fallen(store, roots) if roots else set()
    while True:  # what fell takes its own copies and the summaries made from it
        more = {("memory", i) for i in ties.built_from(tied, [i for k, i in going if k == "memory"])} - going
        if not more:
            break
        going |= more | _fallen(store, going | more)
    erase = (going & live) - kept

    messages: set[str] = set()
    for root in roots:
        messages |= {ident for kind, ident in {root, *lineage.ancestors(store, root)} if kind == "turn"}
    messages = {ident for ident in messages if sqlite_store.turn_text(db, ident)}

    wanted = set(json.loads(request["fingerprints"]))
    salt = store.deletion_salt()
    if confirmed:  # what was found then is still to decide; a later statement is a new one
        mentions = {node for node, choice in items.items() if choice == "mention"} & live
    else:
        settled = {node for node, choice in items.items() if choice in ("kept", "copy", "rewritten")}
        mentions = {node for node in live - erase - settled
                    if wanted & _hashes(salt, sqlite_store.item_texts(db, *node))}
    mentions -= erase

    touched = lineage.descendants(store, target)
    for ident in messages:
        touched |= lineage.descendants(store, ("turn", ident))
    stays = (touched & live) - erase - mentions
    stamp = hashlib.sha256(repr([sorted(part) for part in (erase, messages, stays, mentions)]).encode()).hexdigest()[:16]
    return Preview(request["request_id"], stamp, target, frozenset(erase), frozenset(messages), frozenset(stays),
                   frozenset(mentions))


def held(store: SqliteMemoryStore) -> set[Node]:
    """Everything an unfinished request could mean. Search, the person model and the chat leave these out."""
    out: set[Node] = set()
    for request in sqlite_store.forget_open_requests(store.connection):
        preview = _walk(store, request)
        out |= preview.erase | preview.mentions
    tied = store.memory_ties()
    for ids in pending_requests(store).values():  # recognised in the chat and not yet chosen (design 28)
        for memory_id in sorted(ties.goes_with(tied, ids)):
            record = store.get(memory_id)
            if record is None or record.status is Status.DELETED:
                continue  # forgotten another way: there is nothing left to choose, so it holds nothing
            out.add(("memory", memory_id))
            out |= lineage.descendants(store, ("memory", memory_id))
    return out


PENDING_KEY = "write_requests"


def pending_requests(store: SqliteMemoryStore) -> dict[str, list[str]]:
    """Request id -> the memory ids it could mean. Ids only."""
    return json.loads(store.get_setting(PENDING_KEY) or "{}")


# --- what removes each representation from the live files --------------------------------------------------------------
# Looked up by name each time, so a test can switch one off and see it matter.


def _wipe_memories(search: MemorySearch, ids: list[str], actor: Actor) -> None:
    for memory_id in ids:
        record = search.store.get(memory_id)
        if record is not None and record.status is not Status.DELETED:
            search.memory.delete(memory_id, actor, DeleteReason.USER_REQUESTED, tied=False)


def _wipe_embeddings(search: MemorySearch, slots: list[int]) -> None:
    for slot in slots:
        search.store.delete_embedding(slot)
    search.store.bump_index_version()


def _wipe_index(search: MemorySearch, slots: list[int]) -> None:
    for slot in slots:
        search.index.remove(slot)
    search._save_index()


def _wipe_turns(store: SqliteMemoryStore, ids: list[str], now: int) -> None:
    for turn_id in ids:
        store.erase_turn(turn_id, ErasedReason.USER, now)


def _wipe_claims(store: SqliteMemoryStore, ids: list[str], now: int) -> None:
    for claim_id in ids:
        store.forget_claim(claim_id, now)


def _wipe_activities(store: SqliteMemoryStore, ids: list[str], items: list[str], now: int) -> None:
    for activity_id in ids:
        store.forget_activity(activity_id, now)
    for item_id in items:
        sqlite_store.delete_activity_item(store.connection, item_id)


def _wipe_candidates(store: SqliteMemoryStore, ids: list[str]) -> None:
    for candidate_id in ids:
        sqlite_store.blank_candidate(store.connection, candidate_id)


def _wipe_limits(store: SqliteMemoryStore, memory_ids: list[str], texts: list[str], now: int) -> None:
    limits.erased(store, memory_ids, texts, now)


def _wipe_questions(store: SqliteMemoryStore, memory_ids: list[str], turn_ids: list[str]) -> None:
    for memory_id in memory_ids:
        store.forget_open_questions(memory_id)
    for turn_id in turn_ids:
        sqlite_store.blank_turn_questions(store.connection, turn_id)


WIPES: dict[str, Callable] = {
    "memories": _wipe_memories, "embeddings": _wipe_embeddings, "index": _wipe_index, "turns": _wipe_turns,
    "claims": _wipe_claims, "activities": _wipe_activities, "candidates": _wipe_candidates,
    "questions": _wipe_questions, "limits": _wipe_limits,
}


# --- the control -------------------------------------------------------------------------------------------------------


class Forgetting:
    """`after_step` is only for tests: it is called after each committed step, and a test that raises there stands in
    for a stop."""

    def __init__(self, search: MemorySearch, clock: Callable[[], int] | None = None,
                 after_step: Callable[[str], None] | None = None) -> None:
        self.search = search
        self.store = search.store
        self._clock = clock or (lambda: int(time.time() * 1000))
        self._after = after_step or (lambda _name: None)

    # --- asking -------------------------------------------------------------------------------------------------------

    def start(self, node: Node, actor: Actor) -> Preview:
        self._human(actor)
        node = (node[0], node[1])
        with self.store.transaction():
            if node not in set(_live_nodes(self.store)):
                raise UnknownTarget("There is nothing like that to forget")
            for request in sqlite_store.forget_open_requests(self.store.connection):
                if (request["target_kind"], request["target_id"]) == node:
                    return self.preview(request["request_id"])
            request_id = f"fg_{secrets.token_hex(8)}"
            words = _hashes(self.store.deletion_salt(), sqlite_store.item_texts(self.store.connection, *node))
            sqlite_store.forget_add_request(self.store.connection, request_id, *node, json.dumps(sorted(words)),
                                            self._clock())
            self.store.add_audit(AuditRow(None, "forget_requested", actor, request_id, self._clock()))
        return self.preview(request_id)

    def preview(self, request_id: str) -> Preview:
        request = self._open(request_id)
        found = _walk(self.store, request)
        return Preview(**{**found.__dict__, "related": self._related(found)})

    def waiting(self) -> list[Preview]:
        return [self.preview(r["request_id"]) for r in sqlite_store.forget_open_requests(self.store.connection)]

    def _related(self, found: Preview) -> frozenset[Node]:
        """Memories close in meaning to the target, with no link to it."""
        record = self.store.get(found.target[1]) if found.target[0] == "memory" else None
        if record is None or record.status is Status.DELETED:
            return frozenset()
        mine = self.store.get_embeddings([record.slot_id]).get(record.slot_id)
        if mine is None:
            return frozenset()
        vectors = dict(self.store.iter_embeddings())
        known = found.erase | found.mentions | found.stays
        items = sqlite_store.forget_items(self.store.connection, found.request_id)
        known |= {node for node, choice in items.items() if choice in ("kept", "copy")}  # already decided
        out = set()
        for other in self.store.iter_records():
            vector = vectors.get(other.slot_id)
            node = ("memory", other.memory_id)
            if (other.status is Status.DELETED or node in known or vector is None or node == found.target):
                continue
            size = float(np.linalg.norm(mine) * np.linalg.norm(vector))
            if size and float(np.dot(mine, vector)) / size >= RELATED_AT:
                out.add(node)
        return frozenset(out)

    # --- choosing -----------------------------------------------------------------------------------------------------

    def keep(self, request_id: str, node: Node, actor: Actor) -> Preview:
        """Keep something that rested only on the erased source: it gets a new memory, marked as the person's choice,
        for support of its own."""
        self._human(actor)
        node = (node[0], node[1])
        found = self.preview(request_id)
        if node not in found.erase or node == found.target:
            raise RuleViolation("Only an item listed to be erased, other than the one you picked, can be kept")
        words = " ".join(sqlite_store.item_texts(self.store.connection, *node)[:1]).strip()
        if not words:
            raise RuleViolation("That item has no words to keep")
        with self.store.transaction():
            copy = self.search.add_memory(words + KEPT_MARK, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
            lineage.record(self.store, node, [[("memory", copy.memory_id)]], method="said", maker="forget-keep",
                           maker_version="1", at=self._clock())
            sqlite_store.forget_set_item(self.store.connection, request_id, "memory", copy.memory_id, "copy")
            sqlite_store.forget_set_item(self.store.connection, request_id, *node, "kept")
        return self.preview(request_id)

    def erase(self, request_id: str, node: Node, actor: Actor) -> Preview:
        self._human(actor)
        node = (node[0], node[1])
        if node not in self.preview(request_id).mentions:
            raise RuleViolation("That item is not waiting for your decision")
        with self.store.transaction():
            sqlite_store.forget_set_item(self.store.connection, request_id, *node, "chosen")
        return self.preview(request_id)

    def rewrite(self, request_id: str, node: Node, new_words: str, actor: Actor) -> Preview:
        self._human(actor)
        node = (node[0], node[1])
        request = self._open(request_id)
        if node[0] != "memory" or node not in self.preview(request_id).mentions:
            raise RuleViolation("Only a memory waiting for your decision can be rewritten")
        if set(json.loads(request["fingerprints"])) & _hashes(self.store.deletion_salt(), [new_words]):
            raise RuleViolation("The new wording still mentions what you asked to forget")
        with self.store.transaction():
            self.search.update_content(node[1], new_words.strip(), Actor.HUMAN, "reworded while forgetting")
            self.store.purge_versions(node[1])
            sqlite_store.forget_set_item(self.store.connection, request_id, *node, "rewritten")
        if self.store.path is not None:
            migrations.reconcile_backups(self.store.path)
        return self.preview(request_id)

    def cancel(self, request_id: str, actor: Actor) -> None:
        """Stop holding what the request held (D-110). Nothing is erased or restored: what an earlier confirmation
        erased stays erased, and an erasure a stop left half done is still finished."""
        self._human(actor)
        with self.store.transaction():
            self._open(request_id)
            sqlite_store.forget_update_request(self.store.connection, request_id, self._clock(), done=True)
            self.store.add_audit(AuditRow(None, "forget_cancelled", actor, request_id, self._clock()))

    # --- erasing ------------------------------------------------------------------------------------------------------

    def confirm(self, request_id: str, stamp: str, actor: Actor) -> Outcome:
        self._human(actor)
        with self.store.transaction():
            found = self.preview(request_id)
            if found.stamp != stamp:
                return Outcome(True, preview=found)
            journal_id, slots = self._erase_from_database(found, actor)
        self._after("database")
        return self._finish(journal_id, slots)

    def _erase_from_database(self, found: Preview, actor: Actor) -> tuple[int, list[int]]:
        """Everything in the database, in one transaction: all of it or none."""
        store, db, now = self.store, self.store.connection, self._clock()
        by_kind = {kind: sorted(i for k, i in found.erase if k == kind) for kind in lineage.DERIVED}
        memory_ids, turns = by_kind["memory"], sorted(found.messages)
        records = [store.get(i) for i in memory_ids]
        slots = [r.slot_id for r in records if r is not None]
        items = [i for i in by_kind["activity_item"]
                 if sqlite_store.item_activity(db, i) not in by_kind["activity"]]
        texts = [t for node in found.erase for t in sqlite_store.item_texts(db, *node)]
        texts += [sqlite_store.turn_text(db, i) for i in turns]
        salt = store.deletion_salt()
        journal_id = sqlite_store.forget_add_journal(
            db, found.request_id, json.dumps(memory_ids), json.dumps(by_kind["claim"]), "[]", now)

        WIPES["limits"](store, memory_ids, texts, now)  # first: it reads the words that are about to go
        WIPES["candidates"](store, by_kind["candidate"])
        WIPES["questions"](store, memory_ids, turns)
        WIPES["claims"](store, by_kind["claim"], now)
        WIPES["activities"](store, by_kind["activity"], items, now)
        WIPES["turns"](store, turns, now)
        WIPES["embeddings"](self.search, slots)
        WIPES["memories"](self.search, memory_ids, actor)
        store.restore_untied(now)
        store.recount_support(now)

        from eq_memory.delete import fingerprints, not_shared_with

        wanted = not_shared_with(set(fingerprints(texts, salt)), sqlite_store.kept_words(db), salt)
        sqlite_store.forget_journal_prints(db, journal_id, json.dumps(sorted(wanted)))
        for node in found.erase:
            sqlite_store.forget_set_item(db, found.request_id, *node, "erased")
        for node in found.mentions:
            sqlite_store.forget_set_item(db, found.request_id, *node, "mention")
        sqlite_store.forget_update_request(db, found.request_id, now, confirmed=True)
        store.add_audit(AuditRow(None, "forget_confirmed", actor, found.request_id, now))
        return journal_id, slots

    def recover(self) -> list[int]:
        """Finish every confirmed erasure a stop left half done."""
        done = []
        for journal_id in sqlite_store.forget_open_journals(self.store.connection):
            memory_ids = json.loads(sqlite_store.forget_journal(self.store.connection, journal_id)["memory_ids"])
            records = [self.store.get(i) for i in memory_ids]
            self._finish(journal_id, [r.slot_id for r in records if r is not None])
            done.append(journal_id)
        return done

    def _finish(self, journal_id: int, slots: list[int]) -> Outcome:
        """The files outside the transaction. Each step is safe to repeat."""
        WIPES["index"](self.search, slots)
        self._after("vector_index")
        if self.store.path is not None:
            migrations.reconcile_backups(self.store.path)
        self._after("backups")
        journal = sqlite_store.forget_journal(self.store.connection, journal_id)
        request_id = journal["request_id"]
        found = self._sweep(json.loads(journal["memory_ids"]), json.loads(journal["claim_ids"]),
                            set(json.loads(journal["fingerprints"])))
        state = "needs_review" if found else "done"
        with self.store.transaction():
            sqlite_store.forget_finish_journal(self.store.connection, journal_id, state, ", ".join(found),
                                               self._clock())
            left = _walk(self.store, sqlite_store.forget_request(self.store.connection, request_id))
            if not left.erase and not left.mentions:
                sqlite_store.forget_update_request(self.store.connection, request_id, self._clock(), done=True)
        self._after("sweep")
        return Outcome(False, journal_id=journal_id, state=state,
                       statement=self._statement(request_id, json.loads(journal["memory_ids"]), found, left))

    def _sweep(self, memory_ids: list[str], claim_ids: list[str], wanted: set[str]) -> list[str]:
        """The same two looks as a single deletion: the database rows, and the files' bytes."""
        from eq_memory.delete import Deletion, matches_in

        looker = Deletion(self.search)
        found: dict[str, None] = {}
        for name, file in looker._database_files():
            try:
                if migrations.holds_deleted(file, memory_ids, claim_ids):
                    found[name] = None
            except FileNotFoundError:
                continue
            except (sqlite3.Error, ValueError, OSError):
                found[f"{name} (cannot be read)"] = None
        if wanted:
            salt = self.store.deletion_salt()
            for name, file in looker._locations():
                try:
                    data = file.read_bytes()
                except FileNotFoundError:
                    continue
                except OSError:
                    found[f"{name} (cannot be read)"] = None
                    continue
                if matches_in(data, salt, wanted):
                    found[name] = None
        return list(found)

    def _statement(self, request_id: str, memory_ids: list[str], found: list[str], left: Preview) -> str:
        if found:
            lines = [f"It is not confirmed removed everywhere; please check: {', '.join(found)}."]
        else:
            lines = [("What you asked to forget was removed from the database, the search index and the backups this "
                      "program manages.")]
        if left.mentions:
            many = len(left.mentions) != 1
            lines.append(f"{len(left.mentions)} {'items that mention it are' if many else 'item that mentions it is'} "
                         "still held, waiting for your decision.")
        if any(choice == "copy" for choice in sqlite_store.forget_items(self.store.connection, request_id).values()):
            lines.append("What you chose to keep is saved as a new memory, so its words are still there.")
        copies = sorted({p for i in memory_ids for p in exports_containing(self.store.path, i)})
        if copies:
            lines.append("You exported it before; these files are yours and were not changed: "
                         + ", ".join(copies) + ".")
        lines.append("Only what was recorded as built from it is covered: the same fact said elsewhere with no link "
                     "may remain. It does not reach Time Machine or other backups, exported files, your own copies, "
                     "a trained model, or what the disk may still hold.")
        return " ".join(lines)

    # --- helpers ------------------------------------------------------------------------------------------------------

    def _open(self, request_id: str) -> sqlite3.Row:
        request = sqlite_store.forget_request(self.store.connection, request_id)
        if request is None or request["state"] != "open":
            raise UnknownTarget("There is no such request waiting")
        return request

    @staticmethod
    def _human(actor: Actor) -> None:
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can ask to forget or confirm it")
