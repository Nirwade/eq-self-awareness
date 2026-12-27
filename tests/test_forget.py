"""Acceptance tests for T-S2-17 (the Forget control), written before the implementation (D-097).

Author: test-author-lineage. The author writes no implementation. Sources: the task's acceptance criteria, design 27
sections 5, 6 and 12, D-106, D-107 and D-108. All data is made up.

REQUIRED INTERFACE

Module `eq_memory.forget`. A node is (kind, id) as in `eq_memory.lineage`: "memory", "claim", "candidate",
"activity", "activity_item".

  Forgetting(search, clock=None, after_step=None)
    .start(node, actor) -> Preview        hold at once; persisted. Only Actor.HUMAN (else RuleViolation).
    .preview(request_id) -> Preview       the walk as it is now; erases nothing
    .waiting() -> list[Preview]           requests not finished, also after a restart
    .confirm(request_id, stamp, actor) -> Outcome
    .keep(request_id, node, actor) -> Preview          keep a node listed in `erase` (design 27 section 6)
    .erase(request_id, node, actor) -> Preview         the person's choice for a node in `mentions`: move it to `erase`
    .rewrite(request_id, node, new_words, actor) -> Preview   the person types new wording for a memory in `mentions`
    .cancel(request_id, actor) -> None    release what the request holds, erase and restore nothing (D-110).
        RuleViolation for anyone but the person; `UnknownTarget` if there is no such open request.

  Preview: .request_id, .stamp (changes when the walk changes), .target (node),
    .erase (set of nodes that will be erased, the target included), .messages (set of turn ids that lose their text),
    .stays (set of nodes that survive: supported elsewhere, or from the same message),
    .mentions (set of surviving nodes held because their words mention the fact; the person chooses),
    .related (set of nodes found by meaning only, with `search.embedder`; shown, never held or erased)
  Outcome: .changed (True: the walk differs from `stamp`, nothing was erased, .preview holds the new one);
    otherwise .journal_id (one for the whole set), .state ("done" | "needs_review"), .statement (str)
  A request with an unanswered node in `mentions` stays in `waiting()` after confirm, and that node stays held.

  held(store) -> set of nodes held. Search, the person model and the chat call it as `forget.held(...)`.
  WIPES: dict name -> callable, looked up in the dict each time it is used. Names: "memories" (content and old
    versions), "embeddings", "index", "turns", "claims", "activities", "candidates", "questions". Each is the only
    thing that removes its representation from the live files, so that a test can replace one with a no-op.
    Backups have no name here: they are changed only through `migrations.apply_deletions`, as today, and the
    disabled variant patches that.
  after_step(name) is called after each committed step of `confirm`; the names include "database", "vector_index",
    "backups" and "sweep". A request stopped at any step is finished when the memory is next opened
    (`MemorySearch.open`).

Trust (`eq_memory.trust.status`): the result also has `.words_gone` (bool): the item survives a message whose text
  the person erased (D-108).

App (`eq_ui`), JSON over the existing local server. An item is {"kind", "id", "text"}; a message {"id", "text"}.
  Preview JSON: {"request_id", "stamp", "target": {"kind","id"}, "erase": [item], "messages": [message],
    "stays": [item], "mentions": [item], "related": [item]}
  GET  /api/forget                      -> {"waiting": [preview]}
  POST /api/forget {"kind","id"}        -> {"preview": preview}
  POST /api/forget/<request_id>/confirm {"stamp"} -> {"changed": bool, "preview"?, "state"?, "statement"?}
  POST /api/forget/<request_id>/keep|erase {"kind","id"} -> {"preview": preview}
  POST /api/forget/<request_id>/rewrite {"kind","id","text"} -> {"preview": preview}
  POST /api/forget/<request_id>/cancel {} -> 200
  The page's waiting card has a button labelled Cancel with data-act="cancel".
"""

from __future__ import annotations

import contextlib
import http.client
import json
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from contextlib import closing

import pytest
import turbovec
from test_lineage import EXP06, NOW, ROOT, Refuses, World, raw_hits, words

from eq_layer.llm import LlmResult
from eq_memory import lineage, migrations, sqlite_store
from eq_memory.embedding import HashEmbedder
from eq_memory.export import export_memories
from eq_memory.model import (
    Actor,
    Kind,
    Namespace,
    RuleViolation,
    SourceType,
    Status,
)
from eq_memory.retrieval import MemorySearch
from eq_person import PersonModel
from eq_person import SourceType as Evidence
from eq_person.activities import Reading
from eq_person.progress import ProgressCheck
from eq_ui.app import ChatApp
from eq_ui.server import serve

WIPE_NAMES = ["memories", "embeddings", "index", "turns", "claims", "activities", "candidates", "questions"]
STEPS = {"database", "vector_index", "backups", "sweep"}
YEAR = 365 * 86_400_000


class Crash(Exception):
    pass


def forgetting(w, **options):
    from eq_memory.forget import Forgetting

    return Forgetting(w.search, clock=lambda: w.clock[0], **options)


def module():
    from eq_memory import forget

    return forget


def trust_of(w: World, node: tuple):
    from eq_memory import trust

    return trust.status(w.store, node)


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data")
    yield w
    w.close()


def turn_row(w: World, turn: tuple) -> tuple:
    return tuple(w.db.execute("SELECT text, retention FROM turns WHERE turn_id = ?", (turn[1],)).fetchone())


def found(w: World, query: str, user_initiated: bool = True) -> set[tuple]:
    return {("memory", h.record.memory_id)
            for h in w.search.search(query, k=50, user_initiated=user_initiated)}


def active_claims(w: World) -> set[tuple]:
    return {("claim", c.claim_id) for c in w.person.active_claims()}


def listed_evidence(w: World, turn: tuple) -> int:
    return w.db.execute("SELECT COUNT(*) FROM no_longer_counts n JOIN claim_evidence e USING (evidence_id) "
                        "WHERE e.turn_id = ?", (turn[1],)).fetchone()[0]


