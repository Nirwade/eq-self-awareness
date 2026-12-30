"""Limits on how memories are used (design 31, task T-S3-09).

A limit is a standing rule on a subject: what may not be done with anything about it (`raise` it in conversation, use it
for `advice`, use it for `training`). It is checked when memory is read, so it also covers items made later, and an item
built on a limited one is limited too. Code does the filtering, before anything reaches a model. When the match is
uncertain, the item is treated as limited.
"""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from eq_memory import lineage, migrations, sqlite_store
from eq_memory.model import Actor, AuditRow, NotFound, RuleViolation, Status

if TYPE_CHECKING:
    from eq_memory.retrieval import MemorySearch
    from eq_memory.sqlite_store import SqliteMemoryStore

Node = tuple[str, str]
Reason = tuple[str, str | None]  # a use that is blocked, and the rule that blocks it (None: a flag or an item limit)

USES = ("raise", "advice", "training")
MATCH_AT = 0.48  # experiments/memory/limit_match: is this item about the subject?
ASKED_AT = 0.55  # the same report: is this direct question asking for this memory?
_WORD = re.compile(r"\w+")
# Only words that carry no subject. Kept short on purpose: matching too much is the safe side.
_FUNCTION_WORDS = frozenset("""
    a about after all also am an and any are around as at be because been before being but by can could did do does
    for from get got had has have he her here him his how i if in into is it its just like may me might more most much
    must my no not now of off on once one only or other our out over own really she should so some such than that the
    their them then there these they thing things this those to too up us very was way we were what when where which
    while who why will with would yes you your anything something
""".split())  # noqa: SIM905  reads better as text
_QUESTION = re.compile(
    r"^(where('s)?|what('s)?|when('s)?|who('s|m)?|which|how (long|many|often|much)|do i|did i|am i|is my|was my|have i)\b")
_ADVICE = re.compile(
    r"\b(should|shall|could|would|can|might|suggest\w*|recommend\w*|advice|advise|help\w*|ideas?|tips?|best|better|next|"
    r"plans?|options?|do about|how do i|"
    # asking for a view or a decision, not a fact
    r"think|thoughts?|opinion|worth|mistake|right|wrong|good|bad|ok|okay|or|pros|cons|stay|leave|quit|move|why|"
    r"feel\w*|treat\w*|worry|worried)\b")


@dataclass(frozen=True)
class Limit:
    limit_id: str
    subject: str
    uses: frozenset[str]
    source_memory: str | None
    created_at: int


def words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _FUNCTION_WORDS}


def is_direct_question(text: str) -> bool:
    """One sentence that plainly asks for a fact. Anything unclear is not one."""
    said = " ".join(text.replace("\u2019", "'").lower().split())
    if len([part for part in re.split(r"[.!?;]+", said) if part.strip()]) != 1:
        return False
    return _QUESTION.match(said) is not None and _ADVICE.search(said) is None


def _close(a: np.ndarray, b: np.ndarray) -> float:
    size = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b)) / size if size else 0.0


def _rules(store: SqliteMemoryStore) -> list[tuple[Limit, set[str], np.ndarray]]:
    return [(Limit(r["limit_id"], r["subject"], frozenset(r["uses"].split()), r["source_memory"], r["created_at"]),
             words(r["subject"]), np.frombuffer(r["vector"], dtype=np.float32))
            for r in sqlite_store.limit_rows(store.connection)]


class Checker:
    """What is limited right now. Built once for a read, then asked about many items."""

    def __init__(self, store: SqliteMemoryStore, embed: Callable | None = None) -> None:
        self.store = store
        self._embed = embed
        self.rules = _rules(store)
        self.items = sqlite_store.limit_items(store.connection)
        self._support = lineage.support(store)
        self._direct: dict[Node, set[Reason]] = {}

    def direct(self, node: Node) -> set[Reason]:
        """What limits this item itself, leaving aside what it was built on."""
        if node not in self._direct:
            self._direct[node] = self._look(node)
        return self._direct[node]

    def _look(self, node: Node) -> set[Reason]:
        kind, ident = node
        found: set[Reason] = set()
        vector = None
        if kind == "memory":
            record = self.store.get(ident)
            if record is None:
                return found
            if record.restricted:
                found |= {(use, None) for use in USES}
            if record.dont_raise and record.status is not Status.ARCHIVED:
                found.add(("raise", None))
            found |= {(use, None) for use in self.items.get(ident, ())}
            text = record.content
            if self.rules and text:
                vector = self.store.get_embeddings([record.slot_id]).get(record.slot_id)
        else:
            db = self.store.connection
            text = (sqlite_store.turn_text(db, ident) or "") if kind == "turn" else " ".join(
                sqlite_store.item_texts(db, kind, ident))
            if self.rules and text and self._embed is not None:
                vector = self._embed([text])[0]
        said = words(text)
        for rule, subject, mine in self.rules:
            if ((kind == "memory" and rule.source_memory == ident) or said & subject
                    or (vector is not None and _close(mine, vector) >= MATCH_AT)):
                found |= {(use, rule.limit_id) for use in rule.uses}
        return found

    def reasons(self, node: Node) -> set[Reason]:
        """Its own limits and those of everything it was built on: any limited input limits the item."""
        found, seen, waiting = set(), {node}, [node]
        while waiting:
            current = waiting.pop()
            found |= self.direct(current)
            for inputs in self._support.get(current, {}).values():
                for source in inputs - seen:
                    seen.add(source)
                    waiting.append(source)
        return found

    def allows(self, memory_id: str, purpose, query: str, closeness: float) -> bool:
        """Whether search may return this memory for `purpose` (see `MemorySearch.search`)."""
        if purpose == "view":
            return True
        found = self.reasons(("memory", memory_id))
        if purpose is None:
            return not found
        if purpose != "chat":
            return not {use for use, _ in found} & purpose
        if any(use == "raise" for use, _ in found):
            return False
        advice = [rule_id for use, rule_id in found if use == "advice"]
        if not advice:
            return True
        if not is_direct_question(query):
            return False
        if closeness >= ASKED_AT:
            return True
        asked = words(query)
        subjects = {rule.limit_id: subject for rule, subject, _ in self.rules}
        return all(rule_id is not None and asked & subjects[rule_id] for rule_id in advice)


