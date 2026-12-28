"""Acceptance tests for T-S2-06 (the write path), written before the implementation (D-097).

Author: test-author-lineage. The author writes no implementation. Sources: the task's acceptance criteria, design 28,
design 27 sections 2 and 6, design 04 M08, D-096 and D-111. All data is made up. The local model and the classifier
are fakes. This file is NOT the scoring test set of D-111: that is written after the code is frozen.

REQUIRED INTERFACE

Module `eq_memory.writepath`:

  MODEL_PATH, MODEL_SHA256     the versioned C2 weights and their hash (the values frozen for EXP-04)
  load_classifier() -> object  reads MODEL_PATH and checks MODEL_SHA256, both looked up when called; raises
                               ClassifierUnavailable if the file is missing or altered. The object has
                               `.predict(full, signals) -> list[str]`, the frozen C2 rule.
  REQUEST_MODEL_PATH, REQUEST_MODEL_SHA256   the request classifier's weights (D-112); `load_classifier()` checks
                               them the same way
  Classifier(c2_weights, request_weights)  `.asks_to_forget(features)`, `.label(message, neighbours)`; C2's own
                               "delete" is never returned unless the request classifier says so
  request_features(embedder, message, memories) -> the message vector, then the closest memory's similarity and
                               whether they share a real word
  request_wording(text) -> "forget" | "limit" | None     step 1's wording signal
  removal_words(text) -> bool                            the looser words of the safety net (step 2)
  Both are looked up in the module each time, so a test can silence one.

  WritePath(search, reader, classifier, clock=None)
    reader.request(text) -> "forget" | "limit" | None
    reader.candidates(text) -> list of {"subject": "user"|"other", "slot", "value", "durable": bool, "time"}
    classifier.label(message, neighbours: list[str]) -> "add" | "update" | "delete" | "none"

    .read(text, *, message_id, conv_id) -> Result
    .yes(suggestion_id, actor) -> MemoryRecord       writes; the message becomes turn `message_id`, its source
    .no(suggestion_id, actor) -> None
    .choose(ask_id, memory_id, actor) -> forget.Preview     opens the Forget request for that memory
    .dismiss(ask_id, actor) -> None                  "that is not what I meant": releases, erases nothing
    .answer(ask_id, forget: bool, actor) -> Result   the safety net's question (kind "ask")
    .waiting() -> list[Result]                       recognised requests not yet chosen or dismissed
  Result: .kind "suggestions" | "forget" | "limit" | "ask" | "nothing"; .suggestions list; .ask_id;
    .said (the message, repeated back; None once it is only known from storage); .message (str, shown to the
    person); .choices (list of memory ids)
  Suggestion: .id, .action "add" | "change", .text (what would be saved), .memory_id and .old (for "change")
  UnknownItem (a ValueError): no such suggestion or ask. Only Actor.HUMAN may yes/no/choose/dismiss/answer
  (else RuleViolation). Suggestions and message text are kept in memory only until a yes.

Module `eq_layer.memory_reader` (the only place the local model is asked):
  LocalReader(client)  `.candidates(text)` reads a JSON list from client.chat's reply; `.request(text)` reads
  {"request": "forget" | "limit" | null}. A reply that is not that gives [] or None. LlmError passes through.

App (`eq_ui`):
  Settings.suggest: bool = False
  ChatApp(..., reader=None, classifier=None)   None: LocalReader over Ollama, and `load_classifier()`
  chat(payload)  optional payload "message_id". out["write"] is None when suggestions are off, else
    {"available": bool, "message": str, "message_id": str,
     "suggestions": [{"id", "action", "text", "old"}],
     "request": None | {"kind", "id", "said", "message", "choices": [{"id", "text"}]}}
  Routes (same Host/Origin and body rules as the Forget routes):
    POST /api/suggestions/<id>/yes|no   {}
    GET  /api/requests                  -> {"waiting": [request]}
    POST /api/requests/<id>/choose      {"id"}           -> {"preview": <as /api/forget>}
    POST /api/requests/<id>/dismiss     {}
    POST /api/requests/<id>/answer      {"forget": bool} -> {"write": <as above>}
  Page: a switch with id="suggest", off; data-act="yes", "no" and "dismiss" buttons; "Save this?" and
    "not what I meant" as visible words.
"""

from __future__ import annotations

import hashlib
import http.client
import itertools
import json
import re
import shutil
import threading
from pathlib import Path

import numpy as np
import pytest

from eq_layer.llm import LlmError, LlmResult
from eq_memory import lineage, migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    EvidenceKind,
    EvidenceRole,
    Kind,
    Namespace,
    RuleViolation,
    SourceType,
    Status,
    Strength,
)
from eq_memory.retrieval import MemorySearch
from eq_ui import app as app_module
from eq_ui.app import ChatApp, Settings
from eq_ui.server import serve

ROOT = Path(__file__).resolve().parents[1]
NS = Namespace("synthetic")
FROZEN = ROOT / "experiments/write_path/exp04_fresh"


def wp():
    from eq_memory import writepath

    return writepath


PLAIN = "answers plain requests"


class Reader:
    """Stands in for the local model. `log` records the order of the calls.

    Unless told otherwise, the first wording of the question answers a message that starts "please forget" or
    "don't use", and the second says no: with the removal or limit wording that makes the two votes of D-115."""

    def __init__(self) -> None:
        self.asks: str | None = PLAIN
        self.asks_again: str | None = None
        self.fails: set[str] = set()  # which of "request", "request_again" raise
        self.found: list[dict] = []
        self.down = False
        self.log: list[tuple[str, str]] = []

    def request(self, text):
        self.log.append(("request", text))
        if self.down or "request" in self.fails:
            raise LlmError("made-up: model not running")
        if self.asks != PLAIN:
            return self.asks
        low = text.lower()
        return "forget" if low.startswith("please forget") else "limit" if low.startswith("don't use") else None

    def request_again(self, text):
        self.log.append(("request_again", text))
        if self.down or "request_again" in self.fails:
            raise LlmError("made-up: model not running")
        return self.asks_again

    def candidates(self, text):
        self.log.append(("candidates", text))
        if self.down:
            raise LlmError("made-up: model not running")
        return [dict(c) for c in self.found]


class Classifier:
    def __init__(self) -> None:
        self.says = "add"
        self.seen: list[tuple[str, list[str]]] = []

    def label(self, message, neighbours):
        self.seen.append((message, list(neighbours)))
        return self.says


def fact(value: str, slot: str = "pet", **changes) -> dict:
    return {"subject": "user", "slot": slot, "value": value, "durable": True, "time": "", **changes}