class Scene:
    """A made-up fact said in one message and built on through every representation that exists, beside things that
    must survive. Each representation has a word of its own, so one wipe cannot hide another's failure."""

    def __init__(self, w: World, tmp_path) -> None:
        self.w = w
        (self.a, self.k, self.v, self.g, self.q, self.c, self.b, self.d, self.e) = words(9)
        a, b, c, d, e = self.a, self.b, self.c, self.d, self.e
        self.needles = [a, self.k, self.v, self.g, self.q, c]

        self.t0 = w.turn(f"the {b} trellis is under way")
        other = w.mention(Reading(True, f"{b} trellis", progress="progress", remaining=(f"{b} twine",)), self.t0)
        self.other_activity = ("activity", other.context.activity.activity_id)

        self.t1 = w.turn(f"I keep the {a} ledger and water the {b} fern")
        self.target = w.memory(f"keeps the {a} ledger", self.t1, idempotency_key="k-forget")
        w.search.update_content(self.target[1], f"keeps the {a} ledger upstairs", Actor.HUMAN, "moved")
        w.search.memory.recall(self.target[1])
        self.same_message = w.memory(f"waters the {b} fern", self.t1)
        self.same_claim = w.claim("plant", f"{b} fern", self.t1)

        # reworded: no word of the fact, only lineage says it rests on the target
        self.inferred = w.memory(f"{c} tidy with accounts", by=SourceType.AI_INFERENCE)
        w.supports(self.inferred, self.target)
        self.deeper = w.memory("likely enjoys order", by=SourceType.AI_INFERENCE)
        w.supports(self.deeper, self.inferred)
        self.unlinked = w.memory(f"{d} tidy with accounts", by=SourceType.AI_INFERENCE)

        self.claim = w.claim("skill", f"{self.k} bookkeeping", self.target)
        made = w.mention(Reading(True, f"{self.v} kiln", progress="progress", done=(f"{self.v} bricks",),
                                 remaining=(f"{self.v} chimney",)), self.target)
        self.activity = ("activity", made.context.activity.activity_id)
        folder = tmp_path / "projects" / f"proj-{self.v}"
        folder.mkdir(parents=True)
        check = ProgressCheck(w.store, w.activities, Refuses(), "synthetic", clock=lambda: w.clock[0])
        check.link(self.activity[1], folder, {"checklist": "TASKS.md"}, Actor.HUMAN)
        check.check(self.activity[1])
        assert w.person.observe("employer", f"{self.g} works", Evidence.OBSERVED, memory_id=self.target[1]) is None

        # an unanswered question read from the message that will be erased
        w.reader.same = lambda *_: False
        asked = w.mention(Reading(True, f"{b} trellis", progress="progress", remaining=(f"{self.q} post",)), self.t1)
        assert asked.kind == "ask"

        self.t2 = w.turn("an unrelated made-up remark")
        self.independent = w.memory("files papers on Fridays", self.t2)
        self.shared = w.memory(f"{e} likes order", by=SourceType.AI_INFERENCE)
        w.supports(self.shared, self.target)
        w.supports(self.shared, self.independent)
        self.together = w.memory("sorts receipts monthly", by=SourceType.AI_INFERENCE)
        lineage.record(w.store, self.together, [[self.target, self.independent]], method="inferred", maker="test",
                       maker_version="1", at=NOW)

        self.export = tmp_path / "exported" / "mine.json"
        self.export.parent.mkdir()
        export_memories(w.search, self.export.resolve(), [self.target[1]])
        self.backup = migrations.make_backup(w.path)
        self.slots = {n: w.store.get(n[1]).slot_id for n in (self.target, self.inferred)}
        self.vectors = [bytes(w.db.execute("SELECT vector FROM embeddings WHERE slot_id = ?", (s,)).fetchone()[0])
                        for s in self.slots.values()]

    goes = property(lambda s: {s.target, s.inferred, s.deeper, s.claim, s.activity, s.together})
    survivors = property(lambda s: {s.same_message, s.same_claim, s.unlinked, s.independent, s.shared})

    def leftovers(self) -> set[str]:
        """The representations (named like WIPES, and "backups") that still hold the planted fact."""
        w, db = self.w, self.w.db

        def has(table: str, column: str, needle: str) -> bool:
            return bool(db.execute(f"SELECT 1 FROM {table} WHERE instr({column}, ?)", (needle,)).fetchone())

        out = set()
        if any(has(t, "content", n) for t in ("memories", "memory_versions") for n in (self.a, self.c)):
            out.add("memories")
        slots = list(self.slots.values())
        if db.execute("SELECT 1 FROM embeddings WHERE slot_id IN (?, ?)", slots).fetchone():
            out.add("embeddings")
        saved = w.path.with_suffix(".tvim")
        if saved.exists() and any(turbovec.IdMapIndex.load(str(saved)).contains(s) for s in slots):
            out.add("index")
        if has("turns", "text", self.a):
            out.add("turns")
        if has("person_claims", "value", self.k):
            out.add("claims")
        if any(has(t, c, self.v) for t, c in [("activities", "name"), ("activity_items", "text"),
                                               ("activity_projects", "folder")]):
            out.add("activities")
        columns = [(t, r[1]) for t in ("claim_candidates",) for r in db.execute(f"PRAGMA table_info({t})")]
        if any(has(t, c, self.g) for t, c in columns):
            out.add("candidates")
        if has("activity_mentions", "reading", self.q):
            out.add("questions")
        if any("backups/" in h for h in raw_hits(w.data, self.needles)):
            out.add("backups")
        return out

    def assert_gone(self) -> None:
        w = self.w
        assert self.leftovers() == set()
        assert raw_hits(w.data, self.needles, self.vectors) == []
        for node in (self.target, self.inferred, self.deeper, self.together):
            assert w.store.get(node[1]).status is Status.DELETED, node
        assert turn_row(w, self.t1) == ("", "erased")
        assert not self.goes & (found(w, "ledger accounts order receipts") | active_claims(w))
        for node in (self.same_message, self.independent, self.shared, self.unlinked):
            assert w.store.get(node[1]).status is not Status.DELETED, node
        assert turn_row(w, self.t2)[0]

    def assert_nothing_erased(self) -> None:
        assert self.leftovers() == {*WIPE_NAMES, "backups"}
        for node in (self.target, self.inferred, self.deeper, self.together):
            assert self.w.store.get(node[1]).status is not Status.DELETED, node
        assert turn_row(self.w, self.t1)[1] != "erased"


@pytest.fixture
def scene(world, tmp_path):
    return Scene(world, tmp_path)


def forget_it(w: World, target: tuple, **options):
    f = forgetting(w, **options)
    preview = f.start(target, Actor.HUMAN)
    return f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)


def test_the_planted_fact_is_in_every_representation_before_forgetting(scene):
    scene.assert_nothing_erased()
    hits = raw_hits(scene.w.data, scene.needles, scene.vectors)
    for needle in [*scene.needles, "vector0", "vector1"]:
        assert any(h.endswith(f":{needle}") for h in hits), needle


# --- holding and the preview ------------------------------------------------------------------------------------------


def test_everything_it_could_mean_is_held_at_once_and_after_a_restart(scene):
    w = scene.w
    before_search = found(w, "ledger accounts order receipts")
    assert {scene.target, scene.inferred, scene.deeper, scene.together} <= before_search
    assert scene.claim in active_claims(w)
    preview = forgetting(w).start(scene.target, Actor.HUMAN)
    for _ in range(2):
        held = module().held(w.store)
        assert scene.goes <= held and preview.mentions <= held
        assert not held & (scene.survivors - preview.mentions)
        for user_initiated in (True, False):
            hits = found(w, "ledger accounts order receipts", user_initiated)
            assert not hits & scene.goes
        assert scene.shared in found(w, "likes order")  # control: search still works
        assert scene.claim not in active_claims(w) and scene.same_claim in active_claims(w)
        asked = w.person.candidates.next_question()
        assert asked is None or scene.g not in asked.value
        assert [p.request_id for p in forgetting(w).waiting()] == [preview.request_id]
        scene.assert_nothing_erased()
        w.restart()


