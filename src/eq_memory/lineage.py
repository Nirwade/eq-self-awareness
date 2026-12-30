"""Which thing was built from which (design 27 section 5, task T-S2-15).

A node is `(kind, id)`. The walks read the view `lineage` (the older link tables plus `lineage_links`). Nothing here
holds a word of anyone's text, and nothing here changes or deletes a link.

The registry at the bottom says, for every table column and data file, whether it holds content. A new table, column
or file that is not listed fails the scan in the tests, so deletion cannot silently miss it.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from eq_memory import sqlite_store
from eq_memory.model import RuleViolation

if TYPE_CHECKING:
    from eq_memory.sqlite_store import SqliteMemoryStore

Node = tuple[str, str]

METHODS = frozenset({"said", "observed", "inferred", "merged", "corrected", "copied"})
# Every kind of item EQ derives: its table, id column, and which rows are live.
DERIVED = {
    "memory": ("memories", "memory_id", "status <> 'deleted'"),
    "claim": ("person_claims", "claim_id", "forgotten_at IS NULL"),
    "candidate": ("claim_candidates", "candidate_id", "status <> 'forgotten'"),
    "activity": ("activities", "activity_id", "forgotten_at IS NULL"),
    "activity_item": ("activity_items", "item_id", "1"),
}
_KINDS = frozenset({"turn", *DERIVED})
_ID = re.compile(r"[A-Za-z0-9._:-]+")


def _checked(node: Node) -> Node:
    kind, ident = node
    if kind not in _KINDS or not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise RuleViolation("A lineage link names a known kind and an id, never words")
    return kind, ident


# --- writing ----------------------------------------------------------------------------------------------------------


def record(store: SqliteMemoryStore, output: Node, groups: Sequence[Sequence[Node]], *, method: str, maker: str,
           maker_version: str, at: int, contradicting: Sequence[Node] = ()) -> list[str]:
    """The one writer of `lineage_links`. Each inner sequence of `groups` is one new support group. Joins the
    caller's transaction, so an item and its links are written together or not at all. Returns the new group ids."""
    if method not in METHODS:
        raise RuleViolation("Unknown lineage method")
    output = _checked(output)
    rows, made = [], []
    for group in groups:
        group_id = f"g:{secrets.token_hex(8)}"
        made.append(group_id)
        rows += [(*output, *_checked(node), group_id, method, maker, maker_version, at) for node in group]
    rows += [(*output, *_checked(node), None, method, maker, maker_version, at) for node in contradicting]
    with store.transaction():
        sqlite_store.insert_lineage(store.connection, rows)
    return made


def mark_unknown(store: SqliteMemoryStore, node: Node, at: int) -> None:
    """Say that no source can be named for this item. Joins the caller's transaction."""
    kind, ident = _checked(node)
    with store.transaction():
        sqlite_store.insert_lineage_mark(store.connection, kind, ident, at)


def sources(store: SqliteMemoryStore, turn_id: str | None = None, memory_id: str | None = None) -> list[Node]:
    """The message and memory named, keeping only those that exist: a link never points at nothing."""
    found: list[Node] = []
    if turn_id is not None and store.get_turn(turn_id) is not None:
        found.append(("turn", turn_id))
    if memory_id is not None and store.get(memory_id) is not None:
        found.append(("memory", memory_id))
    return found


def linked(store: SqliteMemoryStore, output: Node, source: Node) -> bool:
    """Whether `source` already directly supports `output`."""
    return any(source in inputs for inputs in support(store).get(output, {}).values())


# --- walking ----------------------------------------------------------------------------------------------------------


def support(store: SqliteMemoryStore) -> dict[Node, dict[str, set[Node]]]:
    """Every supported node with its groups of inputs."""
    found: dict[Node, dict[str, set[Node]]] = {}
    for out_kind, out_id, in_kind, in_id, group in sqlite_store.lineage_support(store.connection):
        found.setdefault((out_kind, out_id), {}).setdefault(group, set()).add((in_kind, in_id))
    return found