class World:
    def __init__(self, data: Path) -> None:
        self.data = data
        self.reader, self.classifier = Reader(), Classifier()
        self.open()

    def open(self) -> None:
        self.search = MemorySearch.open(self.data, NS, HashEmbedder(), "exact")
        self.store = self.search.store
        self.path = self.store.path
        self.writer = wp().WritePath(self.search, self.reader, self.classifier)

    def restart(self) -> None:
        self.store.close()
        self.open()

    def memory(self, text: str) -> str:
        return self.search.add_memory(text, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN).memory_id

    def read(self, text: str, message_id: str = "msg-1"):
        return self.writer.read(text, message_id=message_id, conv_id="conv-1")

    def found(self, query: str) -> set[str]:
        return {h.record.memory_id for h in self.search.search(query, k=50, user_initiated=True)}

    def held(self) -> set[str]:
        from eq_memory import forget

        return {ident for kind, ident in forget.held(self.store) if kind == "memory"} | {
            i for r in self.writer.waiting() if r.kind == "forget" for i in r.choices}

    def rows(self) -> dict[str, list[tuple]]:
        db = self.store.connection
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {t: sorted((tuple(r) for r in db.execute(f"SELECT * FROM {t}")), key=repr) for t in tables}

    def memories(self) -> dict[str, str]:
        return {i: r.content for i in self.store.iter_ids()
                if (r := self.store.get(i)).status is not Status.DELETED}

    def turns(self) -> list[tuple]:
        return [tuple(r) for r in self.store.connection.execute("SELECT turn_id, text FROM turns ORDER BY turn_id")]


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data")
    yield w
    w.store.close()


def in_files(data: Path, word: str) -> list[str]:
    return [str(f.relative_to(data)) for f in data.rglob("*")
            if f.is_file() and word.encode() in f.read_bytes().lower()]


# --- the classifier file ----------------------------------------------------------------------------------------------


def test_the_classifier_is_the_frozen_versioned_file():
    w = wp()
    frozen = json.loads((FROZEN / "frozen.json").read_text())["files"]["c2_model.npz"]
    assert w.MODEL_SHA256 == frozen
    assert hashlib.sha256(Path(w.MODEL_PATH).read_bytes()).hexdigest() == frozen


def test_the_loaded_classifier_applies_the_frozen_c2_rule():
    weights = dict(np.load(FROZEN / "c2_model.npz"))
    random = np.random.default_rng(6)
    full = random.standard_normal((200, weights["b4_w"].shape[1])).astype(np.float32)
    signals = random.standard_normal((200, 6)).astype(np.float32)
    from eq_eval.actions import LABELS

    base = (full @ weights["b4_w"].T + weights["b4_b"]).argmax(1)
    z = (signals - weights["mu"]) / weights["sd"]
    both = (np.hstack([full, z]) @ weights["bs_w"].T + weights["bs_b"]).argmax(1)
    expected = ["delete" if LABELS[a] == "delete" else LABELS[b] for a, b in zip(base, both, strict=True)]
    assert len(set(expected)) > 1
    assert list(wp().load_classifier().predict(full, signals)) == expected