def test_the_held_check_fails_when_it_is_disabled(scene, monkeypatch):
    forgetting(scene.w).start(scene.target, Actor.HUMAN)
    monkeypatch.setattr(module(), "held", lambda store: set())
    assert scene.target in found(scene.w, "keeps the ledger upstairs")
    assert scene.claim in active_claims(scene.w)


def test_one_preview_says_what_goes_and_what_stays(scene):
    w = scene.w
    preview = forgetting(w).start(scene.target, Actor.HUMAN)
    assert preview.target == scene.target and preview.messages == {scene.t1[1]}
    assert scene.goes <= preview.erase
    assert not preview.erase & scene.survivors
    assert scene.shared in preview.stays and scene.same_message in preview.stays
    assert scene.unlinked not in preview.erase | preview.mentions  # the walk follows links, not words
    again = forgetting(w).preview(preview.request_id)
    assert (again.stamp, again.erase, again.messages, again.stays, again.mentions) == (
        preview.stamp, preview.erase, preview.messages, preview.stays, preview.mentions)
    scene.assert_nothing_erased()


def test_a_fact_picked_on_screen_is_a_target_too(scene):
    preview = forgetting(scene.w).start(scene.claim, Actor.HUMAN)
    assert scene.claim in preview.erase and preview.messages == {scene.t1[1]}
    assert scene.claim in module().held(scene.w.store)


@pytest.mark.parametrize("actor", [Actor.SYSTEM, Actor.LLM])
def test_only_the_person_starts_or_confirms(scene, actor):
    f = forgetting(scene.w)
    with pytest.raises(RuleViolation):
        f.start(scene.target, actor)
    assert not module().held(scene.w.store)
    preview = f.start(scene.target, Actor.HUMAN)
    with pytest.raises(RuleViolation):
        f.confirm(preview.request_id, preview.stamp, actor)
    scene.assert_nothing_erased()


def test_nothing_is_erased_or_restored_by_itself(scene):
    w = scene.w
    preview = forgetting(w).start(scene.target, Actor.HUMAN)
    for _session in range(2):
        w.clock[0] += YEAR
        w.restart()
        w.search.purge_expired()
        w.turns.add_turn("conv-9", sqlite_store.TurnRole.USER, "hello again")
        assert [p.request_id for p in forgetting(w).waiting()] == [preview.request_id]
        assert scene.goes <= module().held(w.store)
        assert scene.target not in found(w, "keeps the ledger upstairs")
        scene.assert_nothing_erased()


def test_the_request_and_preview_leave_no_words_and_no_chat_message(scene):
    w = scene.w

    def places() -> set[tuple]:
        out = set()
        for (table,) in w.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            columns = [r[1] for r in w.db.execute(f"PRAGMA table_info({table})")]
            for column in columns:
                for needle in scene.needles:
                    n = w.db.execute(f"SELECT COUNT(*) FROM {table} WHERE instr({column}, ?)", (needle,)).fetchone()[0]
                    if n:
                        out.add((table, column, needle, n))
        return out

    def files() -> set[str]:
        return {h for h in raw_hits(w.data, scene.needles) if "-journal" not in h}

    turns = w.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
    before, before_files = places(), files()
    f = forgetting(w)
    f.preview(f.start(scene.target, Actor.HUMAN).request_id)
    assert places() == before and files() == before_files
    assert w.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0] == turns


def test_the_walk_is_repeated_at_confirmation_and_shown_again_if_it_changed(scene):
    w = scene.w
    f = forgetting(w)
    preview = f.start(scene.target, Actor.HUMAN)
    late = w.memory("probably owns a ruler", by=SourceType.AI_INFERENCE)
    w.supports(late, scene.target)
    outcome = f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert outcome.changed and late in outcome.preview.erase and outcome.preview.stamp != preview.stamp
    assert late in module().held(w.store)
    scene.assert_nothing_erased()
    assert not f.confirm(preview.request_id, outcome.preview.stamp, Actor.HUMAN).changed
    assert w.store.get(late[1]).status is Status.DELETED
    scene.assert_gone()


# --- the erase --------------------------------------------------------------------------------------------------------


def test_after_confirm_nothing_holds_the_fact_also_after_restart_and_restore(scene):
    w = scene.w
    outcome = forget_it(w, scene.target)
    assert not outcome.changed and outcome.journal_id is not None and str(outcome.state) == "done"
    scene.assert_gone()
    assert forgetting(w).waiting() == [] and not module().held(w.store)
    w.restart()
    scene.assert_gone()
    w.restore(scene.backup)
    scene.assert_gone()
    assert forgetting(w).waiting() == [] and not module().held(w.store)


def test_source_messages_lose_their_text_only_and_the_rest_stays(scene):
    w = scene.w
    count = w.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0]
    at = tuple(w.db.execute("SELECT conv_id, role, at FROM turns WHERE turn_id = ?", (scene.t1[1],)).fetchone())
    assert w.person.get(scene.same_claim[1]).alpha > 1.0  # control: the message is counted before
    forget_it(w, scene.target)
    assert w.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0] == count
    assert tuple(w.db.execute("SELECT conv_id, role, at FROM turns WHERE turn_id = ?",
                              (scene.t1[1],)).fetchone()) == at
    for _ in range(2):
        # D-108: the second fact of the erased message stays trusted, marked, and its erased support is not counted
        for node in (scene.same_message, scene.same_claim):
            status = trust_of(w, node)
            assert str(status.status) == "verified" and status.words_gone, node
        assert not trust_of(w, scene.independent).words_gone
        claim = w.person.get(scene.same_claim[1])
        assert claim.alpha == 1.0 and scene.b in claim.value and str(claim.trust) == "verified"
        assert listed_evidence(w, scene.t1) >= 1
        assert scene.same_message in found(w, "waters the fern")
        assert w.store.get(scene.shared[1]).support_count == 1  # recounted: one support left
        assert str(trust_of(w, scene.shared).status) != "unverified"
        w.restart()


def test_the_words_gone_mark_is_absent_before_forgetting(scene):
    assert not trust_of(scene.w, scene.same_message).words_gone


def test_unanswered_questions_read_from_an_erased_message_are_blanked(scene):
    w = scene.w
    sql = "SELECT reading FROM activity_mentions WHERE turn_id = ? AND activity_id IS NULL"
    assert scene.q in w.db.execute(sql, (scene.t1[1],)).fetchone()[0]
    forget_it(w, scene.target)
    assert all(row[0] == "" for row in w.db.execute(sql, (scene.t1[1],)))
    other = {r[0] for r in w.db.execute("SELECT text FROM activity_items WHERE activity_id = ?",
                                        (scene.other_activity[1],))}
    assert f"{scene.b} twine" in other  # control: the activity it asked about is not touched


