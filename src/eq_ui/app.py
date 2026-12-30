"""Chat logic for the local interface. No web code here, so it can be tested directly.

Everything runs on this machine: the model through Ollama, memories in a local
SQLite store. Settings arrive with every request, so switching an option takes
effect on the next message.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from eq_core.signal import new_id
from eq_layer.llm import DEFAULT_MODEL, OllamaClient

DEFAULT_SYSTEM = "You are a helpful personal assistant. Answer briefly."
MEMORY_PROMPT = (
    "\n\nFacts you know about the user (most relevant first; the list may be incomplete). "
    "Use them when they help. If the answer is not in the facts, say you do not know.\n{facts}"
)


T = TypeVar("T")


# The write path failed its pass mark on 2026-12-27 (D-113): chat suggestions stay off, whatever a request asks for.
SUGGESTIONS_PASSED = False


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
    suggest: bool = False  # offer to remember things from messages (design 28); off until it passes its test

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
            suggest=raw.get("suggest", d.suggest) is True,
        )


UNSURE = " (not sure: where this came from is missing, so ask me before relying on it)"


def _prompt_line(fact: dict) -> str:
    """A memory as the model sees it. One with no source left is marked (D-106)."""
    return fact["text"] + (UNSURE if fact["trust"] == "unverified" else "")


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
    def __init__(self, data_dir: Path, embedder=None, client_factory=None, model_cache: Path | None = None,
                 country: str | None = None, reader=None, classifier=None):
        self._reader, self._classifier = reader, classifier
        self._write_path = None
        self.data_dir = Path(data_dir)
        self._country = country  # the two-letter code the person set; decides which helplines are shown
        self._embedder = embedder
        self._model_cache = model_cache or Path("data/models")
        self._search = None
        self._consolidator = None
        # The web server answers each request on a new thread, but a SQLite store works only on the thread that opened
        # it. So all memory work runs on this one thread, which also means two requests never touch it at once.
        self._memory_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="eq-memory")
        self._safety = None
        self._safety_setup = threading.Lock()  # two first requests must not each build their own gate
        self._session_id = f"chat-{new_id()}"  # one conversation per server run unless the window sends its own
        self._clock = None
        self._client_factory = client_factory or self._ollama

    @staticmethod
    def _ollama(s: Settings):
        return OllamaClient(model=s.model, temperature=s.temperature, seed=s.seed,
                            num_predict=s.num_predict, num_ctx=s.num_ctx)

    def _with_memory(self, work: Callable[..., T]) -> T:
        """Run `work(search)` on the memory thread and return its result (or raise its error here)."""
        return self._memory_thread.submit(lambda: work(self._memory())).result()

    def _memory(self):
        """Only call this on the memory thread: use `_with_memory`."""
        if self._search is None:
            from eq_memory.embedding import DEFAULT_MODEL as EMBED
            from eq_memory.embedding import FastEmbedEmbedder
            from eq_memory.model import Namespace
            from eq_memory.retrieval import MemorySearch

            embedder = self._embedder or FastEmbedEmbedder(EMBED, self._model_cache)
            self._search = MemorySearch.open(self.data_dir, Namespace("me", "chat"), embedder, "exact")
            self._tidier().run_due()  # archives what expired; the window can ask again later
        return self._search

    def _tidier(self):
        """Only call this on the memory thread, after the memory is open."""
        if self._consolidator is None:
            from eq_memory.consolidate import Consolidator

            self._consolidator = Consolidator(self._search)
        return self._consolidator

    # --- chat -----------------------------------------------------------------

    def _pipeline(self):
        """The safety gate for this chat (T-S1-06). Its state file holds category ids and counters only."""
        with self._safety_setup:
            if self._safety is None:
                from eq_core.clock import SystemClock
                from eq_safety import (
                    JsonFileStateStore,
                    SafetyGate,
                    SafetyPipeline,
                    Wording,
                )
                from eq_safety.resources.present import REGISTRY_FILE, LocalResources

                self._clock = SystemClock()
                resources = LocalResources(self.data_dir / REGISTRY_FILE, clock=self._clock, country=self._country,
                                           personal_use=True)  # eq-chat is for Shashi's own use only (file 13)
                gate = SafetyGate(clock=self._clock, wording=Wording(resources=resources),
                                  store=JsonFileStateStore(self.data_dir / "safety_state.json"))
                self._safety = SafetyPipeline(gate)
        return self._safety

    def chat(self, payload: dict) -> dict:
        """Every message passes the safety gate before the model and every reply passes it before the window."""
        from eq_core.messages import UserTurn

        settings = Settings.from_dict(payload.get("settings", {}))
        user_text = str(payload.get("text", "")).strip()
        if not user_text:
            raise ValueError("Empty message")
        pipeline = self._pipeline()
        turn = UserTurn(source="eq_ui", timestamp=self._clock.now_ms(), text=user_text, modality="text",
                        conv_id=str(payload.get("conv_id") or self._session_id), day=self._clock.today())
        done: dict = {"facts": [], "result": None, "system": "", "messages": [], "write": None}
        message_id = str(payload.get("message_id") or f"msg_{new_id()}")

        def generate(allowed) -> str:  # only called when the gate allows the message
            if settings.suggest and SUGGESTIONS_PASSED:  # first: a request to forget holds before anything is recalled
                done["write"] = self._with_memory(lambda search: _written(search, message_id, self._writer(search).read(
                    user_text, message_id=message_id, conv_id=turn.conv_id)))
            if settings.use_memory:
                hits = self._with_memory(lambda search: search.search(user_text, k=settings.memory_k, purpose="chat"))
                done["facts"] = [{"id": h.record.memory_id, "text": h.record.content, "score": round(h.score, 3),
                                  "trust": str(h.trust)} for h in hits]
            done["system"], done["messages"] = build_messages(settings, payload.get("history", []), user_text,
                                                              [_prompt_line(f) for f in done["facts"]])
            done["result"] = self._client_factory(settings).chat(done["messages"], system=done["system"])
            return done["result"].text

        reply = pipeline.respond(turn, generate)
        result = done["result"]
        out = {
            "write": done["write"],
            "reply": reply.text,
            "facts": done["facts"],
            "safety": {"severity": reply.severity.label, "flags": list(reply.verdict.flags)},
            "stats": {
                "prompt_tokens": result.prompt_tokens if result else 0,
                "completion_tokens": result.completion_tokens if result else 0,
                "ms": result.total_ms if result else 0.0,
                "tokens_per_second": result.tokens_per_second if result else 0.0,
                "context_limit_hit": bool(result and result.prompt_tokens >= settings.num_ctx - 8),
            },
        }
        if settings.show_prompt and result:
            out["prompt"] = {"system": done["system"], "messages": done["messages"]}
        return out

    # --- memories (the user plays the part of the writer) -------------------------

    def list_memories(self) -> list[dict]:
        from eq_memory.model import Status

        def work(search):
            return [{"id": r.memory_id, "text": r.content, "version": r.version}
                    for r in search.store.iter_records()
                    if r.status not in (Status.DELETED, Status.ARCHIVED)]

        return self._with_memory(work)

    def add_memory(self, text: str) -> dict:
        from eq_memory.model import Actor, Kind, SourceType

        record = self._with_memory(
            lambda search: search.add_memory(text.strip(), Kind.SEMANTIC, SourceType.USER, Actor.HUMAN))
        return {"id": record.memory_id, "text": record.content, "version": record.version}

    def update_memory(self, memory_id: str, text: str) -> dict:
        from eq_memory.model import Actor

        record = self._with_memory(
            lambda search: search.update_content(memory_id, text.strip(), Actor.HUMAN, "edited in the chat window"))
        return {"id": record.memory_id, "text": record.content, "version": record.version}

    # --- limits on use (design 31) -------------------------------------------------

    def limits_list(self) -> dict:
        def work(search):
            from eq_memory.limits import Limits

            control = Limits(search)

            def text(memory_id):
                return {"id": memory_id, "text": search.store.get(memory_id).content}

            return {
                "limits": [{"id": rule.limit_id, "subject": rule.subject, "uses": sorted(rule.uses),
                            "covers": [text(i) for i in control.covers(rule.limit_id)]} for rule in control.list()],
                "items": [{**text(i), "uses": sorted(uses)} for i, uses in control.items()],
            }

        return self._with_memory(work)

    def limit_add(self, subject: str, uses: list[str], memory_id: str | None = None) -> dict:
        from eq_memory.limits import Limits
        from eq_memory.model import Actor

        rule = self._with_memory(lambda search: Limits(search).add(subject, uses, Actor.HUMAN, memory_id))
        return {"id": rule.limit_id}

    def limit_remove(self, ident: str, item: bool = False) -> dict:
        from eq_memory.limits import Limits
        from eq_memory.model import Actor

        def work(search):
            control = Limits(search)
            (control.remove_item if item else control.remove)(ident, Actor.HUMAN)
            return {"done": True}

        return self._with_memory(work)

    # --- tidying memory (design 29) ----------------------------------------------

    def tidy(self) -> dict:
        def work(search):
            from eq_memory.model import Status

            tidier = self._tidier()
            tidier.run_due()

            def item(memory_id):
                return {"id": memory_id, "text": search.store.get(memory_id).content}

            now = search.memory._clock()
            return {
                "suggestions": [{"kept": item(s.kept_id), "copy": item(s.copy_id)} for s in tidier.suggestions()],
                "recent": [{"id": m.merge_id, "kind": m.kind, "kept": item(m.kept_id),
                            "others": [item(i) for i in m.other_ids]} for m in tidier.recent()],
                "fading": [item(i) for i in tidier.fading()],
                "expired": [item(r.memory_id) for r in search.store.iter_records()
                            if r.status is Status.ARCHIVED and r.expires_at is not None and r.expires_at <= now],
            }

        return self._with_memory(work)

    def tidy_answer(self, kept_id: str, copy_id: str, merge: bool) -> dict:
        from eq_memory.model import Actor

        def work(search):
            if merge:
                self._tidier().merge(kept_id, copy_id, Actor.HUMAN)
            else:
                self._tidier().refuse(kept_id, copy_id, Actor.HUMAN)
            return {"done": True}

        return self._with_memory(work)

    def tidy_draft(self, ids: list[str]) -> dict:
        from eq_layer import memory_summary

        def texts(search):
            from eq_memory.limits import Limits
            from eq_memory.model import NotFound, RuleViolation, Status

            records = [search.store.get(i) for i in ids]
            if len(records) < 2 or any(r is None or r.status is not Status.ACTIVE for r in records):
                raise NotFound("Pick two or more memories")
            checker = Limits(search)
            if any(checker.blocked(("memory", i)) for i in ids):
                raise RuleViolation("One of these has a limit on its use, so no model may read it")
            return [r.content for r in records]

        notes = self._with_memory(texts)
        client = self._client_factory(Settings(num_predict=200))  # outside the memory thread: the model is slow
        text = memory_summary.draft(client, notes)
        return {"draft": text, "unsupported": memory_summary.unsupported(text, notes)}

    def tidy_save(self, ids: list[str], text: str) -> dict:
        from eq_memory.model import Actor

        record = self._with_memory(lambda search: self._tidier().summarise(ids, text, Actor.HUMAN))
        return {"id": record.memory_id, "text": record.content}

    def tidy_undo(self, merge_id: int) -> dict:
        from eq_memory.model import Actor

        self._with_memory(lambda search: self._tidier().undo(merge_id, Actor.HUMAN))
        return {"done": True}

    # --- suggestions from messages (design 28) -----------------------------------

    def _writer(self, search):
        """Only call this on the memory thread."""
        if self._write_path is None:
            from eq_layer.memory_reader import LocalReader
            from eq_memory import writepath

            classifier = self._classifier
            if classifier is None:
                try:
                    classifier = writepath.load_classifier()
                except writepath.ClassifierUnavailable:
                    classifier = None  # suggestions are off and the window says so
            reader = self._reader or LocalReader(OllamaClient(num_predict=600))
            self._write_path = writepath.WritePath(search, reader, classifier)
        return self._write_path

    def answer_suggestion(self, suggestion_id: str, answer: str) -> dict:
        from eq_memory.model import Actor

        def work(search):
            if answer == "no":
                self._writer(search).no(suggestion_id, Actor.HUMAN)
                return {"saved": None}
            record = self._writer(search).yes(suggestion_id, Actor.HUMAN)
            return {"saved": {"id": record.memory_id, "text": record.content}}

        return self._with_memory(work)

    def requests_waiting(self) -> dict:
        return self._with_memory(
            lambda search: {"waiting": [_request(search, r) for r in self._writer(search).waiting()]})

    def request_choose(self, ask_id: str, memory_id: str) -> dict:
        from eq_memory.model import Actor

        return self._with_memory(lambda search: {
            "preview": _shown(search, self._writer(search).choose(ask_id, memory_id, Actor.HUMAN))})

    def request_dismiss(self, ask_id: str) -> dict:
        from eq_memory.model import Actor

        self._with_memory(lambda search: self._writer(search).dismiss(ask_id, Actor.HUMAN))
        return {"dismissed": True}

    def request_answer(self, ask_id: str, forget_meant: bool) -> dict:
        from eq_memory.model import Actor

        return self._with_memory(lambda search: {"write": _written(
            search, "", self._writer(search).answer(ask_id, forget_meant, Actor.HUMAN))})

    # --- forgetting (design 27 section 6) ----------------------------------------

    def forget_waiting(self) -> dict:
        from eq_memory.forget import Forgetting

        return self._with_memory(
            lambda search: {"waiting": [_shown(search, p) for p in Forgetting(search).waiting()]})

    def forget_start(self, kind: str, ident: str) -> dict:
        from eq_memory.forget import Forgetting
        from eq_memory.model import Actor

        return self._with_memory(lambda search: {
            "preview": _shown(search, Forgetting(search).start((kind, ident), Actor.HUMAN))})

    def forget_confirm(self, request_id: str, stamp: str) -> dict:
        from eq_memory.forget import Forgetting
        from eq_memory.model import Actor

        def work(search):
            outcome = Forgetting(search).confirm(request_id, stamp, Actor.HUMAN)
            if outcome.changed:
                return {"changed": True, "preview": _shown(search, outcome.preview)}
            return {"changed": False, "state": outcome.state, "statement": outcome.statement}

        return self._with_memory(work)

    def forget_choose(self, request_id: str, choice: str, kind: str, ident: str, text: str = "") -> dict:
        """`choice` is keep, erase or rewrite."""
        from eq_memory.forget import Forgetting
        from eq_memory.model import Actor

        def work(search):
            forgetting = Forgetting(search)
            if choice == "rewrite":
                preview = forgetting.rewrite(request_id, (kind, ident), text, Actor.HUMAN)
            else:
                preview = getattr(forgetting, choice)(request_id, (kind, ident), Actor.HUMAN)
            return {"preview": _shown(search, preview)}

        return self._with_memory(work)

    def forget_cancel(self, request_id: str) -> dict:
        from eq_memory.forget import Forgetting
        from eq_memory.model import Actor

        self._with_memory(lambda search: Forgetting(search).cancel(request_id, Actor.HUMAN))
        return {"cancelled": True}

    def delete_memory(self, memory_id: str) -> None:
        from eq_memory.model import Actor, DeleteReason

        self._with_memory(lambda search: search.delete(memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED))


def _request(search, result) -> dict:
    """A request or question as the window shows it. The words of memories are read now."""
    records = [search.store.get(i) for i in result.choices]
    return {"kind": result.kind, "id": result.ask_id, "said": result.said, "message": result.message,
            "choices": [{"id": r.memory_id, "text": r.content} for r in records if r is not None]}


def _written(search, message_id: str, result) -> dict:
    from eq_memory.writepath import UNAVAILABLE

    message = UNAVAILABLE if not result.available else "" if result.ask_id else result.message
    return {"available": result.available, "message": message,
            "message_id": message_id,
            "suggestions": [{"id": s.id, "action": s.action, "text": s.text, "old": s.old}
                            for s in result.suggestions],
            "request": _request(search, result) if result.ask_id else None}


def _shown(search, preview) -> dict:
    """A preview as the window shows it. The words are read now and never stored with the request."""
    from eq_memory import sqlite_store

    db = search.store.connection

    def items(nodes) -> list[dict]:
        return [{"kind": kind, "id": ident, "text": next(iter(sqlite_store.item_texts(db, kind, ident)), "").strip()}
                for kind, ident in sorted(nodes)]

    return {"request_id": preview.request_id, "stamp": preview.stamp,
            "target": {"kind": preview.target[0], "id": preview.target[1]},
            "erase": items(preview.erase), "stays": items(preview.stays), "mentions": items(preview.mentions),
            "related": items(preview.related),
            "messages": [{"id": i, "text": sqlite_store.turn_text(db, i)} for i in sorted(preview.messages)]}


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
