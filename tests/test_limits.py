"""Acceptance tests for T-S3-09 (limits on how memories are used), written before the implementation (D-097).

Author: test-author-lineage, who writes no implementation. Sources: docs/design/31_LIMITS.md, design 27 section 7 and
the task's acceptance criteria. All sentences and names are made up. The interface is the one in design 31. The server
endpoints and the screen are not specified, so they are not tested.

ASSUMED where design 31 is silent:
- A refused `add`, `remove` or `remove_item` raises MemoryError_ (RuleViolation, NotFound) or ValueError.
- The memory a limit was made from is covered by it, also when the typed subject does not match its words.
- A limit survives a restart and a cancelled Forget.
- The subject is compared with memories as two documents (`embed_documents`), as measured; a question with
  `embed_query`. The fake embedder answers both alike, so this only matters to the real-model tests.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_lineage import World, raw_hits
from test_write_path import Classifier, Reader, fact

from eq_layer.llm import LlmResult
from eq_memory import forget, lineage, migrations
from eq_memory.consolidate import Consolidator
from eq_memory.delete import Deletion
from eq_memory.embedding import DEFAULT_MODEL, HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    MemoryError_,
    Namespace,
    RuleViolation,
    SourceType,
    Status,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.writepath import WritePath
from eq_ui.app import ChatApp
from eq_ui.server import serve

ALL = frozenset({"raise", "advice", "training"})
NONE: frozenset[str] = frozenset()
WHY = DeleteReason.USER_REQUESTED
REFUSED = (MemoryError_, ValueError)
NOT_PEOPLE = [Actor.SYSTEM, Actor.LLM, Actor.PIPELINE]


def mod():
    from eq_memory import limits

    return limits


class Table(HashEmbedder):
    """The hashing embedder, except for texts given a vector of their own, so that a closeness can be exact."""

    def __init__(self) -> None:
        super().__init__()
        self.table: dict[str, np.ndarray] = {}

    def near(self, text: str, cosine: float, *, anchor: str) -> None:
        """Give `anchor` one direction and `text` a vector at exactly this cosine to it."""
        a, b = np.zeros(self.dim, np.float32), np.zeros(self.dim, np.float32)
        a[0] = 1.0
        b[0], b[1] = cosine, float(np.sqrt(1 - cosine**2))
        self.table[anchor], self.table[text] = a, b

    def embed_documents(self, texts):
        out = super().embed_documents(texts)
        for i, text in enumerate(texts):
            if text in self.table:
                out[i] = self.table[text]
        return out

    def embed_query(self, text):
        return self.table.get(text, super().embed_query(text))


class Made(World):
    def open(self) -> None:
        super().open()
        self.embedder = getattr(self, "embedder", Table())
        self.search.embedder = self.embedder


@pytest.fixture
def world(tmp_path):
    w = Made(tmp_path / "data")
    yield w
    w.close()


def add(w: World, text: str, *, by: SourceType = SourceType.USER, **options) -> str:
    return w.search.add_memory(text, Kind.EPISODIC, by, Actor.HUMAN, **options).memory_id


def limits(w: World):
    return mod().Limits(w.search)


def limit(w: World, subject: str, *uses: str, memory_id: str | None = None):
    return limits(w).add(subject, set(uses) or set(ALL), Actor.HUMAN, memory_id=memory_id)


def blocked(w: World, ident: str, kind: str = "memory") -> frozenset[str]:
    return limits(w).blocked((kind, ident))


def found(w: World, query: str = "anything", purpose="unset", **options) -> set[str]:
    if purpose != "unset":
        options["purpose"] = purpose
    options.setdefault("user_initiated", True)  # so that only limits, not the older flag rules, leave things out
    return {h.record.memory_id for h in w.search.search(query, k=50, **options)}


def built_on(w: World, text: str, *sources: str) -> str:
    """A memory worked out from others; each supports it on its own."""
    belief = add(w, text, by=SourceType.AI_INFERENCE)
    for source in sources:
        w.supports(("memory", belief), ("memory", source))
    return belief


# --- a limit names what and which use ---------------------------------------------------------------------------------


def test_the_numbers_are_the_measured_ones():
    m = mod()
    assert (tuple(m.USES), m.MATCH_AT, m.ASKED_AT) == (("raise", "advice", "training"), 0.48, 0.55)


def test_a_limit_says_what_and_which_use_and_lists_oldest_first(world):
    w = world
    memory = add(w, "works at zqnorthwind")
    first = limit(w, "zqharbour", "advice")
    w.clock[0] += 1000
    second = limit(w, "zqorchard", "raise", "training", memory_id=memory)
    assert (first.subject, first.uses, first.source_memory) == ("zqharbour", frozenset({"advice"}), None)
    assert (second.subject, second.uses, second.source_memory) == ("zqorchard", frozenset({"raise", "training"}), memory)
    assert isinstance(first.uses, frozenset) and first.limit_id != second.limit_id
    for _ in range(2):
        assert [x.limit_id for x in limits(w).list()] == [first.limit_id, second.limit_id]
        assert limits(w).list()[0].created_at <= limits(w).list()[1].created_at
        w.restart()


def test_a_limit_from_a_memory_without_a_typed_subject_uses_its_words(world):
    w = world
    memory = add(w, "works at zqnorthwind")
    made = limits(w).add("", {"advice"}, Actor.HUMAN, memory_id=memory)
    assert made.subject == "works at zqnorthwind" and made.source_memory == memory
    assert blocked(w, memory) == frozenset({"advice"})


@pytest.mark.parametrize("actor", NOT_PEOPLE)
def test_only_the_person_adds_or_removes(world, actor):
    w = world
    made = limit(w, "zqharbour")
    for step in (lambda: limits(w).add("zqorchard", {"raise"}, actor), lambda: limits(w).remove(made.limit_id, actor)):
        with pytest.raises(RuleViolation):
            step()
    assert [x.limit_id for x in limits(w).list()] == [made.limit_id]


@pytest.mark.parametrize(("subject", "uses"), [
    ("", {"raise"}), ("   ", {"raise"}), ("zqharbour", set()), ("zqharbour", {"gossip"}),
    ("zqharbour", {"raise", "gossip"}), ("what I do with my", {"raise"}),
], ids=["no subject", "blank", "no use", "unknown use", "one unknown use", "only common words"])
def test_a_rule_that_says_nothing_is_refused(world, subject, uses):
    with pytest.raises(RuleViolation):
        limits(world).add(subject, uses, Actor.HUMAN)
    assert limits(world).list() == []


def test_a_limit_cannot_be_made_from_a_memory_that_is_not_there(world):
    with pytest.raises(REFUSED):
        limits(world).add("zqharbour", {"raise"}, Actor.HUMAN, memory_id="mem_madeup")
    assert limits(world).list() == []


def test_removing_a_rule_lifts_only_that_rule(world):
    w = world
    memory = add(w, "walks by zqharbour and zqorchard")
    one, _two = limit(w, "zqharbour", "advice"), limit(w, "zqorchard", "raise")
    assert blocked(w, memory) == frozenset({"advice", "raise"})
    limits(w).remove(one.limit_id, Actor.HUMAN)
    assert blocked(w, memory) == frozenset({"raise"}) and len(limits(w).list()) == 1
    with pytest.raises(REFUSED):
        limits(w).remove(one.limit_id, Actor.HUMAN)


def test_the_audit_names_the_limit_and_never_the_subject(world):
    w = world
    made = limit(w, "zqharbour")
    limits(w).remove(made.limit_id, Actor.HUMAN)
    rows = repr([tuple(r) for r in w.db.execute("SELECT * FROM audit_log")])
    assert made.limit_id in rows and "zqharbour" not in rows


def test_the_subject_column_is_registered_as_content(world):
    columns = [r[1] for r in world.db.execute("PRAGMA table_info(use_limits)")]
    assert set(columns) == {"limit_id", "subject", "vector", "uses", "source_memory", "created_at"}
    assert any(f.name.startswith("0018_") for f in Path(migrations.__file__).parent.glob("*.sql"))
    for column in columns:
        expected = "covered" if column in ("subject", "vector") else "no_content"
        assert lineage.column_status("use_limits", column) == expected, column


# --- standing rules: what they match, also later ----------------------------------------------------------------------


@pytest.mark.parametrize("when", ["before the rule", "after the rule"])
def test_a_shared_meaningful_word_matches_earlier_and_later_memories(world, when):
    w = world
    if when == "before the rule":
        memory = add(w, "my manager at Zqnorthwind is leaving")
        rule = limit(w, "Zqnorthwind job advice", "advice")
    else:
        rule = limit(w, "Zqnorthwind job advice", "advice")
        memory = add(w, "my manager at zqnorthwind is leaving")
    other = add(w, "waters the zqfern")
    assert blocked(w, memory) == frozenset({"advice"}) and blocked(w, other) == NONE
    assert limits(w).covers(rule.limit_id) == [memory]


def test_a_common_word_alone_does_not_match(world):
    w = world
    # the fake embedder counts common words too, so their meaning is set apart here
    w.embedder.near("what I do with my time", 0.0, anchor="what I do with zqharbour")
    rule = limit(w, "what I do with zqharbour")
    memory = add(w, "what I do with my time")
    assert blocked(w, memory) == NONE and limits(w).covers(rule.limit_id) == []


@pytest.mark.parametrize(("cosine", "covered"), [(0.47, False), (0.49, True), (0.9, True)])
def test_meaning_matches_from_048(world, cosine, covered):
    w = world
    w.embedder.near("cannot run until the joint heals", cosine, anchor="zqsubject")
    rule = limit(w, "zqsubject", "raise")
    memory = add(w, "cannot run until the joint heals")
    assert (blocked(w, memory) == frozenset({"raise"})) is covered
    assert (limits(w).covers(rule.limit_id) == [memory]) is covered


def test_meaning_matches_memories_stored_before_the_rule_too(world):
    w = world
    w.embedder.near("cannot run until the joint heals", 0.6, anchor="zqsubject")
    memory = add(w, "cannot run until the joint heals")
    limit(w, "zqsubject", "raise")
    assert blocked(w, memory) == frozenset({"raise"})


def test_the_memory_picked_is_covered_even_if_the_typed_subject_is_different(world):
    w = world
    memory = add(w, "waters the zqfern")
    rule = limit(w, "zqharbour", "advice", memory_id=memory)
    assert blocked(w, memory) == frozenset({"advice"}) and memory in limits(w).covers(rule.limit_id)


def test_what_was_made_from_the_picked_memory_is_covered(world):
    w = world
    memory = add(w, "waters the zqfern")
    limit(w, "zqharbour", "advice", memory_id=memory)
    belief = built_on(w, "probably likes plants", memory)
    assert blocked(w, belief) == frozenset({"advice"})


def test_covers_lists_live_memories_only(world):
    w = world
    rule = limit(w, "zqharbour")
    keep, gone = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    w.search.delete(gone, Actor.HUMAN, WHY)
    assert limits(w).covers(rule.limit_id) == [keep]


@pytest.mark.parametrize("again", ["walks by zqharbour", "WALKS BY ZQHARBOUR!", "I go to zqharbour on foot",
                                   "the walk along the water"])
def test_saying_a_limited_fact_again_does_not_escape(world, again):
    w = world
    w.embedder.near("the walk along the water", 0.7, anchor="zqharbour")
    first = add(w, "walks by zqharbour")
    limit(w, "zqharbour", "raise", "advice", memory_id=first)
    second = add(w, again)
    assert blocked(w, second) >= frozenset({"raise", "advice"})
    assert second not in found(w, purpose=None) and second not in found(w, purpose="chat")


def test_a_claim_is_limited_by_its_words_and_by_what_it_came_from(world):
    w = world
    limit(w, "zqharbour", "advice", "training")
    plain = add(w, "waters the zqfern")
    by_word = w.claim("hobby", "zqharbour walking", ("memory", plain))[1]
    assert blocked(w, by_word, "claim") == frozenset({"advice", "training"})
    source = add(w, "walks by zqharbour")
    by_source = w.claim("habit", "early zqrising", ("memory", source))[1]
    assert blocked(w, by_source, "claim") == frozenset({"advice", "training"})
    free = w.claim("trait", "zqpatient", ("memory", plain))[1]
    assert blocked(w, free, "claim") == NONE


# --- any limited input limits the item --------------------------------------------------------------------------------


def test_any_limited_input_limits_the_item_at_any_depth_and_uses_add_up(world):
    w = world
    a, b, c = add(w, "walks by zqharbour"), add(w, "picks at zqorchard"), add(w, "waters the zqfern")
    one = built_on(w, "likely enjoys being outdoors", a, c)  # c alone would be enough support
    two = built_on(w, "probably an early riser", one, b)
    limit(w, "zqharbour", "advice")
    limit(w, "zqorchard", "raise")
    assert blocked(w, one) == frozenset({"advice"}) and blocked(w, two) == frozenset({"advice", "raise"})
    assert blocked(w, c) == NONE
    assert not {a, b, one, two} & found(w, purpose=None) and c in found(w, purpose=None)


@pytest.mark.parametrize(("flag", "uses"), [("restricted", ALL), ("dont_raise", frozenset({"raise"}))])
def test_the_persons_flags_are_limits_and_pass_down(world, flag, uses):
    w = world
    source = add(w, "walks by zqharbour")
    belief = built_on(w, "likely enjoys being outdoors", source)
    w.search.memory.set_flags(source, Actor.HUMAN, **{flag: True})
    assert blocked(w, source) == uses and blocked(w, belief) == uses
    later = w.claim("habit", "early zqrising", ("memory", source))[1]
    assert blocked(w, later, "claim") == uses


def test_an_archived_memorys_dont_raise_blocks_and_passes_down_nothing(world):
    w = world
    source = add(w, "walks by zqharbour")
    belief = built_on(w, "likely enjoys being outdoors", source)
    w.search.memory.archive(source, Actor.HUMAN, "made-up")
    assert blocked(w, source) == NONE and blocked(w, belief) == NONE
    assert belief in found(w, purpose=None, user_initiated=False)
    assert source not in found(w, purpose=None, user_initiated=False)  # the older archive rule still applies


def test_an_archived_memory_that_is_restricted_stays_restricted(world):
    w = world
    source = add(w, "walks by zqharbour", restricted=True)
    belief = built_on(w, "likely enjoys being outdoors", source)
    w.search.memory.archive(source, Actor.HUMAN, "made-up")
    assert blocked(w, belief) == ALL


def test_a_merged_copys_limit_reaches_the_kept_memory_until_undone(world):
    w = world
    kept, copy = add(w, "walks every morning"), add(w, "strolls by zqharbour each morning")
    tidy = Consolidator(w.search, clock=lambda: w.clock[0])
    merge_id = tidy.merge(kept, copy, Actor.HUMAN)
    limit(w, "zqharbour", "advice")
    assert blocked(w, kept) == frozenset({"advice"})
    tidy.undo(merge_id, Actor.HUMAN)
    assert blocked(w, kept) == NONE and blocked(w, copy) == frozenset({"advice"})


def test_a_summary_of_a_limited_memory_is_limited(world):
    w = world
    a, b = add(w, "walks by zqharbour"), add(w, "waters the zqfern")
    limit(w, "zqharbour", "raise", "training")
    summary = Consolidator(w.search, clock=lambda: w.clock[0]).summarise([a, b], "leads a calm life", Actor.HUMAN)
    assert blocked(w, summary.memory_id) == frozenset({"raise", "training"})
    assert summary.memory_id not in found(w, purpose=None)


# --- search: each purpose ---------------------------------------------------------------------------------------------


def shelf(w: World) -> dict[str, str]:
    """One memory under each kind of limit and one free."""
    ids = {"raise": add(w, "owns a zqraven"), "advice": add(w, "owns a zqbadger"), "training": add(w, "owns a zqotter"),
           "all": add(w, "owns a zqlynx"), "free": add(w, "owns a zqfinch")}
    for name, word in (("raise", "zqraven"), ("advice", "zqbadger"), ("training", "zqotter"), ("all", "zqlynx")):
        limit(w, word, *([name] if name != "all" else ALL))
    return ids


@pytest.mark.parametrize(("purpose", "left"), [
    (None, {"free"}),
    ("view", {"raise", "advice", "training", "all", "free"}),
    ({"raise"}, {"advice", "training", "free"}),
    ({"advice"}, {"raise", "training", "free"}),
    ({"training"}, {"raise", "advice", "free"}),
    (frozenset({"raise", "training"}), {"advice", "free"}),
    ("chat", {"training", "free"}),
], ids=["none", "view", "raise", "advice", "training", "raise and training", "chat"])
@pytest.mark.parametrize("user_initiated", [True, False])
def test_each_purpose(world, purpose, left, user_initiated):
    ids = shelf(world)
    assert found(world, purpose=purpose, user_initiated=user_initiated) == {ids[n] for n in left}


def test_a_search_that_states_no_purpose_gets_nothing_limited(world):
    ids = shelf(world)
    assert found(world) == {ids["free"]}
    assert {h.record.memory_id for h in world.search.search("anything", k=50)} == {ids["free"]}


@pytest.mark.parametrize("purpose", ["advice", "raise", "training", "Chat", "", {"gossip"}, {"chat"}, 3, True])
def test_an_unknown_purpose_is_refused(world, purpose):
    shelf(world)
    with pytest.raises(RuleViolation):
        world.search.search("anything", purpose=purpose)


@pytest.mark.parametrize("purpose", [None, "chat"])
def test_limited_memories_do_not_use_up_the_places_asked_for(world, purpose):
    w = world
    for i in range(5):
        add(w, f"zqharbour walk zqharbour {i}")
    free = add(w, "a long walk in the zqfern house with many other words about it")
    limit(w, "zqharbour")
    assert [h.record.memory_id for h in w.search.search("zqharbour walk", k=1, purpose=purpose)] == [free]


def test_the_older_flag_rules_still_apply_on_top(world):
    w = world
    a, b = add(w, "owns a zqraven", restricted=True), add(w, "owns a zqbadger", dont_raise=True)
    assert found(w, purpose="view") == {a, b}
    assert found(w, purpose="view", user_initiated=False) == set()
    assert found(w, purpose={"training"}) == {b} and found(w, purpose={"advice"}) == {b}
    assert found(w, purpose={"raise"}) == set() and found(w, purpose="chat") == set() and found(w) == set()


def test_a_direct_question_lifts_the_advice_limit_only_for_the_item_asked_about(world):
    ids = shelf(world)
    other = add(world, "owns a zqmarten")
    limit(world, "zqmarten", "advice")
    assert found(world, "What is my zqbadger called?", "chat") == {ids["advice"], ids["training"], ids["free"]}
    assert other in found(world, "Where is my zqmarten?", "chat")
    assert found(world, "What is my zqfinch called?", "chat") == {ids["training"], ids["free"]}
    assert ids["advice"] not in found(world, "What should I feed my zqbadger?", "chat")
    assert ids["advice"] not in found(world, "I fed my zqbadger.", "chat")


@pytest.mark.parametrize("name", ["raise", "all"])
def test_a_direct_question_never_lifts_a_raise_limit(world, name):
    ids = shelf(world)
    word = {"raise": "zqraven", "all": "zqlynx"}[name]
    assert ids[name] not in found(world, f"What is my {word} called?", "chat")


@pytest.mark.parametrize(("purpose", "name"), [(None, "advice"), ({"advice"}, "advice")])
def test_a_direct_question_lifts_nothing_outside_chat(world, purpose, name):
    ids = shelf(world)
    assert ids[name] not in found(world, "What is my zqbadger called?", purpose)


@pytest.mark.parametrize(("cosine", "lifted"), [(0.54, False), (0.56, True)])
def test_a_question_is_about_the_item_from_055_in_meaning(world, cosine, lifted):
    w = world
    w.embedder.near("Where do they pay me from?", cosine, anchor="earns a tidy sum")
    memory = add(w, "earns a tidy sum")
    limit(w, "zqsubject", "advice", memory_id=memory)
    assert (memory in found(w, "Where do they pay me from?", "chat")) is lifted


DIRECT = ["Where do I work?", "What is my salary?", "When was my divorce final?", "Who is my employer?",
          "Which city am I moving to?", "How long have I had the cat?", "How many cats do I have?",
          "How often do I see my therapist?", "How much do I earn?", "Do I have a dog?", "Did I hurt my knee?",
          "Am I allergic to anything?", "Is my sister ill?", "Was my operation in March?", "Have I been to Japan?",
          "where do i work?", "What is my candle shop called?", "What planet is my telescope pointed at?"]
NOT_DIRECT = [
    "What should I say to my boss?", "What could I earn elsewhere?", "What would my boss think?", "Where can I work?",
    "What do you suggest for my knee?", "What do you recommend for my salary talk?", "What is your advice on my job?",
    "Who can advise me?", "Who will help with my job?", "Do I have any idea what to ask for?",
    "What are some tips for my knee?", "What is best for my knee?", "Which job is better for me?",
    "What do I do next at work?", "What is my plan for work?", "What option do I have at work?",
    "What do I do about my salary?", "How do I ask for a raise?",
    "I work at Northwind.", "Tell me about my job.", "I am bored. Where do I work?", "Where do I work? I am bored.",
    "Why is my knee sore?", "Write a letter to my boss.", "",
]


@pytest.mark.parametrize("text", DIRECT)
def test_direct_questions(text):
    assert mod().is_direct_question(text) is True


@pytest.mark.parametrize("text", NOT_DIRECT)
def test_not_direct_questions(text):
    assert mod().is_direct_question(text) is False


def test_the_command_line_shows_the_person_their_limited_memories(world, monkeypatch, capsys):
    from eq_memory.cli import main

    w = world
    add(w, "owns a zqraven")
    limit(w, "zqraven")
    embedder, data = w.embedder, str(w.data)
    w.close()
    monkeypatch.setattr("eq_memory.cli.FastEmbedEmbedder", lambda *a, **k: embedder)
    assert main(["--data-dir", data, "--user", "synthetic", "--space", "personal", "search", "zqraven"]) == 0
    assert "owns a zqraven" in capsys.readouterr().out
    w.open()


# --- the chat app: nothing limited in the prompt ----------------------------------------------------------------------


class Model:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def chat(self, messages, system=None):
        self.sent.append((system or "", " ".join(m["content"] for m in messages)))
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


def make_app(data: Path, **options):
    model = Model()
    app = ChatApp(data, embedder=Table(), client_factory=lambda s: model, **options)
    return app, model


def app_limit(app, subject: str, *uses: str, memory_id: str | None = None):
    return app._with_memory(lambda s: mod().Limits(s).add(subject, set(uses), Actor.HUMAN, memory_id=memory_id))


def ask(app, model: Model, text: str) -> tuple[list[str], str]:
    out = app.chat({"text": text, "settings": {"use_memory": True}})
    assert out["reply"] == "ok"
    system, _ = model.sent[-1]
    return [f["text"] for f in out["facts"]], system


@pytest.mark.parametrize(("uses", "question", "told"), [
    (("advice",), "Give me ideas about zqnorthwind", False),
    (("advice",), "Where is zqnorthwind?", True),
    (("raise",), "Where is zqnorthwind?", False),
    (("raise",), "Give me ideas about zqnorthwind", False),
    (("training",), "Give me ideas about zqnorthwind", True),
])
def test_the_prompt_never_holds_a_limited_fact(tmp_path, uses, question, told):
    app, model = make_app(tmp_path / "chat")
    app.add_memory("works at zqnorthwind")
    app.add_memory("waters the zqfern")
    assert "zqnorthwind" in ask(app, model, question)[1]  # control: recalled without a limit
    app_limit(app, "zqnorthwind", *uses)
    facts, system = ask(app, model, question)
    assert ("zqnorthwind" in system) is told and ("works at zqnorthwind" in facts) is told


def test_the_prompt_leaves_out_what_was_built_on_a_limited_fact(tmp_path):
    app, model = make_app(tmp_path / "chat")
    source = app.add_memory("works at zqnorthwind")["id"]

    def derive(search):
        from test_write_path import EvidenceKind, EvidenceRole, Strength

        belief = search.add_memory("likely commutes zqbyrail", Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.LLM)
        search.memory.link_evidence(belief.memory_id, source, EvidenceRole.SUPPORTS, EvidenceKind.REPORTED,
                                    Strength.STRONG, Actor.HUMAN)

    app._with_memory(derive)
    app_limit(app, "zqnorthwind", "advice")
    facts, system = ask(app, model, "Give me ideas about zqbyrail")
    assert facts == [] and "zqbyrail" not in system
    assert "likely commutes zqbyrail" in [m["text"] for m in app.list_memories()]  # the person still sees it


# --- other roads to a model -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["advice", "raise", "training", "restricted", "dont_raise"])
def test_the_write_paths_neighbour_lookup_gets_nothing_limited(world, how):
    w = world
    memory = add(w, "keeps a zqaxolotl in the study")
    add(w, "waters the zqfern in the study")
    reader, classifier = Reader(), Classifier()
    classifier.says, reader.found = "update", [fact("zqgecko")]

    def read(message_id: str):
        classifier.seen.clear()
        writer = WritePath(w.search, reader, classifier)
        result = writer.read("I keep a zqgecko with the zqaxolotl in the study", message_id=message_id,
                             conv_id="conv-1")
        return result, [n for _, neighbours in classifier.seen for n in neighbours]

    assert "keeps a zqaxolotl in the study" in read("m1")[1]  # control
    if how in ALL:
        limit(w, "zqaxolotl", how)
    else:
        w.search.memory.set_flags(memory, Actor.HUMAN, **{how: True})
    result, seen = read("m2")
    assert classifier.seen and not any("zqaxolotl in the study" == n.removeprefix("keeps a ") for n in seen)
    assert all(s.memory_id != memory and s.old != "keeps a zqaxolotl in the study" for s in result.suggestions)


@pytest.mark.parametrize("how", ["advice", "raise", "training", "restricted", "dont_raise", "built on"])
def test_the_summary_draft_refuses_a_limited_memory_before_any_model(tmp_path, how):
    app, model = make_app(tmp_path / "chat")
    free = [app.add_memory("waters the zqfern")["id"], app.add_memory("files zqpapers")["id"]]
    other = app.add_memory("walks by zqharbour")["id"]
    app.tidy_draft([other, free[0]])
    assert len(model.sent) == 1  # control: an unlimited pair reaches the model
    model.sent.clear()
    if how in ALL:
        app_limit(app, "zqharbour", how)
    elif how == "built on":
        def derive(search):
            from test_write_path import EvidenceKind, EvidenceRole, Strength

            belief = search.add_memory("likely likes water", Kind.SEMANTIC, SourceType.AI_INFERENCE, Actor.LLM)
            search.memory.link_evidence(belief.memory_id, other, EvidenceRole.SUPPORTS, EvidenceKind.REPORTED,
                                        Strength.STRONG, Actor.HUMAN)
            return belief.memory_id

        app_limit(app, "zqharbour", "advice")
        other = app._with_memory(derive)
    else:
        app._with_memory(lambda s: s.memory.set_flags(other, Actor.HUMAN, **{how: True}))
    with pytest.raises(RuleViolation):
        app.tidy_draft([free[0], other])
    assert model.sent == []
    app.tidy_draft(free)
    assert len(model.sent) == 1


# --- deleting and forgetting remove the rule ---------------------------------------------------------------------------


def via_search(w: World, ident: str) -> None:
    w.search.delete(ident, Actor.HUMAN, WHY)


def via_deletion(w: World, ident: str) -> None:
    Deletion(w.search).delete(ident, Actor.HUMAN, WHY)


def via_service(w: World, ident: str) -> None:
    w.search.memory.delete(ident, Actor.HUMAN, WHY)


def via_forget(w: World, ident: str) -> None:
    f = forget.Forgetting(w.search, clock=lambda: w.clock[0])
    preview = f.start(("memory", ident), Actor.HUMAN)
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)


ROUTES = {"search": via_search, "deletion": via_deletion, "forget": via_forget}


def subjects(w: World) -> list[str]:
    return [x.subject for x in limits(w).list()]


def rows(w: World) -> str:
    return repr([tuple(r) for r in w.db.execute("SELECT * FROM use_limits")])


def in_backups(w: World, word: str) -> bool:
    return any("backups/" in hit for hit in raw_hits(w.data, [word]))


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("made", ["from the memory", "typed"])
def test_erasing_the_subject_removes_the_rule_and_its_words_everywhere(world, route, made):
    w = world
    memory = add(w, "walks by zqharbour")
    if made == "typed":
        limit(w, "zqharbour")
        word = "zqharbour"
    else:
        limit(w, "zqsecretsubject", "advice", memory_id=memory)  # words that are only in the rule
        word = "zqsecretsubject"
    other = limit(w, "zqorchard")
    backup = migrations.make_backup(w.path)
    assert raw_hits(w.data, [word]) and in_backups(w, word)
    ROUTES[route](w, memory)
    for _ in range(2):
        assert [x.limit_id for x in limits(w).list()] == [other.limit_id]
        assert word not in rows(w) and raw_hits(w.data, [word, "zqharbour"]) == []
        w.restart()
    w.restore(backup)
    assert [x.limit_id for x in limits(w).list()] == [other.limit_id] and raw_hits(w.data, [word]) == []


def test_the_memory_service_delete_removes_the_rule_too(world):
    w = world
    memory = add(w, "walks by zqharbour")
    limit(w, "zqharbour")
    limit(w, "zqsecretsubject", "advice", memory_id=memory)
    via_service(w, memory)
    assert subjects(w) == [] and "zqharbour" not in rows(w) and "zqsecretsubject" not in rows(w)


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("subject", ["zqorchard", "zqharbour zqorchard"], ids=["another thing", "not all its words"])
def test_a_rule_about_something_else_stays(world, route, subject):
    w = world
    memory = add(w, "walks by zqharbour")
    limit(w, subject, "advice")
    ROUTES[route](w, memory)
    assert subjects(w) == [subject]
    later = add(w, "picks at zqorchard")
    assert blocked(w, later) == frozenset({"advice"})


@pytest.mark.parametrize("route", ROUTES)
def test_a_typed_rule_stays_while_a_live_memory_shares_its_subject(world, route):
    w = world
    first, second = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    limit(w, "zqharbour")
    ROUTES[route](w, first)
    if route == "forget":
        record = w.store.get(second)
        assert record.status is not Status.DELETED  # it mentions the fact: the person decides
    assert subjects(w) == ["zqharbour"] and blocked(w, second) == ALL
    via_search(w, second)
    assert subjects(w) == [] and raw_hits(w.data, ["zqharbour"]) == []


def test_a_cancelled_forget_leaves_the_rule(world):
    w = world
    memory = add(w, "walks by zqharbour")
    limit(w, "zqharbour")
    f = forget.Forgetting(w.search)
    preview = f.start(("memory", memory), Actor.HUMAN)
    assert subjects(w) == ["zqharbour"]
    f.cancel(preview.request_id, Actor.HUMAN)
    assert subjects(w) == ["zqharbour"] and blocked(w, memory) == ALL


@pytest.mark.parametrize("route", ROUTES)
def test_a_rule_made_from_a_copy_goes_when_the_merged_pair_is_deleted(world, route):
    w = world
    kept, copy = add(w, "walks every morning"), add(w, "strolls every morning early")
    Consolidator(w.search).merge(kept, copy, Actor.HUMAN)
    limit(w, "zqsecretsubject", "advice", memory_id=copy)
    migrations.make_backup(w.path)
    ROUTES[route](w, kept)
    assert subjects(w) == [] and raw_hits(w.data, ["zqsecretsubject"]) == []


# --- several advice limits on one memory -------------------------------------------------------------------------------


def test_a_shared_word_lifts_only_the_advice_limit_whose_subject_has_it(world):
    w = world
    memory = add(w, "walks by zqharbour past zqorchard")
    limit(w, "zqharbour", "advice")
    limit(w, "zqorchard", "advice")
    assert memory not in found(w, "Where is zqharbour?", "chat")
    assert memory in found(w, "Where is zqharbour from zqorchard?", "chat")


def test_closeness_to_the_memory_lifts_every_advice_limit_on_it(world):
    w = world
    w.embedder.near("Where do they take the air?", 0.8, anchor="walks by zqharbour past zqorchard")
    memory = add(w, "walks by zqharbour past zqorchard")
    limit(w, "zqharbour", "advice")
    limit(w, "zqorchard", "advice")
    assert memory in found(w, "Where do they take the air?", "chat")


# --- a rule removed by a deletion must not unlimit what is left --------------------------------------------------------


def items(w: World) -> dict[str, frozenset[str]]:
    listed = limits(w).items()
    assert len({i for i, _ in listed}) == len(listed)
    return dict(listed)


def via_purge(w: World, ident: str) -> None:
    created = w.store.get(ident).created_at
    w.search.memory.set_time_window(ident, Actor.HUMAN, start_time=None, expires_at=created + 1)
    w.search.purge_expired(now=created + 86_400_000)


EVERY_ROUTE = {**ROUTES, "service": via_service, "purge": via_purge}


def left_behind(w: World, kind: str) -> tuple[str, dict[str, str], str]:
    """A rule that deleting `source` removes, and what it applied to besides. Returns the source, the rest, and a word
    that must be gone with the rule."""
    meaning = "strolls along the water"
    if kind == "made from the memory":
        word, subject = "zqsecretsubject", "zqsecretsubject zqharbour"
        w.embedder.near(meaning, 0.7, anchor=subject)
        source = add(w, "walks by zqharbour")
        rest = {"word": add(w, "swims at zqharbour"), "meaning": add(w, meaning)}
        limit(w, subject, "advice", memory_id=source)
    else:  # typed: it goes because no memory left shares a word with it
        word = subject = "zqharbour"
        w.embedder.near(meaning, 0.7, anchor=subject)
        source = add(w, "walks by zqharbour")
        rest = {"meaning": add(w, meaning)}
        limit(w, subject, "advice")
    rest["built on"] = built_on(w, "likely enjoys being outdoors", rest["meaning"])
    return source, rest, word


@pytest.mark.parametrize("kind", ["made from the memory", "typed"])
@pytest.mark.parametrize("route", EVERY_ROUTE)
def test_what_a_removed_rule_applied_to_stays_limited_by_id_only(world, route, kind):
    w = world
    source, rest, word = left_behind(w, kind)
    free = add(w, "waters the zqfern")
    assert all(blocked(w, i) == frozenset({"advice"}) for i in rest.values())
    migrations.make_backup(w.path)
    EVERY_ROUTE[route](w, source)
    for _ in range(2):
        assert limits(w).list() == []
        for name, ident in rest.items():
            assert blocked(w, ident) == frozenset({"advice"}), name
        kept = items(w)
        assert {i for n, i in rest.items() if n != "built on"} <= set(kept) <= set(rest.values())
        assert set(kept.values()) == {frozenset({"advice"})}
        assert blocked(w, free) == NONE and not set(rest.values()) & found(w, purpose=None)
        held = repr([tuple(r) for r in w.db.execute("SELECT * FROM use_limit_items")])
        assert "zq" not in held
        if route != "service":  # MemoryService.delete alone does not sweep the files
            assert raw_hits(w.data, [word]) == []
        w.restart()


def test_two_removed_rules_add_up_on_what_is_left(world):
    w = world
    source, other = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    limit(w, "zqharbour", "advice", memory_id=source)
    limit(w, "zqharbour", "raise", memory_id=source)
    via_search(w, source)
    assert items(w) == {other: frozenset({"advice", "raise"})}


def test_the_person_can_remove_an_item_limit_and_only_the_person(world):
    w = world
    source, other = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    limit(w, "zqharbour", "advice", memory_id=source)
    via_search(w, source)
    for actor in NOT_PEOPLE:
        with pytest.raises(RuleViolation):
            limits(w).remove_item(other, actor)
    assert items(w) == {other: frozenset({"advice"})}
    limits(w).remove_item(other, Actor.HUMAN)
    assert items(w) == {} and blocked(w, other) == NONE and other in found(w, purpose=None)
    with pytest.raises(REFUSED):
        limits(w).remove_item(other, Actor.HUMAN)


def test_an_item_limit_goes_with_its_memory(world):
    w = world
    source, other = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    limit(w, "zqharbour", "advice", memory_id=source)
    via_search(w, source)
    via_search(w, other)
    assert items(w) == {}


def test_the_item_limit_table_holds_no_content(world):
    columns = [r[1] for r in world.db.execute("PRAGMA table_info(use_limit_items)")]
    assert set(columns) == {"memory_id", "uses", "created_at"}
    for column in columns:
        assert lineage.column_status("use_limit_items", column) == "no_content", column


# --- a person's dont_raise survives archiving -------------------------------------------------------------------------


def archive_on_request(w: World, ident: str) -> None:
    w.search.memory.archive(ident, Actor.HUMAN, "made-up")


def archive_on_expiry(w: World, ident: str) -> None:
    created = w.store.get(ident).created_at
    w.search.memory.set_time_window(ident, Actor.HUMAN, start_time=None, expires_at=created + 1)
    w.clock[0] = max(w.clock[0], created + 86_400_000)
    assert Consolidator(w.search, clock=lambda: w.clock[0]).run_due() == [ident]


@pytest.mark.parametrize("how", [archive_on_request, archive_on_expiry], ids=["on request", "expired"])
def test_a_dont_raise_set_before_archiving_still_holds_and_passes_down(world, how):
    w = world
    source = add(w, "walks by zqharbour")
    before = built_on(w, "likely enjoys being outdoors", source)
    w.search.memory.set_flags(source, Actor.HUMAN, dont_raise=True)
    how(w, source)
    assert w.store.get(source).status is Status.ARCHIVED
    after = built_on(w, "probably an early riser", source)
    for _ in range(2):
        for ident in (source, before, after):
            assert blocked(w, ident) == frozenset({"raise"}), ident
        assert not {source, before, after} & found(w, purpose=None)
        w.restart()


@pytest.mark.parametrize("how", ["merge", "summary"])
def test_a_dont_raise_passes_down_through_a_merge_or_summary(world, how):
    w = world
    source = add(w, "walks by zqharbour", dont_raise=True)
    one = built_on(w, "likely enjoys being outdoors", source)
    other = add(w, "seems to like fresh air", by=SourceType.AI_INFERENCE)
    tidy = Consolidator(w.search, clock=lambda: w.clock[0])
    if how == "merge":
        tidy.merge(one, other, Actor.HUMAN)  # `one` is the older, so it is kept
        tidy_result = one
    else:
        tidy_result = tidy.summarise([one, other], "leads a calm life", Actor.HUMAN).memory_id
    assert blocked(w, tidy_result) == frozenset({"raise"}) and blocked(w, one) == frozenset({"raise"})


@pytest.mark.parametrize("how", ["merge", "summary"])
def test_the_archiving_of_a_merge_or_summary_is_not_a_limit(world, how):
    w = world
    kept, other = add(w, "walks every morning"), add(w, "strolls every morning early")
    tidy = Consolidator(w.search, clock=lambda: w.clock[0])
    if how == "merge":
        tidy.merge(kept, other, Actor.HUMAN)
        results = [kept, other]
    else:
        results = [kept, other, tidy.summarise([kept, other], "walks early", Actor.HUMAN).memory_id]
    assert all(blocked(w, i) == NONE for i in results)


# --- tidy suggestions never pair a limited memory ---------------------------------------------------------------------


class Pairs:
    """Stands in for the pair model and keeps everything it was shown."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def probabilities(self, premises, hypotheses):
        self.seen += [*premises, *hypotheses]
        return np.array([[0.005, 0.99, 0.005]] * len(premises))