def _reach(edges: dict[Node, set[Node]], start: Node) -> set[Node]:
    seen: set[Node] = set()
    waiting = [start]
    while waiting:
        for node in edges.get(waiting.pop(), ()):
            if node not in seen:
                seen.add(node)
                waiting.append(node)
    seen.discard(start)
    return seen


def descendants(store: SqliteMemoryStore, node: Node) -> set[Node]:
    """What was built on this, at any depth."""
    edges: dict[Node, set[Node]] = {}
    for output, groups in support(store).items():
        for inputs in groups.values():
            for source in inputs:
                edges.setdefault(source, set()).add(output)
    return _reach(edges, tuple(node))


def ancestors(store: SqliteMemoryStore, node: Node) -> set[Node]:
    """What this was built on, at any depth."""
    edges = {output: set().union(*groups.values()) for output, groups in support(store).items()}
    return _reach(edges, tuple(node))


def fallen(store: SqliteMemoryStore, erased_nodes: Iterable[Node]) -> set[Node]:
    """What would have no support left without these: every one of its groups has an erased or fallen input.
    An item with no support group never falls."""
    supported = support(store)
    erased = {tuple(node) for node in erased_nodes}
    gone = set(erased)
    changed = True
    while changed:
        changed = False
        for output, groups in supported.items():
            if output not in gone and all(inputs & gone for inputs in groups.values()):
                gone.add(output)
                changed = True
    return gone - erased


def origin_unknown(store: SqliteMemoryStore) -> set[Node]:
    """Items marked "origin unknown" that still have no support link."""
    return sqlite_store.lineage_marks(store.connection) - set(support(store))


def unlinked(store: SqliteMemoryStore) -> set[Node]:
    """Live derived items with no support link and no mark. Anything here was written around this module."""
    live = {(kind, ident)
            for kind, (table, column, condition) in DERIVED.items()
            for ident in sqlite_store.live_ids(store.connection, table, column, condition)}
    return live - set(support(store)) - sqlite_store.lineage_marks(store.connection)


# --- the registry: what holds content ---------------------------------------------------------------------------------

_LINEAGE_COLUMNS = "output_kind output_id input_kind input_id group_id method maker maker_version at"
_MEMORY_COLUMNS = ("slot_id memory_id namespace kind source_type created_at importance importance_by protected "
                   "dont_raise restricted emotional_label lifetime expires_at status confidence_band support_count "
                   "contradict_count accessibility version schema_version updated_at deleted_at start_time")
