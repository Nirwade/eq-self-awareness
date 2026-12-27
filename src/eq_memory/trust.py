"""How far an item can be trusted (design 27 section 8a, D-106). Worked out from lineage at each call, never stored.

A real source is a chat message (also one whose text expired or was redacted) or the person's own statement about a
memory. Status says where an item comes from; whether a support link is switched on is told apart from it
(`active_support`). Nothing here changes anything, and losing a source never removes an item.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from eq_memory import sqlite_store

if TYPE_CHECKING:
    from eq_memory.sqlite_store import SqliteMemoryStore

Node = tuple[str, str]


class TrustStatus(StrEnum):
    INDEPENDENTLY_CONFIRMED = "independently_confirmed"  # two or more separate real sources
    VERIFIED = "verified"  # one real source of its own
    DERIVED = "derived"  # reaches a real source only through another item
    UNVERIFIED = "unverified"  # no path to a real source


@dataclass(frozen=True)
class Trust:
    status: TrustStatus
    active_support: bool
    words_gone: bool = False  # it survives a message whose text the person erased (D-108)


def gone(store: SqliteMemoryStore) -> set[Node]:
    """What the person removed: deleted memories. A message whose text they erased stays a source (D-108)."""
    return sqlite_store.gone_nodes(store.connection)


def status(store: SqliteMemoryStore, node: Node) -> Trust:
    return statuses(store, [node])[tuple(node)]


def statuses(store: SqliteMemoryStore, nodes: Iterable[Node]) -> dict[Node, Trust]:
    """The same for many items, reading the lineage once."""
    removed = gone(store)
    erased = sqlite_store.erased_turn_ids(store.connection)
    groups: dict[Node, dict[str, set[Node]]] = {}
    for out_kind, out_id, in_kind, in_id, group in sqlite_store.lineage_support(store.connection):
        groups.setdefault((out_kind, out_id), {}).setdefault(group, set()).add((in_kind, in_id))
    switched_off = sqlite_store.inactive_evidence_groups(store.connection)
    stated: dict[Node, set[str]] = {}
    for memory_id, kind in sqlite_store.memory_statements(store.connection):
        stated.setdefault(("memory", memory_id), set()).add(kind)

    # The real sources each item reaches. It starts from messages and statements and only grows, so items that
    # merely support each other never get one.
    sources: dict[Node, set[Node]] = {("turn", turn_id): {("turn", turn_id)}
                                      for turn_id in sqlite_store.turn_ids(store.connection)}
    for node in stated:
        sources[node] = {("statement", node[1])}
    sources = {node: found for node, found in sources.items() if node not in removed}

    def grounded(inputs: set[Node]) -> bool:
        return all(source in sources for source in inputs)

    changed = True
    while changed:
        changed = False
        for output, by_group in groups.items():
            if output in removed:
                continue
            found = set(sources.get(output, ()))
            for inputs in by_group.values():
                if grounded(inputs):
                    found.update(*(sources[source] for source in inputs))
            if found and found != sources.get(output):
                sources[output] = found
                changed = True

    result: dict[Node, Trust] = {}
    for node in map(tuple, nodes):
        live = {group: inputs for group, inputs in groups.get(node, {}).items() if grounded(inputs)}
        # A switched-off link still says where the item came from, but it is not counted as a further source.
        supports = [set().union(*(sources[source] for source in inputs))
                    for group, inputs in live.items() if group not in switched_off]
        # A statement typed in is a source of its own. An edit or a yes vouches for the item without being a second,
        # separate source.
        if "added" in stated.get(node, ()):
            supports.append({("statement", node[1])})
        separate: list[set[Node]] = []
        for found in sorted(supports, key=lambda s: (len(s), sorted(s))):
            if all(not found & other for other in separate):
                separate.append(found)
        direct = node in stated or any(all(kind == "turn" for kind, _ in inputs) for inputs in live.values())
        if node in removed or not (node in stated or live):
            result[node] = Trust(TrustStatus.UNVERIFIED, False)
            continue
        active = node in stated or any(group not in switched_off for group in live)
        messages = {ident for kind, ident in sources.get(node, ()) if kind == "turn"}
        words_gone = bool(messages) and messages <= erased
        if len(separate) >= 2:
            result[node] = Trust(TrustStatus.INDEPENDENTLY_CONFIRMED, active, words_gone)
        else:
            result[node] = Trust(TrustStatus.VERIFIED if direct else TrustStatus.DERIVED, active, words_gone)
    return result