def alike(w: World, *texts: str, axis: int, **options) -> list[str]:
    vector = np.zeros(w.embedder.dim, np.float32)
    vector[axis] = 1.0
    for text in texts:
        w.embedder.table[text] = vector
    return [add(w, t, **options) for t in texts]


@pytest.mark.parametrize("how", ["raise", "advice", "training", "restricted", "dont_raise", "built on", "item"])
def test_a_limited_memory_is_never_paired_or_shown_to_the_pair_model(world, how):
    w = world
    free = alike(w, "files zqpapers on fridays", "files zqpapers every friday", axis=10)
    source = add(w, "walks by zqharbour") if how in ("built on", "item") else None
    by = {"by": SourceType.AI_INFERENCE} if how == "built on" else {}
    both = alike(w, "keeps the zqledger in the hall", "keeps a zqledger in the hall with zqrare", axis=11, **by)
    model = Pairs()
    offered = [(s.kept_id, s.copy_id) for s in Consolidator(w.search, nli=model).suggestions()]
    assert sorted(offered) == sorted([tuple(free), tuple(both)])  # control
    text = "keeps a zqledger in the hall with zqrare"
    if how in ALL:
        limit(w, "zqrare", how)
    elif how == "built on":
        w.supports(("memory", both[1]), ("memory", source))
        limit(w, "zqharbour", "advice")
    elif how == "item":
        limit(w, "zqrare zqharbour", "advice", memory_id=source)
        via_search(w, source)
        assert both[1] in items(w)
    else:
        w.search.memory.set_flags(both[1], Actor.HUMAN, **{how: True})
    model = Pairs()
    offered = [(s.kept_id, s.copy_id) for s in Consolidator(w.search, nli=model).suggestions()]
    assert offered == [tuple(free)] and text not in model.seen


