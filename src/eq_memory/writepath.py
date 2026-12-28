"""The write path (M08, design 28): what EQ offers to remember from one chat message.

It only suggests (D-111). Nothing is saved, changed or forgotten until the person says so. A request to forget or
limit is recognised before anything is learned, and its words are never stored.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from eq_memory import forget, lineage
from eq_memory.embedding import DEFAULT_MODEL
from eq_memory.model import Actor, Kind, RuleViolation, SourceType, Status, TurnRole
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog

# The C2 weights frozen for EXP-04, and their hash. EXP-04 failed them as a classifier that acts (D-094); here every
# label only leads to a question.
MODEL_PATH = Path(__file__).resolve().parents[2] / "experiments/write_path/exp04_fresh/c2_model.npz"
MODEL_SHA256 = "c84133930b68b8b85c79ace1986716fd5bad3f689aa3a14fb3f8c7258cc7ab35"
REQUEST_MODEL_PATH = Path(__file__).resolve().parents[2] / "experiments/write_path/request_v1/model.npz"
REQUEST_MODEL_SHA256 = "bb69ad16ed67aced8e2462a955f76176b241bf4b38749b67866517d321aeddf8"
LABELS = ("add", "update", "delete", "none")  # the order the weights were trained in

NEIGHBOURS = 5
CLOSE_IN_MEANING = 3  # a request holds at most this many memories that share no word with it

FORGET_SAID = "You asked me to forget something. What it could mean is held until you choose. Nothing is erased yet."
NOTHING_FOUND = "You asked me to forget something and I know nothing that matches. I learned nothing from that message."
LIMIT_SAID = ("I cannot limit how something is used yet. You can forget it instead. I learned nothing from that "
              "message.")
ASK_SAID = "Did you want me to forget something? I have not learned anything from that message."
UNAVAILABLE = "Memory suggestions are off: the local model or the classifier could not be used."

_LEAD = r"(?:^|[.!?;:,]\s*|\b(?:please|can you|could you|would you|will you|you can|now|just|also|and|so)\s+)"
_FORGET = re.compile(
    _LEAD + r"(?:forget|erase|delete|wipe|purge|scrub|unlearn|remove)\b"
    r"|\bstop remembering\b|\b(?:do not|don't|dont) (?:remember|keep|store|save)\b", re.IGNORECASE)
_LIMIT = re.compile(r"\b(?:do not|don't|dont|never|stop)\s+(?:use|using|mention|mentioning|bring|bringing|raise|raising)\b",
                    re.IGNORECASE)
_REMOVAL = re.compile(
    r"\b(?:forget|forgot|forgotten|erased?|delete[d]?|remove[d]?|wiped?|drop(?:ped)?|scrub(?:bed)?|purged?|unlearn(?:ed)?"
    r"|strike|struck|cross(?:ed)? out|bin(?:ned)?|get rid|got rid|lose)\b", re.IGNORECASE)
# Words of the asking itself, which say nothing about what is meant.
_ASKING = frozenset("""
    forget forgot delete erase remove removed please don use using suggestions anything something everything remember
    stop
""".split())  # noqa: SIM905  reads better as text
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")


class ClassifierUnavailable(RuntimeError):
    """The classifier's file is missing or altered, or a model it needs cannot be used."""


class UnknownItem(ValueError):
    """There is no such suggestion or question (any more)."""


def request_wording(text: str) -> str | None:
    if _LIMIT.search(text):
        return "limit"
    return "forget" if _FORGET.search(text) else None


def removal_words(text: str) -> bool:
    return bool(_REMOVAL.search(text))


def request_features(embedder, message: str, memories: list[str]) -> np.ndarray:
    """What the request classifier reads (D-112): the message, and as context how close the nearest stored memory is
    and whether they share a real word."""
    vectors = embedder.embed_documents([message, *memories])
    said = vectors[0]
    closest = max((float(v @ said) for v in vectors[1:]), default=0.0)
    shares = float(any(_telling(message) & _telling(m) for m in memories))
    return np.concatenate([said, [closest, shares]]).astype(np.float32)