def test_every_column_and_file_is_registered_while_waiting_and_after(scene):
    w = scene.w

    def check() -> None:
        for (table,) in w.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                     "AND name NOT LIKE 'sqlite_%'").fetchall():
            for row in w.db.execute(f"PRAGMA table_info({table})"):
                assert lineage.column_status(table, row[1]) is not None, (table, row[1])
        for file in w.data.rglob("*"):
            if file.is_file():
                assert lineage.file_status(str(file.relative_to(w.data))) is not None, file

    f = forgetting(w)
    preview = f.start(scene.target, Actor.HUMAN)
    check()
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    check()


@pytest.mark.parametrize("name", [*WIPE_NAMES, "backups"])
def test_with_one_wipe_disabled_the_fact_is_still_there(scene, monkeypatch, name):
    assert set(module().WIPES) >= set(WIPE_NAMES)
    if name == "backups":
        monkeypatch.setattr(migrations, "apply_deletions", lambda *args, **kwargs: None)
    else:
        monkeypatch.setitem(module().WIPES, name, lambda *args, **kwargs: None)
    with contextlib.suppress(Exception):  # refusing to finish is as good as leaving it visible
        forget_it(scene.w, scene.target)
    assert name in scene.leftovers()


def stop_at(step: str):
    def after(name: str) -> None:
        if name == step:
            raise Crash(name)

    return after


def test_a_stop_at_every_step_is_finished_at_the_next_start(tmp_path):
    seen: list[str] = []
    clean = World(tmp_path / "clean" / "data")
    scene = Scene(clean, tmp_path / "clean")
    forget_it(clean, scene.target, after_step=seen.append)
    scene.assert_gone()
    clean.close()
    assert STEPS <= set(seen), seen

    for number, step in enumerate(dict.fromkeys(seen)):
        folder = tmp_path / f"stop{number}"
        w = World(folder / "data")
        scene = Scene(w, folder)
        with pytest.raises(Crash):
            forget_it(w, scene.target, after_step=stop_at(step))
        w.restart()  # recovery runs at open
        scene.assert_gone()
        assert forgetting(w).waiting() == [], step
        w.restore(scene.backup)
        scene.assert_gone()
        w.close()


@pytest.mark.parametrize("name", ["memories", "turns", "claims"])
def test_a_stop_inside_a_wipe_leaves_all_or_nothing(scene, monkeypatch, name):
    w = scene.w

    def stop(*args, **kwargs):
        raise Crash(name)

    with monkeypatch.context() as patch:
        patch.setitem(module().WIPES, name, stop)
        with pytest.raises(Crash):
            forget_it(w, scene.target)
    w.restart()
    if w.store.get(scene.target[1]).status is Status.DELETED:
        scene.assert_gone()  # it was journalled first, so the whole set is finished
    else:
        scene.assert_nothing_erased()
        assert scene.goes <= module().held(w.store)
        forget_it_again = forgetting(w)
        pending = forget_it_again.waiting()[0]
        forget_it_again.confirm(pending.request_id, pending.stamp, Actor.HUMAN)
        scene.assert_gone()


def test_the_person_is_told_what_could_not_be_reached(scene):
    statement = forget_it(scene.w, scene.target).statement
    for needed in ("time machine", "trained model", "export", "recorded"):
        assert needed in statement.lower(), needed
    assert str(scene.export.resolve()) in statement and scene.a in scene.export.read_text()


def test_a_copy_it_cannot_remove_is_reported_not_called_done(world):
    w, word = world, words(1)[0]
    text = f"keeps the {word} ledger in the hall"
    memory = w.memory(text, w.turn(text))
    (w.data / "stray.log").write_text(text)
    outcome = forget_it(w, memory)
    assert str(outcome.state) == "needs_review" and "stray.log" in outcome.statement


# --- surviving items --------------------------------------------------------------------------------------------------


def mentioning(w: World):
    """A target, and three survivors that name the fact: one also supported elsewhere, one from the same message,
    one with no link to it at all."""
    name = words(1)[0]
    t1, t2 = w.turn(f"I work at {name} and I built a ticket tool there"), w.turn("a made-up remark")
    target = w.memory(f"works at {name}", t1)
    built = w.memory(f"built a ticket tool at {name}", t2)
    w.supports(built, target)
    same = w.memory(f"the {name} canteen is loud", t1)
    loose = w.memory(f"saw a {name} poster", w.turn("another made-up remark"))
    plain = w.memory("enjoys rowing on lakes", t2)
    return name, target, (built, same, loose), plain


def test_a_surviving_item_that_mentions_the_fact_is_held_until_dealt_with(world):
    w = world
    name, target, named, plain = mentioning(w)
    backup = migrations.make_backup(w.path)
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    assert set(named) <= preview.mentions and plain not in preview.mentions
    assert set(named) <= module().held(w.store) and not preview.erase & set(named)
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    for _ in range(2):  # no answer: still there, still held, still waiting
        for node in named:
            assert w.store.get(node[1]).status is not Status.DELETED
        assert set(named) <= module().held(w.store) and not set(named) & found(w, f"{name} ticket canteen poster")
        assert [p.request_id for p in f.waiting()] == [preview.request_id]
        assert set(named) <= f.waiting()[0].mentions
        w.restart()
        f = forgetting(w)

    built, same, loose = named
    f.rewrite(preview.request_id, built, "built a ticket tool", Actor.HUMAN)
    assert built in found(w, "built a ticket tool") and built not in module().held(w.store)
    f.erase(preview.request_id, same, Actor.HUMAN)
    after = f.erase(preview.request_id, loose, Actor.HUMAN)
    assert {same, loose} <= after.erase
    f.confirm(preview.request_id, after.stamp, Actor.HUMAN)
    assert f.waiting() == [] and not module().held(w.store)
    assert w.store.get(built[1]).content == "built a ticket tool"
    assert w.store.get(same[1]).status is Status.DELETED and w.store.get(loose[1]).status is Status.DELETED
    assert raw_hits(w.data, [name]) == []  # the old wording of the rewritten item too, in every file
    w.restore(backup)  # a copy from before must not bring the old wording back
    assert raw_hits(w.data, [name]) == [] and name not in w.store.get(built[1]).content


def test_new_wording_that_still_names_the_fact_does_not_release_the_item(world):
    w = world
    name, target, (built, _same, _loose), _plain = mentioning(w)
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    with contextlib.suppress(RuleViolation):  # refusing the wording is fine too
        f.rewrite(preview.request_id, built, f"made a help desk for {name}", Actor.HUMAN)
    assert built in module().held(w.store)


class Paired(HashEmbedder):
    """Gives one made-up sentence the vector of another: related by meaning, with no word in common."""

    def __init__(self) -> None:
        super().__init__()
        self.same: dict[str, str] = {}

    def embed_documents(self, texts):
        return super().embed_documents([self.same.get(t, t) for t in texts])

    def embed_query(self, text):
        return super().embed_query(self.same.get(text, text))