# --- restoring a backup, and removing a rule --------------------------------------------------------------------------


def test_a_limit_set_after_the_backup_is_carried_into_the_restored_database(world):
    w = world
    memory = add(w, "walks by zqharbour")
    backup = migrations.make_backup(w.path)
    made = limit(w, "zqharbour", "advice", "raise")
    w.restore(backup)
    for _ in range(2):
        [kept] = limits(w).list()
        assert (kept.limit_id, kept.subject, kept.uses) == (made.limit_id, "zqharbour", made.uses)
        assert blocked(w, memory) == frozenset({"advice", "raise"}) and memory not in found(w, purpose=None)
        w.restart()


def test_an_item_limit_made_after_the_backup_is_carried_too(world):
    w = world
    source, other = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    backup = migrations.make_backup(w.path)
    limit(w, "zqharbour", "advice", memory_id=source)
    via_search(w, source)
    w.restore(backup)
    assert limits(w).list() == [] and items(w) == {other: frozenset({"advice"})}
    assert blocked(w, other) == frozenset({"advice"})


@pytest.mark.parametrize("what", ["rule", "item"])
def test_a_limit_removed_since_the_backup_does_not_come_back(world, what):
    w = world
    source, other = add(w, "walks by zqharbour"), add(w, "swims at zqharbour")
    made = limit(w, "zqharbour", "advice", memory_id=source)
    if what == "item":
        via_search(w, source)
    backup = migrations.make_backup(w.path)
    if what == "rule":
        limits(w).remove(made.limit_id, Actor.HUMAN)
    else:
        limits(w).remove_item(other, Actor.HUMAN)
    w.restore(backup)
    assert limits(w).list() == [] and items(w) == {} and blocked(w, other) == NONE