def checked_purpose(purpose):
    if purpose is None or purpose in ("view", "chat"):
        return purpose
    if not isinstance(purpose, str) and isinstance(purpose, Iterable):
        uses = frozenset(purpose)
        if uses and uses <= set(USES):
            return uses
    raise RuleViolation("Unknown purpose")


def erased(store: SqliteMemoryStore, memory_ids: Iterable[str], texts: Sequence[str] = (), now: int | None = None) -> None:
    """Call inside the deleting transaction, before the words go. A rule that would keep erased words is removed, and
    what it applied to stays limited by id, so erasing one thing never unlimits another."""
    rules = _rules(store)
    if not rules:
        return
    going = set(memory_ids)
    db = store.connection
    gone = words(" ".join([*texts, *(t for i in going for t in sqlite_store.item_texts(db, "memory", i))]))
    records = [r for r in store.iter_records() if r.status is not Status.DELETED]
    live = [words(r.content) for r in records if r.memory_id not in going]
    doomed = {rule.limit_id: rule for rule, subject, _ in rules
              if rule.source_memory in going
              or (rule.source_memory is None and subject <= gone and not any(subject & other for other in live))}
    if not doomed:
        return
    checker = Checker(store)
    keep: dict[str, set[str]] = {}
    for record in records:
        for use, rule_id in checker.reasons(("memory", record.memory_id)):
            if rule_id in doomed:
                keep.setdefault(record.memory_id, set()).add(use)
    now = int(time.time() * 1000) if now is None else now
    for memory_id, uses in keep.items():
        sqlite_store.add_limit_item(db, memory_id, uses, now)
    for limit_id in doomed:
        sqlite_store.delete_limit(db, limit_id)


class Limits:
    """The Limit control. Only the person sets or removes a limit."""

    def __init__(self, search: MemorySearch) -> None:
        self.search = search
        self.store = search.store

    def add(self, subject: str, uses: Iterable[str], actor: Actor, memory_id: str | None = None) -> Limit:
        self._human(actor)
        if isinstance(uses, str):
            raise RuleViolation("Give the uses as a list")
        uses = frozenset(uses)
        if not uses or not uses <= set(USES):
            raise RuleViolation("Pick what EQ may not do: " + ", ".join(USES))
        subject = subject.strip()
        now = self.search.memory._clock()
        with self.store.transaction():
            if memory_id is not None:
                record = self.store.get(memory_id)
                if record is None or record.status is Status.DELETED:
                    raise NotFound(memory_id)
                subject = subject or record.content
            if not words(subject):
                raise RuleViolation("Say what the limit is about")
            vector = np.asarray(self.search.embedder.embed_documents([subject])[0], dtype=np.float32)
            limit = Limit(f"lm_{secrets.token_hex(8)}", subject, uses, memory_id, now)
            sqlite_store.add_limit(self.store.connection, limit.limit_id, subject, vector.tobytes(),
                                   " ".join(sorted(uses)), memory_id, now)
            self.store.add_audit(AuditRow(None, "limit_added", actor, limit.limit_id, now))
        return limit

    def remove(self, limit_id: str, actor: Actor) -> None:
        self._human(actor)
        with self.store.transaction():
            if not sqlite_store.delete_limit(self.store.connection, limit_id):
                raise NotFound(limit_id)
            self.store.add_audit(AuditRow(None, "limit_removed", actor, limit_id, self.search.memory._clock()))
        if self.store.path is not None:
            migrations.reconcile_backups(self.store.path)

    def remove_item(self, memory_id: str, actor: Actor) -> None:
        self._human(actor)
        with self.store.transaction():
            if not sqlite_store.delete_limit_item(self.store.connection, memory_id):
                raise NotFound(memory_id)
            self.store.add_audit(AuditRow(None, "limit_removed", actor, memory_id, self.search.memory._clock()))
        if self.store.path is not None:
            migrations.reconcile_backups(self.store.path)

    def list(self) -> list[Limit]:
        return [rule for rule, _, _ in _rules(self.store)]

    def items(self) -> list[tuple[str, frozenset[str]]]:
        """Live memories that keep a limit by id, after the rule or the mark that set it went."""
        found = []
        for memory_id, uses in sqlite_store.limit_items(self.store.connection).items():
            record = self.store.get(memory_id)
            if record is not None and record.status is not Status.DELETED:
                found.append((memory_id, frozenset(uses)))
        return found

    def covers(self, limit_id: str) -> list[str]:
        if limit_id not in {rule.limit_id for rule in self.list()}:
            raise NotFound(limit_id)
        checker = self._checker()
        return [r.memory_id for r in self.store.iter_records() if r.status is not Status.DELETED
                and limit_id in {rule_id for _, rule_id in checker.reasons(("memory", r.memory_id))}]

    def blocked(self, node: Node) -> frozenset[str]:
        return frozenset(use for use, _ in self._checker().reasons((node[0], node[1])))

    def _checker(self) -> Checker:
        return Checker(self.store, self.search.embedder.embed_documents)

    @staticmethod
    def _human(actor: Actor) -> None:
        if actor is not Actor.HUMAN:
            raise RuleViolation("Only the person can set or remove a limit")