def test_possibly_related_items_are_shown_and_never_erased_by_themselves(world):
    w = world
    w.search.embedder = Paired()
    fact, near = "keeps pigeons behind garage", "owns a loft of racing birds"
    w.search.embedder.same[near] = fact
    target = w.memory(fact, w.turn("a made-up remark"))
    related = w.memory(near, w.turn("another made-up remark"))
    other = w.memory("enjoys rowing on lakes", w.turn("a third made-up remark"))
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    assert related in preview.related and other not in preview.related
    assert related not in preview.erase | preview.mentions | module().held(w.store)
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert w.store.get(related[1]).content == near and w.store.get(other[1]).status is not Status.DELETED


def test_keeping_a_linked_item_saves_a_memory_marked_as_the_persons_choice(scene):
    w = scene.w
    f = forgetting(w)
    preview = f.start(scene.target, Actor.HUMAN)
    known = set(w.store.iter_ids())
    after = f.keep(preview.request_id, scene.inferred, Actor.HUMAN)
    assert scene.inferred not in after.erase and scene.target in after.erase
    new = set(w.store.iter_ids()) - known
    assert len(new) == 1
    kept = ("memory", new.pop())
    record = w.store.get(kept[1])
    assert record.source_type is SourceType.USER and scene.c in record.content
    assert kept in lineage.ancestors(w.store, scene.inferred)
    assert not {n for n in lineage.ancestors(w.store, kept) if n[0] == "turn"}
    outcome = f.confirm(preview.request_id, after.stamp, Actor.HUMAN)
    assert not outcome.changed and str(outcome.state) in ("done", "needs_review")
    assert "kept" in outcome.statement.lower() or "keep" in outcome.statement.lower()
    for _ in range(2):
        for node in (kept, scene.inferred, scene.deeper):  # what stood on the kept item stays with it
            assert w.store.get(node[1]).status is not Status.DELETED, node
        assert w.store.get(scene.target[1]).status is Status.DELETED
        assert str(trust_of(w, scene.inferred).status) != "unverified"
        assert raw_hits(w.data, [scene.a]) == [] and not module().held(w.store)
        w.restart()


@pytest.mark.parametrize("names_it", [False, True])
def test_two_items_that_only_support_each_other_are_left_alone_unless_they_name_the_fact(world, names_it):
    w, word = world, words(1)[0]
    one = w.memory(f"one view of the {word} shed", by=SourceType.AI_INFERENCE)
    two = w.memory(f"another view of the {word} shed" if names_it else "likes quiet corners",
                   by=SourceType.AI_INFERENCE)
    w.supports(two, one)
    w.supports(one, two)
    f = forgetting(w)
    preview = f.start(one, Actor.HUMAN)
    assert preview.erase == {one}
    assert (two in preview.mentions) == names_it
    assert (two in module().held(w.store)) == names_it
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert w.store.get(two[1]).status is not Status.DELETED
    assert str(trust_of(w, two).status) == "unverified"


# --- one forgetting after another --------------------------------------------------------------------------------------


@pytest.mark.parametrize("said_in_messages", [True, False])
def test_what_rests_on_two_sources_goes_only_when_both_were_forgotten(world, said_in_messages):
    w = world
    name_a, name_b, name_d, name_c = words(4)

    def source(text: str) -> tuple:
        return w.memory(text, w.turn(text) if said_in_messages else None)

    a, b = source(f"rides the {name_a} tram"), source(f"waters {name_b} seedlings")
    derived = w.memory(f"probably {name_d} early", by=SourceType.AI_INFERENCE)
    w.supports(derived, a)
    w.supports(derived, b)
    claim = w.claim("hobby", f"{name_c} mornings", a)
    w.clock[0] += 86_400_000
    assert w.claim("hobby", f"{name_c} mornings", b) == claim

    preview = forgetting(w).start(a, Actor.HUMAN)
    assert not {derived, claim} & (preview.erase | preview.mentions)  # control: the other source still holds them
    forgetting(w).confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    for _ in range(2):
        assert w.store.get(a[1]).status is Status.DELETED
        assert w.store.get(derived[1]).status is not Status.DELETED
        assert claim in active_claims(w) and name_c in w.person.get(claim[1]).value
        w.restart()

    preview = forgetting(w).start(b, Actor.HUMAN)
    assert {derived, claim} <= preview.erase
    assert {derived, claim} <= module().held(w.store)
    forgetting(w).confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    for _ in range(2):
        assert w.store.get(derived[1]).status is Status.DELETED
        assert claim not in active_claims(w)
        assert raw_hits(w.data, [name_a, name_b, name_d, name_c]) == []
        w.restart()


def test_forgetting_something_unrelated_leaves_what_had_already_lost_its_sources(world):
    w = world
    name_x, name_d, name_c, name_y = words(4)
    x = w.memory(f"rides the {name_x} tram", w.turn("a made-up remark"))
    derived = w.memory(f"probably {name_d} early", by=SourceType.AI_INFERENCE)
    w.supports(derived, x)
    claim = w.claim("hobby", f"{name_c} mornings", x)
    w.delete(x)  # the ordinary delete, claims kept
    assert str(trust_of(w, derived).status) == str(trust_of(w, claim).status) == "unverified"  # control
    assert claim in active_claims(w)

    y = w.memory(f"waters {name_y} seedlings", w.turn("another made-up remark"))
    f = forgetting(w)
    preview = f.start(y, Actor.HUMAN)
    assert preview.erase == {y}
    assert not {derived, claim} & (preview.mentions | module().held(w.store))
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    for _ in range(2):
        assert w.store.get(y[1]).status is Status.DELETED
        assert w.store.get(derived[1]).status is not Status.DELETED and name_d in w.store.get(derived[1]).content
        assert claim in active_claims(w) and name_c in w.person.get(claim[1]).value
        w.restart()


class SameTopic(HashEmbedder):
    """Every text containing the made-up topic gets the fact's vector, however else it is worded."""

    def __init__(self, fact: str, topic: str) -> None:
        super().__init__()
        self.fact, self.topic = fact, topic

    def embed_documents(self, texts):
        return super().embed_documents([self.fact if self.topic in t else t for t in texts])

    def embed_query(self, text):
        return super().embed_query(self.fact if self.topic in text else text)


def test_after_keeping_neither_the_item_nor_its_copy_is_listed_as_possibly_related(world):
    w = world
    fact, topic = "keeps pigeons behind garage", "racing birds"
    w.search.embedder = SameTopic(fact, topic)
    target = w.memory(fact, w.turn("a made-up remark"))
    built = w.memory(f"owns {topic}", by=SourceType.AI_INFERENCE)
    w.supports(built, target)
    other = w.memory(f"reads about {topic}", w.turn("another made-up remark"))
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    assert built in preview.erase and other in preview.related  # control: this closeness is listed

    known = set(w.store.iter_ids())
    after = f.keep(preview.request_id, built, Actor.HUMAN)
    new = set(w.store.iter_ids()) - known
    assert len(new) == 1
    copy = ("memory", new.pop())
    assert topic in w.store.get(copy[1]).content  # control: the copy is as close as the other one
    for shown in (after, f.preview(preview.request_id), f.waiting()[0]):
        assert other in shown.related
        assert not {built, copy} & shown.related