# table -> (columns that hold content, columns that hold none). Content means words, or anything made from words
# (vectors and fingerprints of text), or a path or setting text the person chose.
_COLUMNS_REGISTERED = {
    "activities": ("name project stopped_at", "activity_id status created_at updated_at forgotten_at"),
    "activity_checks": ("findings", "check_id activity_id at verdict"),
    "activity_items": ("text", "item_id activity_id state updated_at"),
    "activity_mentions": ("reading", "mention_id activity_id status_after at turn_id memory_id"),
    "activity_projects": ("folder github rule", "activity_id linked_at"),
    "audit_log": ("", "audit_id memory_id action actor reason at prev_hash row_hash"),
    "claim_candidate_evidence": ("", "evidence_id candidate_id source_type at turn_id memory_id"),
    "claim_candidates": ("key value context", "candidate_id status created_at updated_at asked_at claim_id"),
    "claim_evidence": ("", "evidence_id claim_id source_type polarity weight day at counted turn_id memory_id"),
    "claim_pattern_questions": ("", "question_id claim_id asked_at declined_at"),
    "claim_history": ("", "history_id claim_id event at layer alpha beta replaced_by"),
    "deletion_journal": ("fingerprints", ("journal_id memory_id reason state step forgot_claims sweep started_at "
                                          "updated_at")),
    "embeddings": ("vector", "slot_id model_name model_version dim"),
    "evidence_links": ("", "belief_id evidence_id role evidence_kind strength active added_at"),
    "forget_items": ("", "request_id kind id choice"),
    "forget_journals": ("fingerprints", "journal_id request_id memory_ids claim_ids state sweep started_at updated_at"),
    "forget_requests": ("fingerprints", "request_id target_kind target_id state confirmed started_at updated_at"),
    "idempotency": ("key fingerprint", "action memory_id at"),
    "label_history": ("", "memory_id label at by"),
    "lineage_links": ("", f"link_id {_LINEAGE_COLUMNS}"),
    "lineage_unknown": ("", "kind id at"),
    "memories": ("content source_ref content_key", _MEMORY_COLUMNS),
    "memory_merges": ("", "row_id merge_id kind kept_id other_id group_id was_status was_dont_raise at undone_at"),
    "memory_uses": ("", "memory_id used_at how"),
    "memory_versions": ("content reason", "memory_id version changed_at changed_by"),
    "evidence_link_history": ("", "history_id belief_id evidence_id role active at"),
    "memory_statements": ("", "statement_id memory_id kind at"),
    "meta": ("", "key value"),
    "migrations_applied": ("", "number name checksum applied_at"),
    "no_longer_counts": ("", "evidence_id reason at"),
    "person_claims": ("key value context", ("claim_id transient exclusive layer status alpha beta user_confirmed "
                                            "created_at updated_at expires_at replaced_by forgotten_at ends_at")),
    "pinned_conversations": ("", "conv_id pinned_at"),
    "quarantine_embeddings": ("vector", "slot_id model_name model_version dim"),
    "quarantine_evidence_links": ("", "belief_id evidence_id role evidence_kind strength active added_at"),
    "quarantine_idempotency": ("key fingerprint", "action memory_id at"),
    "quarantine_label_history": ("", "memory_id label at by"),
    "quarantine_memory_uses": ("", "memory_id used_at how"),
    "quarantine_memory_versions": ("content reason", "memory_id version changed_at changed_by"),
    "settings": ("value", "key"),
    "use_limit_items": ("", "memory_id uses created_at"),
    "use_limits": ("subject vector", "limit_id uses source_memory created_at"),
    "turns": ("text", "turn_id conv_id role at day retention erased_at erased_reason"),
}
_FILES_REGISTERED = (  # relative to the data folder
    # Directly in it, written by the app. None holds a message; the outgoing allow list and its log hold a short
    # "purpose" the person or caller typed, so they count as content.
    (r"crisis_resources\.db(-journal)?|consent\.db(-journal)?", "no_content"),  # public numbers; yes/no records
    (r"safety_state\.json(\.bad)?|\.safety-[^/]*\.tmp|\.eq-chat\.lock", "no_content"),  # category ids, counters, ids
    (r"crisis_lookup_[A-Z]{2}\.yaml(\.sig)?|crisis_lookup_(state\.json|log\.jsonl)", "no_content"),  # public numbers
    (r"egress_allow\.json(\.tmp)?|egress_log\.jsonl", "covered"),
    # One memory area: <user>/<space>...
    (r"[^/]+/[^/.]+\.db(-journal)?", "covered"),
    (r"[^/]+/[^/.]+\.db\.restoring(-journal)?", "covered"),
    (r"[^/]+/[^/.]+\.tvim", "covered"),
    (r"[^/]+/backups/[^/.]+-v\d+-\d+\.db(-journal)?", "covered"),
    (r"[^/]+/[^/.]+\.tvim\.ver", "no_content"),  # a number
    (r"[^/]+/[^/.]+\.db\.(lock|anchor)", "no_content"),  # empty, or an audit row number and hash
    (r"[^/]+/[^/.]+\.exports\.jsonl", "no_content"),  # paths of exported files and memory ids
)


def column_status(table: str, column: str) -> str | None:
    """"covered" (holds content), "no_content", or None when the column is not registered."""
    content, other = _COLUMNS_REGISTERED.get(table, ("", ""))
    if column in content.split():
        return "covered"
    return "no_content" if column in other.split() else None


def file_status(path: str) -> str | None:
    """The same for a file, named relative to the data folder."""
    return next((status for pattern, status in _FILES_REGISTERED if re.fullmatch(pattern, path)), None)