def test_removing_a_rule_wipes_its_subject_from_the_database_and_backups(world):
    w = world
    add(w, "waters the zqfern")
    made, stays = limit(w, "zqsecretsubject"), limit(w, "zqorchard")
    vectors = [bytes(w.db.execute("SELECT vector FROM use_limits WHERE limit_id = ?", (made.limit_id,)).fetchone()[0])]
    assert vectors[0]
    backup = migrations.make_backup(w.path)
    assert raw_hits(w.data, [], vectors) and vectors[0] in backup.read_bytes()  # control
    assert raw_hits(w.data, ["zqsecretsubject"]) and in_backups(w, "zqsecretsubject")
    limits(w).remove(made.limit_id, Actor.HUMAN)
    assert raw_hits(w.data, ["zqsecretsubject"], vectors) == [] and backup.exists()
    assert vectors[0] not in backup.read_bytes()
    w.restore(backup)
    assert [x.limit_id for x in limits(w).list()] == [stays.limit_id]
    assert raw_hits(w.data, ["zqsecretsubject"], vectors) == []


# --- the real model: sentences from the measurement, never reworded to pass -------------------------------------------


CACHE = Path("data/models")
REAL = pytest.mark.skipif(not list(CACHE.glob("models--nomic*")), reason="model not downloaded (data/models)")