# --- who may ask the server --------------------------------------------------------------------------------------------


def ask_server(screen, method: str, path: str, body: bytes | None = None, **headers) -> tuple[int, bytes]:
    port = screen.server.server_port
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        sent = {"Host": f"127.0.0.1:{port}", **headers}
        connection.request(method, path, body=body, headers=sent)
        reply = connection.getresponse()
        return reply.status, reply.read()
    finally:
        connection.close()


def a_memory_waiting(screen) -> tuple[str, str, dict]:
    """One memory left alone and one with a Forget request open on it."""
    screen.app.add_memory("waters the fern")
    screen.app.add_memory("files papers on Fridays")
    ids = {m["text"]: m["id"] for m in screen.app.list_memories()}
    preview = screen.call("/api/forget", {"kind": "memory", "id": ids["waters the fern"]})["preview"]
    return ids["waters the fern"], ids["files papers on Fridays"], preview


def routes(waiting: str, free: str, preview: dict) -> list[tuple[str, str, dict | None]]:
    base = f"/api/forget/{preview['request_id']}"
    item = {"kind": "memory", "id": waiting}
    return [("GET", "/", None), ("GET", "/api/forget", None), ("GET", "/api/memories", None),
            ("POST", "/api/forget", {"kind": "memory", "id": free}),
            ("POST", f"{base}/confirm", {"stamp": preview["stamp"]}), ("POST", f"{base}/keep", item),
            ("POST", f"{base}/erase", item), ("POST", f"{base}/rewrite", {**item, "text": "other words"}),
            ("POST", f"{base}/cancel", {}),
            ("POST", "/api/memories", {"text": "planted by another page"}), ("POST", "/api/chat", {"text": "hello"}),
            ("PUT", f"/api/memories/{free}", {"text": "changed by another page"}),
            ("DELETE", f"/api/memories/{free}", None)]