class Classifier:
    """Is this a request to forget or limit (the request classifier, D-112)? If not, C2 says add, update or none."""

    def __init__(self, weights: dict[str, np.ndarray], request: dict[str, np.ndarray],
                 model_dir: Path = Path("data/models")) -> None:
        self._w = weights
        self._request = request
        self._dir = model_dir
        self._models = None

    def predict(self, full: np.ndarray, signals: np.ndarray) -> list[str]:
        w = self._w
        base = (full @ w["b4_w"].T + w["b4_b"]).argmax(1)
        z = (signals - w["mu"]) / w["sd"]
        both = (np.hstack([full, z]) @ w["bs_w"].T + w["bs_b"]).argmax(1)
        return ["delete" if LABELS[a] == "delete" else LABELS[b] for a, b in zip(base, both, strict=True)]

    def label(self, message: str, neighbours: list[str]) -> str:
        """The features as they were built for training, one message at a time."""
        try:
            embedder, reranker, nli = self._load()
            vectors = embedder.embed_documents([message, *neighbours])
            said, others = vectors[0], vectors[1:]
            signals = [0.0, -12.0, 0.0, 0.0, 1.0, 0.0]
            top, cosine, has = np.zeros_like(said), 0.0, 0.0
            if neighbours:
                top = max(others, key=lambda v: float(v @ said))
                cosine, has = float(top @ said), 1.0
                scores = reranker.scores(message, neighbours)
                best = int(np.argmax(scores))
                probs = nli.probabilities([neighbours[best]], [message])[0]
                signals = [float(others[best] @ said), scores[best], *probs.tolist(), 1.0]
            if self.asks_to_forget(request_features(embedder, message, neighbours)):
                return "delete"
            full = np.hstack([said, top, said * top, [cosine, has]]).astype(np.float32)
            label = self.predict(full[None, :], np.array([signals], dtype=np.float32))[0]
            # C2's own delete guess is not used any more (D-112): it asked about ordinary messages
            return self._without_delete(full, signals) if label == "delete" else label
        except Exception as error:  # any failure of a model means: suggest nothing
            raise ClassifierUnavailable(f"The classifier could not run: {type(error).__name__}") from error

    def asks_to_forget(self, features: np.ndarray) -> bool:
        m = self._request
        z = (features - m["mean"]) / m["sd"]
        return bool(1 / (1 + np.exp(-(z @ m["w"] + m["b"]))) >= m["threshold"])

    def _without_delete(self, full: np.ndarray, signals: list[float]) -> str:
        w = self._w
        z = (np.array(signals, dtype=np.float32) - w["mu"]) / w["sd"]
        scores = np.hstack([full, z]) @ w["bs_w"].T + w["bs_b"]
        scores[LABELS.index("delete")] = -np.inf
        return LABELS[int(scores.argmax())]

    def _load(self):
        if self._models is None:
            from eq_memory.embedding import FastEmbedEmbedder
            from eq_memory.pair_signals import Nli, Reranker

            self._models = (FastEmbedEmbedder(DEFAULT_MODEL, self._dir), Reranker(self._dir), Nli())
        return self._models


def _weights(path: Path, expected: str) -> dict[str, np.ndarray]:
    try:
        data = Path(path).read_bytes()
    except OSError as error:
        raise ClassifierUnavailable("A classifier file is missing") from error
    if hashlib.sha256(data).hexdigest() != expected:
        raise ClassifierUnavailable("A classifier file is not the frozen one")
    with np.load(io.BytesIO(data), allow_pickle=False) as weights:
        return {name: weights[name] for name in weights.files}


def load_classifier() -> Classifier:
    return Classifier(_weights(MODEL_PATH, MODEL_SHA256), _weights(REQUEST_MODEL_PATH, REQUEST_MODEL_SHA256))