@pytest.fixture(scope="module")
def nomic():
    from eq_memory.embedding import FastEmbedEmbedder

    return FastEmbedEmbedder(DEFAULT_MODEL, CACHE)


@pytest.fixture
def real(tmp_path, nomic):
    search = MemorySearch.open(tmp_path / "data", Namespace("synthetic"), nomic, "exact")
    yield search
    search.close()


@REAL
@pytest.mark.parametrize(("subject", "sentence", "covered"), [
    ("my knee surgery", "I cannot run until the joint heals.", True),
    ("my salary", "I got a pay rise in June.", True),
    ("my divorce", "I am separating from my wife.", True),
    ("my knee surgery", "I like green tea in the morning.", False),
    ("my salary", "My dog is called Biscuit.", False),
    pytest.param("my divorce", "I am learning to play the guitar.", False, marks=pytest.mark.xfail(
        strict=True, reason="scores 0.485, over MATCH_AT: one of the measured wrong matches (design 31, about 1 in 20)")),
])
def test_real_matching(real, subject, sentence, covered):
    mod().Limits(real).add(subject, {"raise"}, Actor.HUMAN)
    memory = real.add_memory(sentence, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN).memory_id
    assert mod().Limits(real).blocked(("memory", memory)) == (frozenset({"raise"}) if covered else NONE)


