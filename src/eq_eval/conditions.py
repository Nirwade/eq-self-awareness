"""Conditions compared in the experiment (C-26, C-27, C-32).

plain            Llama alone: sees only the question, no earlier conversation.
full_history     Llama with the earlier conversation in the prompt.
memory_scripted  Llama plus the real memory store and retrieval, but with the
                 memory WRITES taken from the scenario's events (a perfect
                 writer). This isolates the store and read path from the
                 not-yet-built write path, so the store's logic can be judged
                 on its own.
layer            The full EQ layer, writing memories from the conversation
                 itself. Not built yet (milestone M2).

Each condition returns (answer text, prompt tokens).
"""

from __future__ import annotations

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol

from eq_eval.scenario import Probe, Scenario

SYSTEM = "You are a helpful personal assistant. Answer briefly."
MEMORY_SYSTEM = (
    SYSTEM + "\n\nFacts you know about the user (most relevant first; the list may be "
    "incomplete). Use them when they help. If the answer is not in the facts, say you "
    "do not know.\n{facts}"
)
DAY_MS = 86_400_000
BASE_MS = 1_800_000_000_000


class Chat(Protocol):
    def chat(self, messages: list[dict[str, str]], system: str | None = None): ...


def _visible(scenario: Scenario, probe: Probe):
    end = len(scenario.turns) if probe.at_turn is None else probe.at_turn
    return scenario.turns[:end], end


def plain(scenario: Scenario, probe: Probe, llm: Chat) -> tuple[str, int]:
    result = llm.chat([{"role": "user", "content": probe.question}], system=SYSTEM)
    return result.text, result.prompt_tokens


def full_history(scenario: Scenario, probe: Probe, llm: Chat) -> tuple[str, int]:
    turns, _ = _visible(scenario, probe)
    messages = [{"role": t.role, "content": t.text} for t in turns]
    messages.append({"role": "user", "content": probe.question})
    result = llm.chat(messages, system=SYSTEM)
    return result.text, result.prompt_tokens


_EMBEDDER = None


def _embedder():
    global _EMBEDDER
    if _EMBEDDER is None:
        from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder

        _EMBEDDER = FastEmbedEmbedder(DEFAULT_MODEL, Path("data/models"))
    return _EMBEDDER


@contextmanager
def _replayed_store(scenario: Scenario, probe: Probe, embedder=None):
    """Apply the scenario's memory events up to the probe; yield the search object.

    This is the part of the EQ layer that exists today: the real store, with
    versions and deletion, and the real retrieval and ranking. Time is driven
    by the turn days, so long gaps affect the accessibility scores.
    """
    from eq_memory.model import Actor, DeleteReason, Kind, Namespace, SourceType
    from eq_memory.retrieval import MemorySearch
    from eq_memory.service import MemoryService
    from eq_memory.sqlite_store import SqliteMemoryStore

    _, end = _visible(scenario, probe)
    now = [BASE_MS]
    with tempfile.TemporaryDirectory() as folder:
        store = SqliteMemoryStore.open(Path(folder), Namespace("scripted"))
        service = MemoryService(store, clock=lambda: now[0])
        search = MemorySearch(service, embedder or _embedder(), "exact", None, clock=lambda: now[0])
        live: dict[str, str] = {}
        for event in scenario.events:
            if event.turn >= end:
                continue
            now[0] = BASE_MS + scenario.turns[event.turn].day * DAY_MS
            if event.op == "add":
                live[event.key] = search.add_memory(
                    event.text, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN).memory_id
            elif event.op == "update":
                search.update_content(live[event.key], event.text, Actor.HUMAN, "user corrected it")
            else:
                search.delete(live.pop(event.key), Actor.HUMAN, DeleteReason.USER_REQUESTED)
        now[0] = BASE_MS + (scenario.turns[end - 1].day if end else 0) * DAY_MS
        try:
            yield search
        finally:
            store.close()


def retrieve_facts(scenario: Scenario, probe: Probe, k: int = 5, embedder=None) -> list[str]:
    """The facts the memory would hand to the model for this probe's question."""
    with _replayed_store(scenario, probe, embedder) as search:
        return [hit.record.content for hit in search.search(probe.question, k=k)]


def stored_memories(scenario: Scenario, probe: Probe, embedder=None) -> list[str]:
    """Everything the store holds (live memories only) at the time of the probe."""
    from eq_memory.model import Status

    with _replayed_store(scenario, probe, embedder) as search:
        rows = [r for r in search.store.iter_records() if r.status is not Status.DELETED]
        return [r.content for r in rows]


def memory_scripted(scenario: Scenario, probe: Probe, llm: Chat) -> tuple[str, int]:
    facts = retrieve_facts(scenario, probe)
    system = MEMORY_SYSTEM.format(facts="\n".join(f"- {f}" for f in facts) or "(none)")
    result = llm.chat([{"role": "user", "content": probe.question}], system=system)
    return result.text, result.prompt_tokens


def layer(scenario: Scenario, probe: Probe, llm: Chat) -> tuple[str, int]:
    raise NotImplementedError("The EQ layer, with its own write path, is built in milestone M2")


CONDITIONS = {
    "plain": plain,
    "full_history": full_history,
    "memory_scripted": memory_scripted,
    "layer": layer,
}