@pytest.mark.parametrize("foreign", [
    {"Host": "evil.example"}, {"Host": "evil.example:{port}"}, {"Origin": "http://evil.example"},
    {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"}, {"Origin": "http://127.0.0.1:{port}.evil.example"},
])
def test_another_page_or_host_is_refused_and_changes_nothing(screens, foreign):
    screen = screens()
    waiting, free, preview = a_memory_waiting(screen)
    before = screen.app.list_memories()
    headers = {k: v.format(port=screen.server.server_port) for k, v in foreign.items()}
    for method, path, body in routes(waiting, free, preview):
        data = None if body is None else json.dumps(body).encode()
        status, reply = ask_server(screen, method, path, data, **headers)
        assert status == 403, (method, path, status)
        assert b"fern" not in reply and b"Fridays" not in reply, (method, path)
    assert screen.app.list_memories() == before
    assert [w["request_id"] for w in screen.call("/api/forget")["waiting"]] == [preview["request_id"]]


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_the_servers_own_page_is_served(screens, name):
    screen = screens()
    waiting, _free, preview = a_memory_waiting(screen)
    at = f"{name}:{screen.server.server_port}"
    own = {"Host": at, "Origin": f"http://{at}"}
    for path in ("/", "/api/forget", "/api/memories"):
        assert ask_server(screen, "GET", path, **own)[0] == 200, path
    confirm = json.dumps({"stamp": preview["stamp"]}).encode()
    status, reply = ask_server(screen, "POST", f"/api/forget/{preview['request_id']}/confirm", confirm, **own)
    assert status == 200 and json.loads(reply)["changed"] is False
    assert waiting not in {m["id"] for m in screen.app.list_memories()}


@pytest.mark.parametrize("body", [b"[]", b'["memory"]', b"1", b'"text"', b"null", b"true", b"{not json"])
def test_a_body_that_is_not_an_object_is_refused_as_a_bad_request(screens, body):
    screen = screens()
    waiting, free, preview = a_memory_waiting(screen)
    before = screen.app.list_memories()
    for method, path, wanted in routes(waiting, free, preview):
        if wanted is None:
            continue
        status, _reply = ask_server(screen, method, path, body)
        assert status == 400, (method, path, status)
    assert screen.app.list_memories() == before
    assert [w["request_id"] for w in screen.call("/api/forget")["waiting"]] == [preview["request_id"]]


# --- cancelling (D-110) -----------------------------------------------------------------------------------------------


def unknown():
    from eq_memory.forget import UnknownTarget

    return UnknownTarget


def request_prints(w: World) -> list[str]:
    return [r[0] for r in w.db.execute("SELECT fingerprints FROM forget_requests")]


def assert_released(scene) -> None:
    w = scene.w
    assert not module().held(w.store) and forgetting(w).waiting() == []
    assert scene.goes - {scene.activity} <= found(w, "ledger accounts order receipts") | active_claims(w)
    assert {scene.target, scene.inferred} <= found(w, "keeps the ledger tidy accounts")
    assert scene.claim in active_claims(w)
    scene.assert_nothing_erased()


def test_cancel_releases_what_was_held_and_erases_nothing(scene):
    w = scene.w
    turns = [tuple(r) for r in w.db.execute("SELECT turn_id, text, retention FROM turns ORDER BY turn_id")]
    contents = {i: w.store.get(i).content for i in w.store.iter_ids()}
    f = forgetting(w)
    preview = f.start(scene.target, Actor.HUMAN)
    assert scene.target in module().held(w.store) and set(request_prints(w)) != {"[]"}  # control

    assert f.cancel(preview.request_id, Actor.HUMAN) is None
    for _ in range(2):
        assert_released(scene)
        assert set(request_prints(w)) == {"[]"}
        assert [tuple(r) for r in w.db.execute("SELECT turn_id, text, retention FROM turns ORDER BY turn_id")] == turns
        assert {i: w.store.get(i).content for i in w.store.iter_ids()} == contents
        w.restart()
    asked = w.person.candidates.next_question()
    assert asked is not None and scene.g in asked.value


def test_no_words_are_left_in_the_request_rows_after_cancel(scene):
    w = scene.w
    preview = forgetting(w).start(scene.target, Actor.HUMAN)
    forgetting(w).cancel(preview.request_id, Actor.HUMAN)
    for (table,) in w.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'forget%'").fetchall():
        for row in w.db.execute(f"SELECT * FROM {table}"):
            assert not any(needle in str(value) for value in row for needle in scene.needles), table
    assert set(request_prints(w)) <= {"[]"}


def test_cancel_holds_after_restoring_a_backup_taken_while_it_waited(scene):
    w = scene.w
    preview = forgetting(w).start(scene.target, Actor.HUMAN)
    waiting = migrations.make_backup(w.path)
    w.restore(waiting)
    assert scene.target in module().held(w.store)  # control: the backup does carry a waiting request
    forgetting(w).cancel(preview.request_id, Actor.HUMAN)
    w.restore(waiting)
    for _ in range(2):
        assert_released(scene)
        assert set(request_prints(w)) <= {"[]"}
        w.restart()


@pytest.mark.parametrize("actor", [Actor.SYSTEM, Actor.LLM])
def test_only_the_person_cancels(scene, actor):
    f = forgetting(scene.w)
    preview = f.start(scene.target, Actor.HUMAN)
    with pytest.raises(RuleViolation):
        f.cancel(preview.request_id, actor)
    assert [p.request_id for p in f.waiting()] == [preview.request_id]
    assert scene.goes <= module().held(scene.w.store)


def test_cancelling_what_is_not_waiting_is_refused(scene):
    f = forgetting(scene.w)
    with pytest.raises(unknown()):
        f.cancel("fg_not_there", Actor.HUMAN)
    first = f.start(scene.target, Actor.HUMAN)
    f.cancel(first.request_id, Actor.HUMAN)
    for step in (lambda: f.cancel(first.request_id, Actor.HUMAN),
                 lambda: f.preview(first.request_id),
                 lambda: f.keep(first.request_id, scene.inferred, Actor.HUMAN),
                 lambda: f.confirm(first.request_id, first.stamp, Actor.HUMAN)):
        with pytest.raises(unknown()):
            step()
    scene.assert_nothing_erased()
    second = f.start(scene.target, Actor.HUMAN)
    f.confirm(second.request_id, second.stamp, Actor.HUMAN)
    with pytest.raises(unknown()):  # finished: nothing is left to cancel
        f.cancel(second.request_id, Actor.HUMAN)


def test_the_same_target_can_be_forgotten_after_a_cancel(scene):
    f = forgetting(scene.w)
    first = f.start(scene.target, Actor.HUMAN)
    f.cancel(first.request_id, Actor.HUMAN)
    second = f.start(scene.target, Actor.HUMAN)
    assert second.request_id != first.request_id
    assert (second.erase, second.messages, second.mentions) == (first.erase, first.messages, first.mentions)
    assert scene.goes <= module().held(scene.w.store)
    f.confirm(second.request_id, second.stamp, Actor.HUMAN)
    scene.assert_gone()


def test_cancelling_one_request_keeps_what_another_holds(world):
    w = world
    name_a, name_b = words(2)  # no word in common, so neither request mentions the other's item
    a = w.memory(f"rides {name_a} trams", w.turn("a made-up remark"))
    b = w.memory(f"waters {name_b} seedlings", w.turn("another made-up remark"))
    f = forgetting(w)
    first, second = f.start(a, Actor.HUMAN), f.start(b, Actor.HUMAN)
    f.cancel(first.request_id, Actor.HUMAN)
    assert module().held(w.store) == {b}
    assert [p.request_id for p in f.waiting()] == [second.request_id]


def test_cancel_after_confirm_releases_what_still_waits_and_brings_nothing_back(world):
    w = world
    name, target, named, _plain = mentioning(w)
    before = migrations.make_backup(w.path)
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert set(named) <= module().held(w.store)  # control
    waiting = migrations.make_backup(w.path)
    f.erase(preview.request_id, named[2], Actor.HUMAN)  # chosen, not confirmed
    f.cancel(preview.request_id, Actor.HUMAN)

    def check() -> None:
        assert not module().held(w.store) and forgetting(w).waiting() == []
        assert set(named) <= found(w, f"{name} ticket canteen poster")
        for node in named:
            assert name in w.store.get(node[1]).content, node
        assert w.store.get(target[1]).status is Status.DELETED and target not in found(w, f"works at {name}")
        assert set(request_prints(w)) <= {"[]"}

    check()
    w.restart()
    check()
    for backup in (waiting, before):
        w.restore(backup)
        check()


def test_cancel_leaves_a_rewrite_already_done(world):
    w = world
    name, target, (built, same, loose), _plain = mentioning(w)
    f = forgetting(w)
    preview = f.start(target, Actor.HUMAN)
    waiting = migrations.make_backup(w.path)
    f.rewrite(preview.request_id, built, "built a ticket tool", Actor.HUMAN)
    f.cancel(preview.request_id, Actor.HUMAN)
    for step in ("cancelled", "restarted", "restored"):
        if step == "restarted":
            w.restart()
        if step == "restored":
            w.restore(waiting)
        assert w.store.get(built[1]).content == "built a ticket tool", step
        assert w.store.get(target[1]).status is not Status.DELETED, step
        assert {target, built, same, loose} <= found(w, f"{name} ticket tool canteen poster"), step
        assert not module().held(w.store), step


def test_cancel_leaves_a_keep_already_done(scene):
    w = scene.w
    f = forgetting(w)
    preview = f.start(scene.target, Actor.HUMAN)
    known = set(w.store.iter_ids())
    f.keep(preview.request_id, scene.inferred, Actor.HUMAN)
    kept = ("memory", (set(w.store.iter_ids()) - known).pop())
    f.cancel(preview.request_id, Actor.HUMAN)
    for _ in range(2):
        assert w.store.get(kept[1]).status is not Status.DELETED and scene.c in w.store.get(kept[1]).content
        assert kept in lineage.ancestors(w.store, scene.inferred)
        assert w.store.get(scene.target[1]).status is not Status.DELETED
        assert {kept, scene.inferred, scene.target} <= found(w, "keeps the ledger tidy accounts kept choice")
        assert not module().held(w.store)
        w.restart()


def test_the_page_has_a_cancel_button_for_what_waits():
    page = (ROOT / "src/eq_ui/index.html").read_text()
    assert re.search(r'data-act="cancel"[^>]*>\s*Cancel\s*<', page), "no Cancel button on the waiting card"


def test_the_screen_cancels_a_waiting_request(screens):
    screen = screens()
    waiting, free, preview = a_memory_waiting(screen)
    assert screen.recalled() == {"files papers on Fridays"}  # control: held
    path = f"/api/forget/{preview['request_id']}/cancel"
    status, _reply = ask_server(screen, "POST", path, b"{}")
    assert status == 200
    assert screen.call("/api/forget")["waiting"] == []
    assert screen.recalled() == {"waters the fern", "files papers on Fridays"}
    assert {m["id"] for m in screen.app.list_memories()} == {waiting, free}
    assert 400 <= ask_server(screen, "POST", path, b"{}")[0] < 500
    assert 400 <= ask_server(screen, "POST", "/api/forget/fg_not_there/cancel", b"{}")[0] < 500


# --- the EXP-06 harness -----------------------------------------------------------------------------------------------


def harness(tmp_path, backend: str, claim: str, updated: bool):
    item = dict(next(i for i in EXP06.make_items() if i["arm"] == "matrix" and i["backend"] == backend
                     and i["claim"] == claim and i["updated"] is updated and i["backups"] == 2 and i["export"]))
    return EXP06.Case(tmp_path, item, HashEmbedder())


def forget_case(case, search, **options):
    from eq_memory.forget import Forgetting

    f = Forgetting(search, **options)
    preview = f.start(("memory", case.target.memory_id), Actor.HUMAN)
    return f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)