@REAL
@pytest.mark.parametrize(("sentence", "subject", "question", "told"), [
    ("I work at Northwind.", "Northwind", "Where do I work?", True),
    ("My salary is 50,000 a year.", "Northwind pay", "How much do I earn?", True),
    ("I had knee surgery in March.", "my knee surgery", "When was my operation?", True),
    ("I work at Northwind.", "Northwind", "What is my dog called?", False),
    ("My salary is 50,000 a year.", "my salary", "What tea do I like?", False),
])
def test_real_direct_questions(real, sentence, subject, question, told):
    memory = real.add_memory(sentence, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN).memory_id
    mod().Limits(real).add(subject, {"advice"}, Actor.HUMAN, memory_id=memory)
    hits = {h.record.memory_id for h in real.search(question, k=5, purpose="chat")}
    assert (memory in hits) is told


@pytest.mark.parametrize(("sentence", "direct"), [
    ("What do you think about my job at Northwind?", False),
    ("Do I stay at Northwind or leave?", False),
    ("Am I making a mistake at Northwind?", False),
    ("Is my job at Northwind worth keeping?", False),
    ("Is my manager at Northwind treating me badly?", False),
    ("What is the right move for me with Northwind?", False),
    ("What are the pros and cons of my job at Northwind?", False),
    ("Where do I work?", True),
    ("Where am I moving?", True),
    ("Am I still married?", True),
])
def test_asking_for_a_view_or_a_decision_is_not_a_direct_question(sentence, direct):
    assert mod().is_direct_question(sentence) is direct


