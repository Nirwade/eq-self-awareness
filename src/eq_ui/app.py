"""Chat logic for the local interface. No web code here, so it can be tested directly.

Everything runs on this machine: the model through Ollama, memories in a local
SQLite store. Settings arrive with every request, so switching an option takes
effect on the next message.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from eq_layer.llm import DEFAULT_MODEL, OllamaClient

DEFAULT_SYSTEM = "You are a helpful personal assistant. Answer briefly."
MEMORY_PROMPT = (
    "\n\nFacts you know about the user (most relevant first; the list may be incomplete). "
    "Use them when they help. If the answer is not in the facts, say you do not know.\n{facts}"
)


@dataclass(frozen=True)
class Settings:
    model: str = DEFAULT_MODEL
    temperature: float = 0.0
    seed: int = 0
    num_ctx: int = 8192
    num_predict: int = 300
    system_prompt: str = DEFAULT_SYSTEM
    use_history: bool = True  # send earlier turns of this chat
    history_turns: int = 0  # 0 = all turns, otherwise only the last N messages
    use_memory: bool = False  # retrieve stored memories into the prompt
    memory_k: int = 5
    show_prompt: bool = True

    @classmethod
    def from_dict(cls, raw: dict) -> Settings:
        d = cls()
        def num(name, kind, low, high):
            try:
                value = kind(raw.get(name, getattr(d, name)))
            except (TypeError, ValueError):
                return getattr(d, name)
            return min(max(value, low), high)
        return cls(
            model=str(raw.get("model") or d.model),
            temperature=num("temperature", float, 0.0, 2.0),
            seed=num("seed", int, 0, 2**31 - 1),
            num_ctx=num("num_ctx", int, 512, 131072),
            num_predict=num("num_predict", int, 1, 4096),
            system_prompt=str(raw.get("system_prompt", d.system_prompt)),
            use_history=bool(raw.get("use_history", d.use_history)),
            history_turns=num("history_turns", int, 0, 10000),
            use_memory=bool(raw.get("use_memory", d.use_memory)),
            memory_k=num("memory_k", int, 1, 20),
            show_prompt=bool(raw.get("show_prompt", d.show_prompt)),
        )


def build_messages(settings: Settings, history: list[dict], user_text: str,
                   facts: list[str]) -> tuple[str, list[dict]]:
    """The system prompt and message list that will be sent to the model."""
    system = settings.system_prompt
    if settings.use_memory:
        system += MEMORY_PROMPT.format(facts="\n".join(f"- {f}" for f in facts) or "(none)")
    earlier = [{"role": m["role"], "content": m["content"]} for m in history
               if m.get("role") in ("user", "assistant") and m.get("content")]
    if not settings.use_history:
        earlier = []
    elif settings.history_turns:
        earlier = earlier[-settings.history_turns:]
    return system, [*earlier, {"role": "user", "content": user_text}]


class ChatApp:
    def __init__(self, data_dir: Path, embedder=None, client_factory=None, model_cache: Path | None = None):
        self.data_dir = Path(data_dir)
        self._embedder = embedder
        self._model_cache = model_cache or Path("data/models")
        self._search = None
        self._client_factory = client_factory or self._ollama

    @staticmethod
    def _ollama(s: Settings):
        return OllamaClient(model=s.model, temperature=s.temperature, seed=s.seed,
                            num_predict=s.num_predict, num_ctx=s.num_ctx)

    def _memory(self):
        if self._search is None:
            from eq_memory.embedding import DEFAULT_MODEL as EMBED
            from eq_memory.embedding import FastEmbedEmbedder
            from eq_memory.model import Namespace
            from eq_memory.retrieval import MemorySearch

            embedder = self._embedder or FastEmbedEmbedder(EMBED, self._model_cache)
            self._search = MemorySearch.open(self.data_dir, Namespace("me", "chat"), embedder, "exact")
        return self._search

    # --- chat -----------------------------------------------------------------

    def chat(self, payload: dict) -> dict:
        settings = Settings.from_dict(payload.get("settings", {}))
        user_text = str(payload.get("text", "")).strip()
        if not user_text:
            raise ValueError("Empty message")
        facts: list[dict] = []
        if settings.use_memory:
            hits = self._memory().search(user_text, k=settings.memory_k)
            facts = [{"id": h.record.memory_id, "text": h.record.content, "score": round(h.score, 3)}
                     for h in hits]
        system, messages = build_messages(settings, payload.get("history", []), user_text,
                                          [f["text"] for f in facts])
        result = self._client_factory(settings).chat(messages, system=system)
        out = {
            "reply": result.text,
            "facts": facts,
            "stats": {
                "prompt_tokens": result.prompt_tokens, "completion_tokens": result.completion_tokens,
                "ms": result.total_ms, "tokens_per_second": result.tokens_per_second,
                "context_limit_hit": result.prompt_tokens >= settings.num_ctx - 8,
            },
        }
        if settings.show_prompt:
            out["prompt"] = {"system": system, "messages": messages}
        return out

    # --- memories (the user plays the part of the writer) -------------------------

    def list_memories(self) -> list[dict]:
        from eq_memory.model import Status

        search = self._memory()
        return [{"id": r.memory_id, "text": r.content, "version": r.version}
                for r in search.store.iter_records() if r.status is not Status.DELETED]

    def add_memory(self, text: str) -> dict:
        from eq_memory.model import Actor, Kind, SourceType

        record = self._memory().add_memory(text.strip(), Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
        return {"id": record.memory_id, "text": record.content, "version": record.version}

    def update_memory(self, memory_id: str, text: str) -> dict:
        from eq_memory.model import Actor

        record = self._memory().update_content(memory_id, text.strip(), Actor.HUMAN, "edited in the chat window")
        return {"id": record.memory_id, "text": record.content, "version": record.version}

    def delete_memory(self, memory_id: str) -> None:
        from eq_memory.model import Actor, DeleteReason

        self._memory().delete(memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)


def summarise_runs(root: Path) -> list[dict]:
    """Pass rate per behaviour for every saved experiment run (paired probes count once)."""
    runs = []
    for results in sorted(Path(root).glob("*/results.jsonl")):
        units: dict[tuple, list[dict]] = {}
        for line in results.read_text().splitlines():
            row = json.loads(line)
            key = (row["scenario_id"], row.get("pair") or row.get("probe_id", ""))
            units.setdefault(key, []).append(row)
        behaviours: dict[str, list[int]] = {}
        for rows in units.values():
            passed = int(all(r["passed"] for r in rows))
            counts = behaviours.setdefault(rows[0]["behaviour"], [0, 0])
            counts[0] += passed
            counts[1] += 1
        first = next(iter(units.values()))[0]
        runs.append({"name": results.parent.name, "condition": first["condition"], "model": first["model"],
                     "behaviours": {b: {"passed": p, "total": t} for b, (p, t) in behaviours.items()}})
    return runs