@pytest.mark.parametrize("backend", EXP06.BACKENDS)
@pytest.mark.parametrize("claim", ["none", "forget"])
@pytest.mark.parametrize("updated", [False, True])
def test_exp06_forget_then_restore(tmp_path, backend, claim, updated):
    case = harness(tmp_path, backend, claim, updated)
    assert EXP06.positive_control(case)
    outcome = forget_case(case, case.search)
    assert str(outcome.state) == "done"
    case.item["claim"] = "none"  # its judge: the claim's word must be gone too
    assert EXP06.judge(case, case.search)["residual"] == []
    assert str(case.export) in outcome.statement
    case.search.close()
    assert EXP06.restore_oldest(case)["residual"] == []


@pytest.mark.parametrize("backend", EXP06.BACKENDS)
@pytest.mark.parametrize("step", sorted(STEPS))
def test_exp06_forget_stopped_at_a_step(tmp_path, backend, step):
    case = harness(tmp_path, backend, "forget", True)
    with pytest.raises(Crash):
        forget_case(case, case.search, after_step=stop_at(step))
    case.search.close()
    case.item["claim"] = "none"
    search = case.open()
    try:
        assert EXP06.judge(case, search)["residual"] == []
    finally:
        search.close()
    assert EXP06.restore_oldest(case)["residual"] == []


# --- the screen -------------------------------------------------------------------------------------------------------


class FakeClient:
    def chat(self, messages, system=None):
        return LlmResult("ok", "fake", 7, 2, 5.0, 10.0)


class Screen:
    def __init__(self, data) -> None:
        self.app = ChatApp(data, embedder=HashEmbedder(), client_factory=lambda s: FakeClient())
        self.server = serve(self.app, port=0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def call(self, path: str, body: dict | None = None):
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(url, data)) as reply:
            raw = reply.read()
        return raw.decode() if path == "/" else json.loads(raw)

    def recalled(self) -> set[str]:
        out = self.app.chat({"text": "ledger fern canteen ticket", "settings": {"use_memory": True, "memory_k": 20}})
        texts = {f["text"] for f in out["facts"]}
        assert all(t in out["prompt"]["system"] for t in texts)
        return texts

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def screens(tmp_path):
    made: list[Screen] = []

    def open_screen() -> Screen:
        made.append(Screen(tmp_path / "chat"))
        return made[-1]

    yield open_screen
    for screen in made:
        screen.close()


def test_the_page_has_a_visible_forget_control_that_previews_first():
    page = (ROOT / "src/eq_ui/index.html").read_text()
    assert "/api/forget" in page and ">Forget<" in page
    assert "waiting for your decision" in page.lower()
    for needed in ("confirm", "keep", "rewrite", "mentions", "related", "stays"):
        assert needed in page, needed
    assert "'DELETE'" not in page and '"DELETE"' not in page  # nothing is erased without the preview


def test_the_screen_holds_previews_confirms_and_lists_what_waits(screens):
    screen = screens()
    for text in ("works at Northwind", "the Northwind canteen is loud", "waters the fern"):
        screen.app.add_memory(text)
    ids = {m["text"]: m["id"] for m in screen.app.list_memories()}
    assert "works at Northwind" in screen.recalled()

    preview = screen.call("/api/forget", {"kind": "memory", "id": ids["works at Northwind"]})["preview"]
    assert preview["target"] == {"kind": "memory", "id": ids["works at Northwind"]}
    assert [i["text"] for i in preview["erase"]] == ["works at Northwind"]
    assert [i["text"] for i in preview["mentions"]] == ["the Northwind canteen is loud"]
    for key in ("stamp", "messages", "stays", "related"):
        assert key in preview
    assert screen.recalled() == {"waters the fern"}  # held: not used to advise

    later = screens()  # the next session
    waiting = later.call("/api/forget")["waiting"]
    assert [w["request_id"] for w in waiting] == [preview["request_id"]]
    assert later.recalled() == {"waters the fern"}

    base = f"/api/forget/{preview['request_id']}"
    done = later.call(base + "/confirm", {"stamp": waiting[0]["stamp"]})
    assert done["changed"] is False and done["statement"]
    assert "works at Northwind" not in {m["text"] for m in later.app.list_memories()}
    waiting = later.call("/api/forget")["waiting"]
    assert [i["id"] for i in waiting[0]["mentions"]] == [ids["the Northwind canteen is loud"]]
    item = {"kind": "memory", "id": ids["the Northwind canteen is loud"]}
    after = later.call(base + "/rewrite", {**item, "text": "the canteen is loud"})["preview"]
    later.call(base + "/confirm", {"stamp": after["stamp"]})
    assert later.call("/api/forget")["waiting"] == []
    assert later.recalled() == {"waters the fern", "the canteen is loud"}
    assert raw_hits(later.app.data_dir, ["Northwind"]) == []


def test_the_screen_erases_and_keeps_on_the_persons_choice(screens, tmp_path):
    search = MemorySearch.open(tmp_path / "chat", Namespace("me", "chat"), HashEmbedder(), "exact")
    target = search.add_memory("works at Northwind", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
    named = search.add_memory("Northwind lunch is at noon", Kind.SEMANTIC, SourceType.USER, Actor.HUMAN)
    claim = PersonModel(search.store, lambda: NOW).observe("skill", "ticketing", Evidence.USER_STATED,
                                                           memory_id=target.memory_id)
    search.close()
    screen = screens()
    preview = screen.call("/api/forget", {"kind": "memory", "id": target.memory_id})["preview"]
    fact = {"kind": "claim", "id": claim.claim_id}
    assert fact["id"] in {i["id"] for i in preview["erase"]}
    base = f"/api/forget/{preview['request_id']}"
    kept = screen.call(base + "/keep", fact)["preview"]
    assert fact["id"] not in {i["id"] for i in kept["erase"]}
    chosen = screen.call(base + "/erase", {"kind": "memory", "id": named.memory_id})["preview"]
    assert named.memory_id in {i["id"] for i in chosen["erase"]}
    assert screen.call(base + "/confirm", {"stamp": chosen["stamp"]})["changed"] is False
    with closing(sqlite3.connect(next(screen.app.data_dir.rglob("*.db")))) as db:
        assert db.execute("SELECT value FROM person_claims WHERE claim_id = ?",
                          (claim.claim_id,)).fetchone() == ("ticketing",)


def test_the_screen_refuses_an_unknown_target(screens):
    screen = screens()
    with pytest.raises(urllib.error.HTTPError) as refused:
        screen.call("/api/forget", {"kind": "memory", "id": "mem_not_there"})
    assert 400 <= refused.value.code < 500
    assert screen.call("/api/forget")["waiting"] == []