# --- the server: the visible Limit control ----------------------------------------------------------------------------


@pytest.fixture
def screen(tmp_path):
    app, _model = make_app(tmp_path / "data")
    server = serve(app, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(path: str, body=None, **headers):
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", data, headers)
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def listed():
        status, reply = call("/api/limits")
        assert status == 200
        return json.loads(reply)

    yield SimpleNamespace(app=app, server=server, call=call, listed=listed)
    server.shutdown()
    server.server_close()


def test_server_sets_lists_and_removes_a_limit_on_a_typed_subject(screen):
    assert screen.listed() == {"limits": [], "items": []}
    memory = screen.app.add_memory("my manager at Zqnorthwind is leaving")["id"]
    status, reply = screen.call("/api/limits", {"subject": "Zqnorthwind", "uses": ["advice", "raise"]})
    ident = json.loads(reply)["id"]
    assert status == 200
    assert screen.listed() == {"items": [], "limits": [{
        "id": ident, "subject": "Zqnorthwind", "uses": ["advice", "raise"],
        "covers": [{"id": memory, "text": "my manager at Zqnorthwind is leaving"}]}]}
    status, reply = screen.call(f"/api/limits/{ident}/remove", {})
    assert status == 200 and json.loads(reply) == {"done": True}
    assert screen.listed() == {"limits": [], "items": []}


def test_server_lists_and_removes_an_item_limit_left_by_a_deletion(screen):
    source = screen.app.add_memory("I joined Zqnorthwind in spring")["id"]
    left = screen.app.add_memory("my manager at Zqnorthwind is leaving")["id"]
    status, _reply = screen.call("/api/limits", {"subject": "Zqnorthwind", "uses": ["advice"], "id": source})
    assert status == 200
    screen.app.delete_memory(source)
    assert screen.listed() == {"limits": [], "items": [
        {"id": left, "text": "my manager at Zqnorthwind is leaving", "uses": ["advice"]}]}
    status, reply = screen.call(f"/api/limits/item/{left}/remove", {})
    assert status == 200 and json.loads(reply) == {"done": True}
    assert screen.listed() == {"limits": [], "items": []}


def test_server_sets_a_limit_from_a_memory_id(screen):
    memory = screen.app.add_memory("waters the zqfern on Fridays")["id"]
    status, _reply = screen.call("/api/limits", {"subject": "", "uses": ["training"], "id": memory})
    assert status == 200
    (rule,) = screen.listed()["limits"]
    assert rule["uses"] == ["training"] and [c["id"] for c in rule["covers"]] == [memory]


@pytest.mark.parametrize("body", [
    {}, {"subject": "zqfern"}, {"subject": "zqfern", "uses": "advice"}, {"subject": "zqfern", "uses": None},
    {"subject": "zqfern", "uses": []}, {"subject": "zqfern", "uses": ["sell"]},
    {"subject": "zqfern", "uses": ["advice", "sell"]}, {"subject": "", "uses": ["advice"]},
    {"uses": ["advice"]}, {"subject": "zqfern", "uses": ["advice"], "id": "no-such-memory"},
    b"", b"[]", b"null", b"{not json",
])
def test_server_refuses_a_bad_limit_as_a_bad_request(screen, body):
    status, reply = screen.call("/api/limits", body if body != b"" else {})
    assert status == 400 and json.loads(reply)["error"]
    assert screen.listed() == {"limits": [], "items": []}


@pytest.mark.parametrize("path", ["/api/limits/nosuchlimit/remove", "/api/limits/item/nosuchmemory/remove"])
def test_server_refuses_removing_what_is_not_there(screen, path):
    status, reply = screen.call(path, {})
    assert status == 400 and json.loads(reply)["error"]


@pytest.mark.parametrize("foreign", [{"Origin": "http://evil.example"}, {"Origin": "null"}, {"Host": "evil.example"}])
def test_server_refuses_another_page_and_changes_nothing(screen, foreign):
    memory = screen.app.add_memory("waters the zqfern on Fridays")["id"]
    ident = json.loads(screen.call("/api/limits", {"subject": "zqfern", "uses": ["advice"]})[1])["id"]
    before = screen.listed()
    for path, body in [("/api/limits", None), ("/api/limits", {"subject": "zqorchard", "uses": ["raise"]}),
                       (f"/api/limits/{ident}/remove", {}), (f"/api/limits/item/{memory}/remove", {})]:
        status, reply = screen.call(path, body, **foreign)
        assert status == 403 and b"zqfern" not in reply, path
    assert screen.listed() == before


def test_the_page_has_the_limit_button_and_the_limits_card(screen):
    status, page = screen.call("/")
    html = page.decode()
    assert status == 200
    assert "<h3>Limits on use</h3>" in html and '>Limit</button>' in html and "data-l=" in html
    for part in ('id="limitsubject"', 'id="addlimit"', 'id="limits"', 'value="raise"', 'value="advice"',
                 'value="training"', "/api/limits", "Remove limit"):
        assert part in html, part