@dataclass(frozen=True)
class Suggestion:
    id: str
    action: str  # "add" or "change"
    text: str  # what would be saved
    memory_id: str | None = None
    old: str | None = None


@dataclass(frozen=True)
class Result:
    kind: str = "nothing"  # suggestions, forget, limit, ask or nothing
    suggestions: list[Suggestion] = field(default_factory=list)
    ask_id: str | None = None
    said: str | None = None
    message: str = ""
    choices: list[str] = field(default_factory=list)
    available: bool = True


@dataclass(frozen=True)
class _Pending:
    suggestion: Suggestion
    message: str
    message_id: str
    conv_id: str
    key: str


class WritePath:
    """Suggestions and message text live only in this object until the person says yes. The one thing stored before
    that is the ids of the memories an unanswered request to forget holds."""

    def __init__(self, search: MemorySearch, reader, classifier, clock: Callable[[], int] | None = None) -> None:
        self.search, self.store = search, search.store
        self.reader, self.classifier = reader, classifier
        self._clock = clock or (lambda: int(time.time() * 1000))
        self._pending: dict[str, _Pending] = {}
        self._saved: dict[str, str] = {}  # suggestion id -> memory id, so a second yes writes nothing
        self._asks: dict[str, Result] = {}  # questions that hold nothing: limit, safety net, nothing found
        self._said: dict[str, str] = {}  # request id -> the message, never stored
        self._asked_about: dict[str, tuple[str, str, str]] = {}  # safety net: message, its id, conversation

    # --- reading ------------------------------------------------------------------------------------------------------

    def read(self, text: str, *, message_id: str, conv_id: str) -> Result:
        wording = request_wording(text)
        available, said, label = True, [], None
        neighbours = []
        for name in ("request", "request_again"):
            try:  # each on its own: one failing must not drop the other's vote, nor may a failing search
                said.append(getattr(self.reader, name)(text))
            except Exception:  # noqa: BLE001
                available = False
        try:
            neighbours = self._neighbours(text)
            if self.classifier is None:
                available = False
            else:
                label = self.classifier.label(text, [n.content for n in neighbours])
        except Exception:  # noqa: BLE001  whatever fails, nothing is suggested
            available = False
        # Two of the four checks must agree before EQ asks (D-115). With a model out of order, one is enough.
        votes = [wording, *said, "delete" if label == "delete" else None]
        agreed = sum(v is not None for v in votes)
        if agreed >= (2 if available else 1):
            kind = "forget" if "forget" in votes else "limit" if "limit" in votes else "forget"
            return replace(self._request(kind, text), available=available)
        if not available:
            return Result(message=UNAVAILABLE, available=False)
        if removal_words(text) and self._named(text):
            ask_id = f"rq_{secrets.token_hex(8)}"
            self._asks[ask_id] = Result("ask", ask_id=ask_id, said=text, message=ASK_SAID)
            self._asked_about[ask_id] = (text, message_id, conv_id)
            return self._asks[ask_id]
        if agreed:  # one check alone: not sure enough to ask, too unsure to learn from it
            return Result("suggestions")
        return self._suggest(text, message_id, conv_id, label)

    def _neighbours(self, text: str) -> list:
        return [h.record for h in self.search.search(text, k=NEIGHBOURS, user_initiated=True)]

    def _suggest(self, text: str, message_id: str, conv_id: str, label: str) -> Result:
        try:
            facts = [f for f in self.reader.candidates(text) if _offered(f, text)]
            found = []
            for fact in facts:
                words = _words_to_save(fact, text, facts)
                neighbours = self._neighbours(words)
                action = label if len(facts) == 1 else self.classifier.label(words, [n.content for n in neighbours])
                if action == "delete":  # the request classifier alone, already outvoted or answered
                    action = "add"
                if action not in ("add", "update"):
                    continue
                suggestion = Suggestion(f"sg_{secrets.token_hex(8)}", "add", words)
                # a change is offered only if the old memory shares a real word: the classifier confuses new with
                # changed (D-072), and a wrong "change" would replace an unrelated memory
                if action == "update" and neighbours and _telling(words) & _telling(neighbours[0].content):
                    suggestion = replace(suggestion, action="change", memory_id=neighbours[0].memory_id,
                                         old=neighbours[0].content)
                key = f"write:{message_id}:{_short(fact['slot'])}:{_short(fact['value'])}"
                self._pending[suggestion.id] = _Pending(suggestion, text, message_id, conv_id, key)
                found.append(suggestion)
        except Exception:  # noqa: BLE001
            return Result(message=UNAVAILABLE, available=False)
        return Result("suggestions", found)

    # --- requests -----------------------------------------------------------------------------------------------------

    def _named(self, text: str) -> list[str]:
        """Memories that share an uncommon word with the message."""
        said = _telling(text)
        return [r.memory_id for r in self.store.iter_records()
                if r.status is not Status.DELETED and said & _telling(r.content)]

    def _could_mean(self, text: str) -> list[str]:
        found = dict.fromkeys(self._named(text))
        vector = self.search.embedder.embed_query(text)
        vectors = dict(self.store.iter_embeddings())
        close = []
        for record in self.store.iter_records():
            other = vectors.get(record.slot_id)
            if record.status is Status.DELETED or other is None or record.memory_id in found:
                continue
            size = float(np.linalg.norm(vector) * np.linalg.norm(other))
            if size and (cosine := float(vector @ other) / size) >= forget.RELATED_AT:
                close.append((cosine, record.memory_id))
        found.update(dict.fromkeys(i for _, i in sorted(close, reverse=True)[:CLOSE_IN_MEANING]))
        return list(found)

    def _request(self, kind: str, text: str) -> Result:
        ask_id = f"rq_{secrets.token_hex(8)}"
        choices = self._could_mean(text)
        self._said[ask_id] = text
        if kind == "forget" and choices:
            self._keep(ask_id, choices)
            return Result("forget", ask_id=ask_id, said=text, message=FORGET_SAID, choices=choices)
        message = LIMIT_SAID if kind == "limit" else NOTHING_FOUND
        self._asks[ask_id] = Result(kind, ask_id=ask_id, said=text, message=message, choices=choices)
        return self._asks[ask_id]

    def _keep(self, ask_id: str, choices: list[str] | None) -> None:
        """Ids only. An answered request is removed; the setting stays, so a restored copy does not bring it back."""
        with self.store.transaction():
            waiting = forget.pending_requests(self.store)
            if choices is None:
                waiting.pop(ask_id, None)
            else:
                waiting[ask_id] = choices
            self.store.put_setting(forget.PENDING_KEY, json.dumps(waiting))

    def waiting(self) -> list[Result]:
        live = {i for i in self.store.iter_ids() if (r := self.store.get(i)) and r.status is not Status.DELETED}
        out = []
        for ask_id, ids in forget.pending_requests(self.store).items():
            choices = [i for i in ids if i in live]
            if choices:
                out.append(Result("forget", ask_id=ask_id, said=self._said.get(ask_id), message=FORGET_SAID,
                                  choices=choices))
        return out

    def _question(self, ask_id: str) -> Result:
        found = self._asks.get(ask_id) or next((r for r in self.waiting() if r.ask_id == ask_id), None)
        if found is None:
            raise UnknownItem("There is no such question waiting")
        return found

    def _close(self, ask_id: str) -> None:
        self._asks.pop(ask_id, None)
        self._said.pop(ask_id, None)
        self._asked_about.pop(ask_id, None)
        if ask_id in forget.pending_requests(self.store):
            self._keep(ask_id, None)

    def choose(self, ask_id: str, memory_id: str, actor: Actor) -> forget.Preview:
        _person(actor)
        if memory_id not in self._question(ask_id).choices:
            raise UnknownItem("That is not one of the choices")
        preview = forget.Forgetting(self.search, self._clock).start(("memory", memory_id), actor)
        self._close(ask_id)
        return preview

    def dismiss(self, ask_id: str, actor: Actor) -> None:
        _person(actor)
        self._question(ask_id)
        self._close(ask_id)

    def answer(self, ask_id: str, forget_meant: bool, actor: Actor) -> Result:
        """The person's answer to the safety net's question."""
        _person(actor)
        if ask_id not in self._asked_about:
            raise UnknownItem("There is no such question waiting")
        text, message_id, conv_id = self._asked_about[ask_id]
        self._close(ask_id)
        if forget_meant:
            return self._request("forget", text)
        try:
            label = self.classifier.label(text, [n.content for n in self._neighbours(text)])
        except Exception:  # noqa: BLE001
            return Result(message=UNAVAILABLE, available=False)
        return self._suggest(text, message_id, conv_id, "add" if label == "delete" else label)

    # --- the person's answer to a suggestion --------------------------------------------------------------------------

    def yes(self, suggestion_id: str, actor: Actor):
        _person(actor)
        if suggestion_id in self._saved:
            return self.store.get(self._saved[suggestion_id])
        if suggestion_id not in self._pending:
            raise UnknownItem("There is no such suggestion waiting")
        item = self._pending[suggestion_id]
        suggestion = item.suggestion
        with self.store.transaction():
            if suggestion.action == "change":
                current = self.store.get(suggestion.memory_id)
                if current is None or current.status is Status.DELETED or current.content != suggestion.old:
                    raise UnknownItem("That memory has changed or gone since I suggested this")
            turn = TurnLog(self.store, self._clock).add_turn(item.conv_id, TurnRole.USER, item.message,
                                                            turn_id=item.message_id)
            if suggestion.action == "change":
                record = self.search.update_content(suggestion.memory_id, suggestion.text, Actor.HUMAN,
                                                    "changed from a message", idempotency_key=item.key)
                lineage.record(self.store, ("memory", record.memory_id), [[("turn", turn.turn_id)]],
                               method="corrected", maker="write-path", maker_version="1", at=self._clock())
            else:
                record = self.search.add_memory(suggestion.text, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN,
                                                source_ref=turn.turn_id, idempotency_key=item.key)
        del self._pending[suggestion_id]
        self._saved[suggestion_id] = record.memory_id
        return record

    def no(self, suggestion_id: str, actor: Actor) -> None:
        _person(actor)
        if self._pending.pop(suggestion_id, None) is None:
            raise UnknownItem("There is no such suggestion waiting")


def _person(actor: Actor) -> None:
    if actor is not Actor.HUMAN:
        raise RuleViolation("Only the person can answer this")


def _telling(text: str) -> set[str]:
    return {w for w in forget._WORD.findall(text.lower()) if len(w) > 2 and w not in forget._COMMON} - _ASKING


def _short(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode()).hexdigest()[:16]


def _offered(fact: object, text: str) -> bool:
    """Only a lasting fact about the person, in the person's own words."""
    if not isinstance(fact, dict) or fact.get("subject") != "user" or fact.get("durable") is not True:
        return False
    value, slot = fact.get("value"), fact.get("slot")
    return isinstance(value, str) and isinstance(slot, str) and bool(value.strip()) and value.lower() in text.lower()


def _words_to_save(fact: dict, text: str, facts: list[dict]) -> str:
    """The sentence the value is in. If it holds another fact too, only this one is named."""
    value = fact["value"].lower()
    sentence = next((s.strip() for s in _SENTENCE.findall(text) if value in s.lower()), text.strip())
    if sum(other["value"].lower() in sentence.lower() for other in facts) > 1:
        return f"My {fact['slot'].strip()}: {fact['value'].strip()}"
    return sentence