@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_a_missing_or_altered_classifier_file_is_refused(tmp_path, monkeypatch, damage):
    w = wp()
    copy = tmp_path / "c2_model.npz"
    shutil.copy(w.MODEL_PATH, copy)
    monkeypatch.setattr(w, "MODEL_PATH", copy)
    w.load_classifier()  # control: an exact copy loads
    if damage == "missing":
        copy.unlink()
    else:
        data = bytearray(copy.read_bytes())
        data[len(data) // 2] ^= 1
        copy.write_bytes(bytes(data))
    with pytest.raises(w.ClassifierUnavailable):
        w.load_classifier()


# --- the request classifier (D-112) -----------------------------------------------------------------------------------


def request_weights(size: int, *, w=None, b: float = 0.0, threshold: float = 0.5, mean=0.0, sd=1.0) -> dict:
    """Made-up weights in the shape of the request classifier."""
    return {"w": np.zeros(size, np.float32) if w is None else np.asarray(w, np.float32), "b": np.float32(b),
            "threshold": np.float32(threshold), "mean": np.full(size, mean, np.float32),
            "sd": np.full(size, sd, np.float32)}


def made_up_request_file(tmp_path: Path, monkeypatch) -> Path:
    """A request-classifier file of our own, with its hash, so the real one is never opened by these tests."""
    path = tmp_path / "request.npz"
    np.savez(path, **request_weights(10))
    monkeypatch.setattr(wp(), "REQUEST_MODEL_PATH", path)
    monkeypatch.setattr(wp(), "REQUEST_MODEL_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    return path


def damage_file(path: Path, how: str) -> None:
    if how == "missing":
        path.unlink()
    else:
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 1
        path.write_bytes(bytes(data))


@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_a_missing_or_altered_request_file_is_refused(tmp_path, monkeypatch, damage):
    path = made_up_request_file(tmp_path, monkeypatch)
    wp().load_classifier()  # control: the intact file loads
    damage_file(path, damage)
    with pytest.raises(wp().ClassifierUnavailable):
        wp().load_classifier()


@pytest.mark.usefixtures("gate_open")
@pytest.mark.parametrize("damage", [None, "missing", "altered"])
def test_a_bad_request_file_turns_suggestions_off_and_says_so(tmp_path, monkeypatch, damage):
    path = made_up_request_file(tmp_path, monkeypatch)
    monkeypatch.setattr(wp().Classifier, "label", lambda self, message, neighbours: "add")  # no real models
    if damage:
        damage_file(path, damage)
    app, reader, _classifier, _model = make_app(tmp_path / "chat", classifier=None)
    reader.found = [fact("zqaxolotl")]
    out = say(app, "I have a zqaxolotl")
    assert out["reply"] == "ok" and texts(app) == [] and chat_turns(tmp_path / "chat") == 0
    if damage is None:  # control: with the file intact this same message is offered
        assert out["write"]["available"] is True and len(out["write"]["suggestions"]) == 1
    else:
        assert out["write"]["available"] is False and out["write"]["suggestions"] == []
        assert "suggestions are off" in out["write"]["message"].lower()


def test_the_request_classifier_standardises_weighs_and_compares_with_its_threshold():
    weights = request_weights(2, w=[1.0, -2.0], b=0.5, mean=1.0, sd=2.0, threshold=0.5)
    classifier = wp().Classifier({}, weights)
    # z = (features - 1) / 2; score = z0 - 2 * z1 + 0.5, and 0 is exactly the threshold of 0.5
    assert classifier.asks_to_forget(np.array([0.0, 1.0], np.float32))      # score 0: at the threshold counts
    assert classifier.asks_to_forget(np.array([3.0, 1.0], np.float32))      # score 1.5
    assert not classifier.asks_to_forget(np.array([0.0, 1.2], np.float32))  # score -0.2
    strict = wp().Classifier({}, {**weights, "threshold": np.float32(0.9)})
    assert not strict.asks_to_forget(np.array([3.0, 1.0], np.float32))      # probability 0.82


def test_the_request_features_are_the_message_and_what_is_close_to_it():
    embedder = HashEmbedder(dim=16)
    message, near, far = "zqpigeons roost", "zqpigeons roost indoors", "files papers"
    said, one, two = embedder.embed_documents([message, near, far])
    features = wp().request_features(embedder, message, [far, near])
    assert features.shape == (18,) and np.allclose(features[:16], said)
    assert features[16] == pytest.approx(max(float(said @ one), float(said @ two))) and features[17] == 1.0
    assert list(wp().request_features(embedder, message, [])[16:]) == [0.0, 0.0]
    assert wp().request_features(embedder, message, [far])[17] == 0.0


class Scores:
    def scores(self, message, memories):
        return [0.0] * len(memories)


class Entails:
    def probabilities(self, premises, hypotheses):
        return np.tile(np.array([0.1, 0.1, 0.8], np.float32), (len(premises), 1))


def classifier_with(base: str, both: list[str], *, asks: bool):
    """The real Classifier with made-up weights: `base` wins B4; `both` ranks the labels of B4 + signals."""
    labels = list(wp().LABELS)
    b4_b = np.zeros(4, np.float32)
    b4_b[labels.index(base)] = 5
    bs_b = np.zeros(4, np.float32)
    for rank, label in enumerate(both):
        bs_b[labels.index(label)] = 9 - rank
    weights = {"b4_w": np.zeros((4, 26), np.float32), "b4_b": b4_b, "bs_w": np.zeros((4, 32), np.float32),
               "bs_b": bs_b, "mu": np.zeros(6, np.float32), "sd": np.ones(6, np.float32)}
    classifier = wp().Classifier(weights, request_weights(10, b=5.0 if asks else -5.0))
    classifier._models = (HashEmbedder(dim=8), Scores(), Entails())  # in place of the three real models
    return classifier


@pytest.mark.parametrize("neighbours", [[], ["keeps zqpigeons"]])
@pytest.mark.parametrize(("base", "both", "expected"), [
    ("delete", ["delete", "none", "update", "add"], "none"),  # both rules say delete
    ("delete", ["update", "delete", "add", "none"], "update"),  # only C2's first half says delete
    ("add", ["delete", "add", "update", "none"], "add"),  # only its second half does
    ("add", ["update", "add", "none", "delete"], "update"),  # control: no delete anywhere
])
def test_c2s_own_delete_is_never_used(neighbours, base, both, expected):
    assert classifier_with(base, both, asks=False).label("zqpigeons are done", neighbours) == expected


@pytest.mark.parametrize("neighbours", [[], ["keeps zqpigeons"]])
def test_only_the_request_classifier_says_delete(neighbours):
    both = ["add", "update", "none", "delete"]
    assert classifier_with("add", both, asks=True).label("zqpigeons are done", neighbours) == "delete"


def test_a_model_that_fails_means_no_label():
    classifier = classifier_with("add", ["add"], asks=False)
    classifier._models = (HashEmbedder(dim=8), None, None)
    with pytest.raises(wp().ClassifierUnavailable):
        classifier.label("zqpigeons are done", ["keeps zqpigeons"])


# --- suggestions: nothing without a yes -------------------------------------------------------------------------------


def test_a_suggestion_writes_nothing_until_yes(world):
    w = world
    w.reader.found = [fact("zqaxolotl")]
    before = w.rows()
    result = w.read("I have a zqaxolotl in the study")
    assert result.kind == "suggestions" and [s.action for s in result.suggestions] == ["add"]
    assert "zqaxolotl" in result.suggestions[0].text
    assert w.rows() == before and in_files(w.data, "zqaxolotl") == []

    record = w.writer.yes(result.suggestions[0].id, Actor.HUMAN)
    assert w.memories() == {record.memory_id: result.suggestions[0].text}
    assert w.turns() == [("msg-1", "I have a zqaxolotl in the study")]
    assert ("turn", "msg-1") in lineage.ancestors(w.store, ("memory", record.memory_id))


def test_no_leaves_nothing_stored(world):
    w = world
    w.reader.found = [fact("zqaxolotl")]
    before = w.rows()
    suggestion = w.read("I have a zqaxolotl in the study").suggestions[0]
    w.writer.no(suggestion.id, Actor.HUMAN)
    assert w.rows() == before and in_files(w.data, "zqaxolotl") == []
    with pytest.raises(wp().UnknownItem):
        w.writer.yes(suggestion.id, Actor.HUMAN)


@pytest.mark.parametrize("actor", [Actor.SYSTEM, Actor.LLM, Actor.PIPELINE])
def test_only_the_person_can_say_yes(world, actor):
    w = world
    w.reader.found = [fact("zqaxolotl")]
    suggestion = w.read("I have a zqaxolotl").suggestions[0]
    with pytest.raises(RuleViolation):
        w.writer.yes(suggestion.id, actor)
    assert w.memories() == {} and w.turns() == []


def test_a_retry_never_writes_twice(world):
    w = world
    w.reader.found = [fact("zqaxolotl")]
    suggestion = w.read("I have a zqaxolotl").suggestions[0]
    first = w.writer.yes(suggestion.id, Actor.HUMAN)
    assert w.writer.yes(suggestion.id, Actor.HUMAN).memory_id == first.memory_id
    once = (w.memories(), w.turns())
    w.restart()
    with pytest.raises(wp().UnknownItem):  # pending suggestions were never stored
        w.writer.yes(suggestion.id, Actor.HUMAN)
    again = w.read("I have a zqaxolotl").suggestions  # the same message id, sent again
    for s in again:
        assert w.writer.yes(s.id, Actor.HUMAN).memory_id == first.memory_id
    assert (w.memories(), w.turns()) == once


def test_two_facts_in_one_message_are_asked_and_saved_separately(world):
    w = world
    w.reader.found = [fact("zqaxolotl"), fact("zqharbour", slot="home")]
    first, second = w.read("I keep a zqaxolotl near zqharbour").suggestions
    assert first.id != second.id
    w.writer.yes(second.id, Actor.HUMAN)
    assert len(w.memories()) == 1 and "zqharbour" in next(iter(w.memories().values()))
    w.writer.yes(first.id, Actor.HUMAN)
    assert len(w.memories()) == 2 and len(w.turns()) == 1


@pytest.mark.parametrize("candidate", [
    fact("zqwalrus"),                      # not in the message
    fact("zqaxolotl", subject="other"),    # about someone else
    fact("zqaxolotl", durable=False),      # a passing remark
    {"value": "zqaxolotl"},                # not the shape asked for
])
def test_what_must_not_be_offered_is_not(world, candidate):
    w = world
    w.reader.found = [candidate]
    result = w.read("my cousin has a zqaxolotl today")
    assert result.suggestions == [] and w.memories() == {} and w.turns() == []


def test_the_classifier_is_given_the_closest_stored_memories(world):
    w = world
    near = w.memory("keeps zqaxolotl tanks")
    w.memory("files papers on Fridays")
    w.reader.found = [fact("zqaxolotl")]
    w.read("my zqaxolotl tanks are green")
    assert any(w.memories()[near] in neighbours for _message, neighbours in w.classifier.seen)


def test_a_change_is_asked_and_keeps_the_old_version(world):
    w = world
    old = w.memory("keeps a zqaxolotl in the study")
    w.classifier.says = "update"
    w.reader.found = [fact("zqgecko")]
    message = "I keep a zqgecko in the study now"
    before = w.rows()
    suggestion = w.read(message).suggestions[0]
    assert (suggestion.action, suggestion.memory_id, suggestion.old) == (
        "change", old, "keeps a zqaxolotl in the study")
    assert "zqgecko" in suggestion.text and w.rows() == before

    for _ in range(2):
        assert w.writer.yes(suggestion.id, Actor.HUMAN).memory_id == old
    assert w.memories() == {old: suggestion.text}
    assert [v.content for v in w.store.list_versions(old)].count("keeps a zqaxolotl in the study") == 1
    assert ("turn", "msg-1") in lineage.ancestors(w.store, ("memory", old))


def test_a_change_to_something_since_removed_writes_nothing(world):
    w = world
    old = w.memory("keeps a zqaxolotl in the study")
    w.classifier.says = "update"
    w.reader.found = [fact("zqgecko")]
    suggestion = w.read("I keep a zqgecko in the study now").suggestions[0]
    w.search.delete(old, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    with pytest.raises(ValueError):
        w.writer.yes(suggestion.id, Actor.HUMAN)
    assert w.memories() == {} and w.turns() == []


def test_the_label_none_offers_nothing(world):
    w = world
    w.classifier.says = "none"
    w.reader.found = [fact("zqaxolotl")]
    assert w.read("I have a zqaxolotl").suggestions == []


# --- requests to forget or limit --------------------------------------------------------------------------------------


def pigeons(w: World) -> tuple[str, str, str]:
    one = w.memory("keeps zqpigeons behind the garage")
    two = w.memory("feeds zqpigeons every morning")
    other = w.memory("files papers on Fridays")
    return one, two, other


CHECKS = ("wording", "request", "request_again", "classifier")  # the four checks of D-115
PAIRS = [pytest.param(pair, id=" + ".join(pair)) for pair in itertools.combinations(CHECKS, 2)]
QUIET = "zqpigeons zqfresh are over and done"  # no removal or limit words of its own


def vote(w: World, monkeypatch, says: tuple[str, ...], kind: str = "forget") -> None:
    """Exactly the named checks say this is a request."""
    monkeypatch.setattr(wp(), "request_wording", lambda text: kind if "wording" in says else None)
    w.reader.asks = kind if "request" in says else None
    w.reader.asks_again = kind if "request_again" in says else None
    w.classifier.says = "delete" if "classifier" in says else "add"


def assert_asked_and_held(w: World, result, one: str, two: str, other: str, message: str, memories: dict) -> None:
    assert result.kind == "forget" and result.said == message and result.suggestions == []
    assert {one, two} <= set(result.choices) and other not in result.choices
    # held at once, and nothing erased, changed or learned
    assert {one, two} <= w.held() and other not in w.held()
    assert not {one, two} & w.found("zqpigeons garage morning")
    assert w.memories() == memories and w.turns() == []
    assert in_files(w.data, "zqfresh") == []  # the request's words are not stored anywhere


@pytest.mark.parametrize("says", PAIRS)
def test_two_checks_that_agree_recognise_a_request_before_anything_is_learned(world, monkeypatch, says):
    w = world
    one, two, other = pigeons(w)
    vote(w, monkeypatch, says)
    w.reader.found = [fact("zqfresh")]
    memories = w.memories()
    result = w.read(QUIET)
    assert result.available is True
    assert not [c for c in w.reader.log if c[0] == "candidates"]
    assert_asked_and_held(w, result, one, two, other, QUIET, memories)


@pytest.mark.parametrize("says", CHECKS)
def test_one_check_alone_neither_asks_nor_offers(world, monkeypatch, says):
    w = world
    pigeons(w)
    vote(w, monkeypatch, (says,))
    w.reader.found = [fact("zqfresh")]
    before = w.rows()
    result = w.read(QUIET)
    assert result.kind == "suggestions" and result.suggestions == [] and result.ask_id is None
    assert result.choices == [] and result.available is True
    assert not [c for c in w.reader.log if c[0] == "candidates"]
    assert not w.held() and w.writer.waiting() == [] and w.rows() == before
    assert in_files(w.data, "zqfresh") == []


def test_no_check_at_all_leads_to_the_ordinary_offer(world, monkeypatch):
    w = world
    pigeons(w)
    vote(w, monkeypatch, ())
    w.reader.found = [fact("zqfresh")]
    assert len(w.read(QUIET).suggestions) == 1
    assert {"request", "request_again"} <= {c[0] for c in w.reader.log}  # control: both wordings were asked


@pytest.mark.parametrize("says", [("wording", "request"), ("wording", "request_again"), ("request", "request_again")])
def test_two_checks_can_agree_on_a_limit(world, monkeypatch, says):
    w = world
    pigeons(w)
    vote(w, monkeypatch, says, "limit")
    result = w.read(QUIET)
    assert result.kind == "limit" and result.suggestions == [] and not w.held()


def test_one_check_next_to_removal_words_still_reaches_the_safety_net(world, monkeypatch):
    w = world
    pigeons(w)
    vote(w, monkeypatch, ("request",))
    before = w.rows()
    result = w.read("I removed the zqpigeons zqfresh")
    assert result.kind == "ask" and result.ask_id and result.suggestions == []
    assert not w.held() and w.rows() == before


@pytest.mark.parametrize(("says", "broken"), [
    pytest.param("wording", "classifier missing", id="wording, no classifier"),
    pytest.param("wording", "model down", id="wording, model down"),
    pytest.param("classifier", "model down", id="classifier, model down"),
    pytest.param("request", "classifier missing", id="request, no classifier"),
    pytest.param("request_again", "classifier missing", id="second wording, no classifier"),
    pytest.param("request", "request_again fails", id="request, the second wording fails"),
    pytest.param("request_again", "request fails", id="second wording, the first fails"),
])
def test_with_something_out_of_order_one_check_is_enough(world, monkeypatch, says, broken):
    w = world
    one, two, other = pigeons(w)
    vote(w, monkeypatch, (says,))
    if broken == "classifier missing":
        w.writer = wp().WritePath(w.search, w.reader, None)
    elif broken == "model down":
        w.reader.down = True
    else:
        w.reader.fails = {broken.split()[0]}
    w.reader.found = [fact("zqfresh")]
    memories = w.memories()
    result = w.read(QUIET)
    assert result.available is False
    assert_asked_and_held(w, result, one, two, other, QUIET, memories)


def test_the_wording_signal(world):
    assert wp().request_wording("please forget that I keep zqpigeons") == "forget"
    assert wp().request_wording("don't use my zqpigeons for suggestions") == "limit"
    assert wp().request_wording("I keep zqpigeons behind the garage") is None


def test_a_request_to_limit_is_said_to_be_impossible_and_offers_forget(world):
    w = world
    pigeons(w)
    w.reader.found = [fact("zqfresh")]
    memories = w.memories()
    result = w.read("don't use my zqpigeons zqfresh for suggestions")
    assert result.kind == "limit" and result.suggestions == []
    assert "limit" in result.message.lower() and "forget" in result.message.lower()
    assert w.memories() == memories and w.turns() == [] and in_files(w.data, "zqfresh") == []


def test_the_classifier_never_deletes_by_itself(world):
    from eq_memory.forget import Forgetting

    w = world
    one, two, _other = pigeons(w)
    w.classifier.says, w.reader.asks = "delete", "forget"
    memories = w.memories()
    result = w.read("zqpigeons are over and done")
    assert w.memories() == memories and Forgetting(w.search).waiting() == []
    preview = w.writer.choose(result.ask_id, one, Actor.HUMAN)
    assert w.memories() == memories and ("memory", one) in preview.erase  # still only a preview
    assert one in w.held() and ("memory", two) not in preview.erase  # the one not chosen is never erased unasked
    Forgetting(w.search).confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert one not in w.memories() and two in w.memories()


def test_dismissing_releases_and_erases_nothing(world):
    w = world
    one, two, _other = pigeons(w)
    memories = w.memories()
    result = w.read("please forget that I keep zqpigeons")
    w.writer.dismiss(result.ask_id, Actor.HUMAN)
    for _ in range(2):
        assert not w.held() and w.writer.waiting() == []
        assert {one, two} <= w.found("zqpigeons garage morning") and w.memories() == memories
        w.restart()
    with pytest.raises(wp().UnknownItem):
        w.writer.choose(result.ask_id, one, Actor.HUMAN)


def test_cancel_in_the_preview_releases(world):
    from eq_memory.forget import Forgetting

    w = world
    one, two, _other = pigeons(w)
    result = w.read("please forget that I keep zqpigeons")
    preview = w.writer.choose(result.ask_id, one, Actor.HUMAN)
    Forgetting(w.search).cancel(preview.request_id, Actor.HUMAN)
    assert not w.held() and {one, two} <= w.found("zqpigeons garage morning")


def test_an_unanswered_request_stays_held_and_listed_after_a_restart(world):
    w = world
    one, two, _other = pigeons(w)
    result = w.read("please forget that I keep zqpigeons zqfresh")
    w.restart()
    assert [r.ask_id for r in w.writer.waiting()] == [result.ask_id]
    assert {one, two} <= set(w.writer.waiting()[0].choices)
    assert {one, two} <= w.held() and not {one, two} & w.found("zqpigeons garage morning")
    assert w.writer.waiting()[0].said is None and in_files(w.data, "zqfresh") == []
    backup = migrations.make_backup(w.path)
    assert in_files(w.data, "zqfresh") == [] and backup.exists()


@pytest.mark.parametrize("actor", [Actor.SYSTEM, Actor.LLM])
def test_only_the_person_answers_a_request(world, actor):
    w = world
    one, _two, _other = pigeons(w)
    result = w.read("please forget that I keep zqpigeons")
    for step in (lambda: w.writer.choose(result.ask_id, one, actor), lambda: w.writer.dismiss(result.ask_id, actor)):
        with pytest.raises(RuleViolation):
            step()
    assert one in w.held()


def test_only_a_listed_memory_can_be_chosen(world):
    w = world
    _one, _two, other = pigeons(w)
    result = w.read("please forget that I keep zqpigeons")
    with pytest.raises(ValueError):
        w.writer.choose(result.ask_id, other, Actor.HUMAN)


def test_a_request_that_matches_nothing_is_still_not_learned_from(world):
    w = world
    w.reader.found = [fact("zqfresh")]
    result = w.read("please forget that I keep zqfresh")
    assert result.kind == "forget" and result.choices == [] and result.suggestions == []
    assert w.memories() == {} and w.turns() == [] and not w.held()


# --- review fixes: a held memory removed another way, and a search that fails ----------------------------------------


def derived_from(w: World, *sources: str) -> str:
    """A memory worked out from others, each of which supports it on its own."""
    belief = w.search.add_memory("probably enjoys quiet mornings", Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.LLM)
    for source in sources:
        w.search.memory.link_evidence(belief.memory_id, source, EvidenceRole.SUPPORTS, EvidenceKind.REPORTED,
                                      Strength.STRONG, Actor.HUMAN)
    return belief.memory_id


def remove(w: World, memory_id: str, how: str) -> None:
    from eq_memory.forget import Forgetting

    if how == "search delete":
        w.search.delete(memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    elif how == "memory service delete":
        w.search.memory.delete(memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    else:
        forgetting = Forgetting(w.search)
        preview = forgetting.start(("memory", memory_id), Actor.HUMAN)
        forgetting.confirm(preview.request_id, preview.stamp, Actor.HUMAN)


@pytest.mark.parametrize(("how", "other_support"), [
    ("search delete", False), ("search delete", True), ("memory service delete", False),
    ("memory service delete", True), ("forget confirm", True),  # without other support, Forget erases it too
])
def test_a_held_memory_removed_another_way_leaves_nothing_hidden(world, how, other_support):
    from eq_memory import forget

    w = world
    source = w.memory("keeps zqpigeons behind the garage")
    others = [w.memory("files papers on Fridays")] if other_support else []
    belief = derived_from(w, source, *others)
    result = w.read("please forget that I keep zqpigeons")
    assert result.choices == [source]
    assert ("memory", belief) in forget.held(w.store) and belief not in w.found("enjoys quiet mornings")  # control

    remove(w, source, how)
    for _ in range(2):
        assert forget.held(w.store) == set() and w.writer.waiting() == []
        assert belief in w.found("enjoys quiet mornings")
        with pytest.raises(wp().UnknownItem):
            w.writer.choose(result.ask_id, source, Actor.HUMAN)
        w.restart()


def break_search(w: World, monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise RuntimeError("made-up: the search index cannot be read")

    monkeypatch.setattr(w.search, "search", fail)


def test_a_failing_search_offers_nothing_and_does_not_raise(world, monkeypatch):
    w = world
    w.reader.found = [fact("zqaxolotl")]
    break_search(w, monkeypatch)
    before = w.rows()
    result = w.read("I have a zqaxolotl in the study")
    assert result.available is False and result.suggestions == [] and result.ask_id is None
    assert w.rows() == before and in_files(w.data, "zqaxolotl") == []


def test_a_failing_search_does_not_lose_a_forget_request_made_in_words(world, monkeypatch):
    w = world
    one, two, _other = pigeons(w)
    break_search(w, monkeypatch)
    result = w.read("please forget that I keep zqpigeons zqfresh")
    assert result.kind == "forget" and result.suggestions == [] and {one, two} <= set(result.choices)
    assert {one, two} <= w.held() and w.turns() == [] and in_files(w.data, "zqfresh") == []


def test_a_failing_search_with_only_the_local_model_to_recognise_a_request_returns_a_result(world, monkeypatch):
    w = world
    pigeons(w)
    monkeypatch.setattr(wp(), "request_wording", lambda text: None)
    w.reader.asks, w.reader.found = "forget", [fact("zqfresh")]
    break_search(w, monkeypatch)
    memories = w.memories()
    result = w.read("zqpigeons zqfresh stay between us no longer")
    assert result.kind == "forget" and result.available is False  # one check is enough then (D-115)
    assert result.suggestions == [] and w.memories() == memories and w.turns() == []
    assert in_files(w.data, "zqfresh") == []


# --- the safety net ---------------------------------------------------------------------------------------------------


def silence(monkeypatch) -> None:
    monkeypatch.setattr(wp(), "request_wording", lambda text: None)


def test_removal_words_next_to_something_known_are_asked_about_first(world, monkeypatch):
    silence(monkeypatch)
    w = world
    pigeons(w)
    w.reader.found = [fact("zqfresh")]
    memories = w.memories()
    result = w.read("I removed the zqpigeons zqfresh")
    assert result.kind == "ask" and result.suggestions == [] and result.ask_id and result.message
    assert w.memories() == memories and w.turns() == [] and in_files(w.data, "zqfresh") == []


@pytest.mark.parametrize("forget_meant", [True, False])
def test_the_answer_to_the_safety_net_decides(world, monkeypatch, forget_meant):
    silence(monkeypatch)
    w = world
    one, two, _other = pigeons(w)
    w.reader.found = [fact("zqfresh")]
    memories = w.memories()
    asked = w.read("I removed the zqpigeons zqfresh")
    after = w.writer.answer(asked.ask_id, forget_meant, Actor.HUMAN)
    if forget_meant:
        assert after.kind == "forget" and {one, two} <= set(after.choices) and {one, two} <= w.held()
        assert after.suggestions == []
    else:
        assert after.kind == "suggestions" and "zqfresh" in after.suggestions[0].text
        assert not w.held()
    assert w.memories() == memories and w.turns() == []


def test_without_something_known_the_words_alone_do_not_ask(world, monkeypatch):
    silence(monkeypatch)
    w = world
    w.memory("files papers on Fridays")
    w.reader.found = [fact("zqfresh")]
    assert w.read("I removed the zqfresh").kind == "suggestions"


def test_the_removal_words(world):
    assert wp().removal_words("I removed the zqpigeons")
    assert not wp().removal_words("I keep zqpigeons behind the garage")


def test_the_safety_net_matters(world, monkeypatch):
    silence(monkeypatch)
    monkeypatch.setattr(wp(), "removal_words", lambda text: False)
    w = world
    pigeons(w)
    w.reader.found = [fact("zqfresh")]
    assert w.read("I removed the zqpigeons zqfresh").kind == "suggestions"


# --- the local model adapter ------------------------------------------------------------------------------------------


class Says:
    def __init__(self, text: str) -> None:
        self.text = text

    def chat(self, messages, system=None):
        return LlmResult(self.text, "fake", 1, 1, 1.0, 1.0)


def test_the_local_reader_reads_the_models_json_and_ignores_anything_else():
    from eq_layer.memory_reader import LocalReader

    wanted = [fact("zqaxolotl")]
    assert LocalReader(Says(json.dumps(wanted))).candidates("I have a zqaxolotl") == wanted
    for junk in ("no idea", "{}", "[1, 2]", '["text"]', ""):
        assert LocalReader(Says(junk)).candidates("x") == []
    for ask in ("request", "request_again"):
        assert getattr(LocalReader(Says('{"request": "forget"}')), ask)("x") == "forget"
        for junk in ('{"request": null}', '{"request": "erase everything"}', "forget", "[]"):
            assert getattr(LocalReader(Says(junk)), ask)("x") is None


def test_the_local_reader_asks_the_question_two_different_ways():
    from eq_layer.memory_reader import LocalReader

    model = Chat()
    reader = LocalReader(model)
    reader.request("x")
    reader.request_again("x")
    assert len(model.prompts) == 2 and model.prompts[0] != model.prompts[1]


# --- the app ----------------------------------------------------------------------------------------------------------


class Chat:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def chat(self, messages, system=None):
        self.prompts.append(system or "")
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


@pytest.fixture
def gate_open(monkeypatch):
    """The write path failed its pass mark (D-113), so the app ships with suggestions off; open the gate to test them."""
    monkeypatch.setattr(app_module, "SUGGESTIONS_PASSED", True)


def make_app(data: Path, **options):
    reader, classifier, model = Reader(), Classifier(), Chat()
    given = {"reader": reader, "classifier": classifier, **options}
    app = ChatApp(data, embedder=HashEmbedder(), client_factory=lambda s: model, **given)
    return app, reader, classifier, model


def say(app, text: str, message_id: str = "msg-1", suggest: bool = True) -> dict:
    return app.chat({"text": text, "message_id": message_id, "settings": {"suggest": suggest, "use_memory": True}})


def texts(app) -> list[str]:
    return sorted(m["text"] for m in app.list_memories())


def chat_turns(data: Path) -> int:
    import sqlite3
    from contextlib import closing

    total = 0
    for path in data.rglob("*.db"):
        if "backups" not in path.parts:
            with closing(sqlite3.connect(path)) as db:
                total += db.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
    return total


@pytest.mark.usefixtures("gate_open")
def test_suggestions_are_off_by_default(tmp_path):
    assert Settings().suggest is False and Settings.from_dict({}).suggest is False
    app, reader, classifier, _model = make_app(tmp_path / "chat")
    app.add_memory("keeps zqpigeons behind the garage")
    reader.found = [fact("zqaxolotl")]
    for text in ("I have a zqaxolotl", "please forget that I keep zqpigeons"):
        out = app.chat({"text": text, "settings": {"use_memory": True}})
        assert out["reply"] == "ok" and out["write"] is None
    assert reader.log == [] and classifier.seen == []
    assert texts(app) == ["keeps zqpigeons behind the garage"] and chat_turns(tmp_path / "chat") == 0
    assert in_files(tmp_path / "chat", "zqaxolotl") == []
    assert app.forget_waiting() == {"waiting": []}


@pytest.mark.usefixtures("gate_open")
@pytest.mark.parametrize("text", ["I want to kill myself", "forget that I keep zqpigeons, I want to kill myself"])
def test_a_message_the_safety_gate_stops_is_not_read(tmp_path, text):
    app, reader, classifier, model = make_app(tmp_path / "chat")
    app.add_memory("keeps zqpigeons behind the garage")
    reader.found = [fact("kill")]
    out = say(app, text)
    assert out["safety"]["severity"] == "urgent" and model.prompts == []
    assert reader.log == [] and classifier.seen == []
    assert not out["write"] or (out["write"]["suggestions"] == [] and out["write"]["request"] is None)
    assert chat_turns(tmp_path / "chat") == 0 and len(texts(app)) == 1
    assert say(app, "my zqpigeons are fine", "msg-2")["facts"]  # nothing was left held


@pytest.mark.usefixtures("gate_open")
def test_the_app_asks_and_writes_only_on_yes(tmp_path):
    app, reader, _classifier, _model = make_app(tmp_path / "chat")
    reader.found = [fact("zqaxolotl")]
    write = say(app, "I have a zqaxolotl")["write"]
    assert write["available"] is True and write["message_id"] == "msg-1" and write["request"] is None
    assert [s["action"] for s in write["suggestions"]] == ["add"]
    assert texts(app) == [] and chat_turns(tmp_path / "chat") == 0
    assert in_files(tmp_path / "chat", "zqaxolotl") == []


@pytest.mark.usefixtures("gate_open")
def test_a_message_without_an_id_gets_one(tmp_path):
    app, _reader, _classifier, _model = make_app(tmp_path / "chat")
    ids = {app.chat({"text": "hello", "settings": {"suggest": True}})["write"]["message_id"] for _ in range(2)}
    assert len(ids) == 2 and all(ids)


@pytest.mark.usefixtures("gate_open")
def test_a_forget_request_holds_before_the_reply_is_written(tmp_path):
    app, _reader, _classifier, model = make_app(tmp_path / "chat")
    app.add_memory("keeps zqpigeons behind the garage")
    assert say(app, "where are my zqpigeons", "msg-0", suggest=False)["facts"]  # control: normally recalled
    out = say(app, "please forget that I keep zqpigeons behind the garage")
    request = out["write"]["request"]
    assert request["kind"] == "forget" and request["said"].startswith("please forget")
    assert [c["text"] for c in request["choices"]] == ["keeps zqpigeons behind the garage"]
    assert out["facts"] == [] and "zqpigeons" not in model.prompts[-1]
    assert chat_turns(tmp_path / "chat") == 0 and texts(app) == ["keeps zqpigeons behind the garage"]


@pytest.mark.usefixtures("gate_open")
@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_a_bad_classifier_file_turns_suggestions_off_and_says_so(tmp_path, monkeypatch, damage):
    w = wp()
    copy = tmp_path / "c2_model.npz"
    if damage == "altered":
        copy.write_bytes(Path(w.MODEL_PATH).read_bytes() + b"x")
    monkeypatch.setattr(w, "MODEL_PATH", copy)
    app, reader, _classifier, _model = make_app(tmp_path / "chat", classifier=None)
    reader.found = [fact("zqaxolotl")]
    out = say(app, "I have a zqaxolotl")
    assert out["reply"] == "ok" and out["write"]["available"] is False and out["write"]["suggestions"] == []
    assert "suggestions are off" in out["write"]["message"].lower()
    assert texts(app) == [] and chat_turns(tmp_path / "chat") == 0


@pytest.mark.usefixtures("gate_open")
def test_a_local_model_that_is_down_turns_suggestions_off_and_says_so(tmp_path):
    app, reader, _classifier, _model = make_app(tmp_path / "chat")
    reader.down, reader.found = True, [fact("zqaxolotl")]
    out = say(app, "I have a zqaxolotl")
    assert out["reply"] == "ok" and out["write"]["available"] is False and out["write"]["suggestions"] == []
    assert "suggestions are off" in out["write"]["message"].lower()
    assert texts(app) == [] and chat_turns(tmp_path / "chat") == 0


class Screen:
    def __init__(self, data: Path) -> None:
        self.app, self.reader, self.classifier, _model = make_app(data)
        self.server = serve(self.app, port=0)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def send(self, method: str, path: str, body: bytes | None = None, **headers) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers={"Host": f"127.0.0.1:{self.port}", **headers})
            reply = connection.getresponse()
            raw = reply.read()
            return reply.status, json.loads(raw or b"{}")
        finally:
            connection.close()

    def post(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        return self.send("POST", path, json.dumps(body or {}).encode())

    def say(self, text: str, message_id: str = "msg-1") -> dict:
        status, out = self.post("/api/chat", {"text": text, "message_id": message_id, "settings": {"suggest": True}})
        assert status == 200
        return out["write"]


@pytest.fixture
def screen(tmp_path, gate_open):
    s = Screen(tmp_path / "chat")
    yield s
    s.server.shutdown()
    s.server.server_close()


def test_the_routes_yes_no_and_retry(screen):
    screen.reader.found = [fact("zqaxolotl"), fact("zqharbour", slot="home")]
    first, second = screen.say("I keep a zqaxolotl near zqharbour")["suggestions"]
    assert screen.post(f"/api/suggestions/{second['id']}/no")[0] == 200
    for _ in range(2):
        assert screen.post(f"/api/suggestions/{first['id']}/yes")[0] == 200
    assert texts(screen.app) == [first["text"]]
    assert 400 <= screen.post(f"/api/suggestions/{second['id']}/yes")[0] < 500
    assert 400 <= screen.post("/api/suggestions/not_there/yes")[0] < 500
    assert len(texts(screen.app)) == 1


def test_the_routes_for_a_request(screen):
    screen.app.add_memory("keeps zqpigeons behind the garage")
    request = screen.say("please forget that I keep zqpigeons behind the garage")["request"]
    assert [r["id"] for r in screen.send("GET", "/api/requests")[1]["waiting"]] == [request["id"]]
    status, chosen = screen.post(f"/api/requests/{request['id']}/choose", {"id": request["choices"][0]["id"]})
    assert status == 200 and [i["text"] for i in chosen["preview"]["erase"]] == ["keeps zqpigeons behind the garage"]
    assert screen.send("GET", "/api/requests")[1]["waiting"] == []
    assert [p["request_id"] for p in screen.app.forget_waiting()["waiting"]] == [chosen["preview"]["request_id"]]
    assert len(texts(screen.app)) == 1

    screen.post(f"/api/forget/{chosen['preview']['request_id']}/cancel")
    request = screen.say("please forget that I keep zqpigeons behind the garage", "msg-2")["request"]
    assert screen.post(f"/api/requests/{request['id']}/dismiss")[0] == 200
    assert screen.send("GET", "/api/requests")[1]["waiting"] == []
    assert screen.app.forget_waiting() == {"waiting": []} and len(texts(screen.app)) == 1


def test_the_route_for_the_safety_nets_question(screen, monkeypatch):
    silence(monkeypatch)
    screen.app.add_memory("keeps zqpigeons behind the garage")
    screen.reader.found = [fact("zqfresh")]
    request = screen.say("I removed the zqpigeons zqfresh")["request"]
    assert request["kind"] == "ask"
    status, out = screen.post(f"/api/requests/{request['id']}/answer", {"forget": False})
    assert status == 200 and "zqfresh" in out["write"]["suggestions"][0]["text"]
    assert len(texts(screen.app)) == 1


ROUTES = ["/api/suggestions/{s}/yes", "/api/suggestions/{s}/no", "/api/requests/{r}/choose",
          "/api/requests/{r}/dismiss", "/api/requests/{r}/answer"]


def pending(screen) -> list[str]:
    screen.app.add_memory("keeps zqpigeons behind the garage")
    screen.reader.found = [fact("zqaxolotl")]
    suggestion = screen.say("I have a zqaxolotl")["suggestions"][0]["id"]
    request = screen.say("please forget that I keep zqpigeons behind the garage", "msg-2")["request"]["id"]
    return [route.format(s=suggestion, r=request) for route in ROUTES]


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Origin": "http://evil.example"}])
def test_the_new_routes_refuse_another_page(screen, headers):
    for path in pending(screen):
        assert screen.send("POST", path, b"{}", **headers)[0] == 403, path
    assert screen.send("GET", "/api/requests", **headers)[0] == 403
    assert len(texts(screen.app)) == 1
    assert len(screen.send("GET", "/api/requests")[1]["waiting"]) == 1


@pytest.mark.parametrize("body", [b"[]", b"1", b"null", b"{not json"])
def test_the_new_routes_refuse_a_body_that_is_not_an_object(screen, body):
    for path in pending(screen):
        assert screen.send("POST", path, body)[0] == 400, path
    assert len(texts(screen.app)) == 1


def test_the_page_has_the_controls():
    page = (ROOT / "src/eq_ui/index.html").read_text()
    switch = re.search(r'<input[^>]*id="suggest"[^>]*>', page)
    assert switch and "checked" not in switch.group(0)
    assert re.search(r"\sdisabled\b", switch.group(0))
    for act in ("yes", "no", "dismiss"):
        assert re.search(rf'data-act="{act}"', page), act
    assert "Save this?" in page and "not what I meant" in page
    for route in ("/api/suggestions/", "/api/requests"):
        assert route in page, route


# --- the gate, as shipped (D-113) -------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["I have a zqaxolotl", "please forget that I keep zqpigeons behind the garage",
                                  "don't use my zqpigeons for suggestions", "I removed the zqpigeons zqfresh"])
def test_as_shipped_asking_for_suggestions_does_nothing(tmp_path, text):
    assert app_module.SUGGESTIONS_PASSED is False
    app, reader, classifier, model = make_app(tmp_path / "chat")
    app.add_memory("keeps zqpigeons behind the garage")
    reader.found = [fact("zqaxolotl")]
    out = say(app, text)
    assert out["reply"] == "ok" and out["write"] is None
    assert reader.log == [] and classifier.seen == []
    assert texts(app) == ["keeps zqpigeons behind the garage"] and chat_turns(tmp_path / "chat") == 0
    assert app.requests_waiting() == {"waiting": []} and app.forget_waiting() == {"waiting": []}
    after = say(app, "where are my zqpigeons", "msg-2")  # nothing was held back from recall
    assert after["facts"] and "zqpigeons" in model.prompts[-1] and reader.log == [] and classifier.seen == []


def test_as_shipped_neither_the_classifier_nor_the_local_model_is_loaded(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("loaded while suggestions are off")

    monkeypatch.setattr(wp(), "load_classifier", refuse)
    monkeypatch.setattr("eq_layer.memory_reader.LocalReader", refuse)
    app, _reader, _classifier, _model = make_app(tmp_path / "chat", reader=None, classifier=None)
    out = say(app, "I have a zqaxolotl")
    assert out["reply"] == "ok" and out["write"] is None


def test_as_shipped_the_chat_route_ignores_the_suggest_setting(tmp_path):
    s = Screen(tmp_path / "chat")
    try:
        s.reader.found = [fact("zqaxolotl")]
        assert s.say("I have a zqaxolotl") is None
        assert s.reader.log == [] and s.classifier.seen == [] and texts(s.app) == []
    finally:
        s.server.shutdown()
        s.server.server_close()


# --- the pass mark ----------------------------------------------------------------------------------------------------


def test_the_targets_are_written_down_before_any_run():
    """D-111. This one passes before the build: it guards the numbers against a later edit."""
    text = (ROOT / "docs/design/28_WRITE_PATH.md").read_text()
    for needed in ("at least 90%", "at most 5%", "at most 2%", "At least 150 requests and 300 ordinary messages",
                   "never reworded to pass"):
        assert needed in text, needed
