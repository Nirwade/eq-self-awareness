"""Acceptance tests for T-S2-08 (consolidation), written before the implementation (D-097).

Author: test-author-lineage. The author writes no implementation. Source: docs/design/29_CONSOLIDATION.md (D-118) and
the task's criteria: M09 steps, a merge keeps versions and evidence, protected memories are untouched. All data is made
up. The interface is the one in design 29.

ASSUMED where design 29 is silent:
- `clock` is a callable returning UTC milliseconds, and it drives the 30 days, the 24 hours and expiry in `run_due`.
- A refused `merge`, `summarise` or `undo` raises RuleViolation, NotFound or ValueError, and changes nothing.
- In `recent()`, a summary's `kept_id` is the summary and `other_ids` are its originals.
- "Once every 24 hours" holds across a restart.
- `MemoryService.delete` clears, for the tied memories, what it clears for the one asked about (words and versions).
- Forgetting a copy erases the kept memory's message too: it says the same fact.
- A memory that was restored is `active` and no longer `dont_raise`.
The design names no app methods for the window, so only existing ones and the page's words are tested.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pytest
import turbovec
from test_lineage import NOW, NS, ROOT, World, raw_hits, words

from eq_layer.llm import LlmResult
from eq_memory import forget, lineage, migrations, pair_signals
from eq_memory.delete import Deletion
from eq_memory.embedding import DEFAULT_MODEL, HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    EmotionalLabel,
    EvidenceKind,
    EvidenceRole,
    Kind,
    MemoryError_,
    RuleViolation,
    SourceType,
    Status,
    Strength,
)
from eq_memory.retrieval import MemorySearch
from eq_ui.app import ChatApp

DAY = 86_400_000
WHY = DeleteReason.USER_REQUESTED
REFUSED = (MemoryError_, ValueError)
NOT_PEOPLE = [Actor.SYSTEM, Actor.LLM, Actor.PIPELINE]


class Crash(Exception):
    pass


def mod():
    from eq_memory import consolidate

    return consolidate


class Entails:
    """Stands in for the NLI model: everything entails everything unless a pair is given another value."""

    def __init__(self) -> None:
        self.value: dict[tuple[str, str], float] = {}
        self.default = 0.99

    def probabilities(self, premises, hypotheses):
        rows = []
        for pair in zip(premises, hypotheses, strict=True):
            entail = self.value.get(pair, self.default)
            rows.append([(1 - entail) / 2, entail, (1 - entail) / 2])
        return np.array(rows)


def consolidator(w: World, nli=None):
    return mod().Consolidator(w.search, nli=nli or Entails(), clock=lambda: w.clock[0])


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data")
    yield w
    w.close()


def add(w: World, text: str, *, kind: Kind = Kind.EPISODIC, by: SourceType = SourceType.USER, **options) -> str:
    return w.search.add_memory(text, kind, by, Actor.HUMAN, **options).memory_id


def get(w: World, memory_id: str):
    return w.store.get(memory_id)


def pair(w: World, **options) -> tuple[str, str]:
    """Two memories that say the same made-up thing, the older first."""
    old = add(w, "keeps the zqledger in the hall", **options)
    new = add(w, "keeps a zqledger in the hall cupboard", **options)
    return old, new


def set_cosine(w: World, one: str, two: str, cosine: float) -> None:
    """Give two memories stored vectors with exactly this cosine."""
    a, b = np.zeros(256, np.float32), np.zeros(256, np.float32)
    a[0] = 1.0
    b[0], b[1] = cosine, float(np.sqrt(1 - cosine**2))
    for ident, vector in ((one, a), (two, b)):
        w.store.put_embedding(get(w, ident).slot_id, vector, w.search.embedder.name, w.search.embedder.version)


def offered(c) -> list[tuple[str, str]]:
    return [(s.kept_id, s.copy_id) for s in c.suggestions()]


def state(w: World) -> dict[str, list[tuple]]:
    db = w.db
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: sorted((tuple(r) for r in db.execute(f"SELECT * FROM {t}")), key=repr) for t in tables}


def seen(w: World, query: str, user_initiated: bool = False) -> set[str]:
    return {h.record.memory_id for h in w.search.search(query, k=50, user_initiated=user_initiated)}


def is_restored(w: World, memory_id: str) -> None:
    record = get(w, memory_id)
    assert record.status is Status.ACTIVE and record.dont_raise is False and record.content, memory_id


def is_archived(w: World, memory_id: str) -> None:
    record = get(w, memory_id)
    assert record.status is Status.ARCHIVED and record.dont_raise is True and record.content, memory_id


# --- suggestions -----------------------------------------------------------------------------------------------------


def test_a_close_pair_is_offered_older_first_and_nothing_changes(world):
    w = world
    old, new = pair(w)
    set_cosine(w, old, new, 0.95)
    before = state(w)
    c = consolidator(w)
    [found] = c.suggestions()
    assert (found.kept_id, found.copy_id) == (old, new) and found.cosine == pytest.approx(0.95, abs=1e-4)
    assert offered(c) == [(old, new)] and state(w) == before


@pytest.mark.parametrize(("cosine", "expected"), [(0.875, False), (0.885, True)])
def test_the_cosine_floor_is_088(world, cosine, expected):
    w = world
    old, new = pair(w)
    set_cosine(w, old, new, cosine)
    assert bool(offered(consolidator(w))) is expected


@pytest.mark.parametrize("direction", [0, 1])
@pytest.mark.parametrize(("entailment", "expected"), [(0.69, False), (0.71, True)])
def test_entailment_is_needed_in_both_directions(world, direction, entailment, expected):
    w = world
    old, new = pair(w)
    set_cosine(w, old, new, 0.95)
    texts = [get(w, old).content, get(w, new).content]
    nli = Entails()
    nli.value[texts[direction], texts[1 - direction]] = entailment
    assert bool(offered(consolidator(w, nli))) is expected


def expiring(w: World, ident: str) -> None:
    w.search.memory.set_time_window(ident, Actor.HUMAN, start_time=None, expires_at=NOW + 900 * DAY)


def starting(w: World, ident: str) -> None:
    w.search.memory.set_time_window(ident, Actor.HUMAN, start_time=NOW - 900 * DAY, expires_at=None)


def chat_hold(w: World, ident: str) -> None:
    import json

    w.store.put_setting(forget.PENDING_KEY, json.dumps({"rq_madeup": [ident]}))


BLOCKS = {
    "archived": lambda w, i: w.search.memory.archive(i, Actor.HUMAN, "made-up"),
    "deleted": lambda w, i: w.search.delete(i, Actor.HUMAN, WHY),
    "restricted": lambda w, i: w.search.memory.set_flags(i, Actor.HUMAN, restricted=True),
    "dont_raise": lambda w, i: w.search.memory.set_flags(i, Actor.HUMAN, dont_raise=True),
    "held by Forget": lambda w, i: forget.Forgetting(w.search).start(("memory", i), Actor.HUMAN),
    "held by the chat": chat_hold,
    "another end": expiring,
    "another start": starting,
}


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("block", BLOCKS)
def test_what_may_not_be_offered_or_merged(world, block, which):
    w = world
    both = pair(w)
    set_cosine(w, *both, 0.95)
    assert offered(consolidator(w))  # control
    BLOCKS[block](w, both[which])
    before = state(w)
    c = consolidator(w)
    assert offered(c) == []
    with pytest.raises(REFUSED):
        c.merge(*both, Actor.HUMAN)
    assert state(w) == before


@pytest.mark.parametrize("different", [
    pytest.param({"kind": Kind.SEMANTIC}, id="kind"),
    pytest.param({"by": SourceType.AI_INFERENCE}, id="source type"),
    pytest.param({"protected": True}, id="protected"),
])
def test_unlike_or_protected_memories_are_not_merged(world, different):
    w = world
    old = add(w, "keeps the zqledger in the hall")
    new = add(w, "keeps a zqledger in the hall cupboard", **different)
    set_cosine(w, old, new, 0.95)
    before = state(w)
    c = consolidator(w)
    assert offered(c) == []
    for ids in ((old, new), (new, old)):
        with pytest.raises(REFUSED):
            c.merge(*ids, Actor.HUMAN)
    assert state(w) == before


def test_a_memory_is_not_merged_with_itself(world):
    old, _new = pair(world)
    with pytest.raises(REFUSED):
        consolidator(world).merge(old, old, Actor.HUMAN)
    assert get(world, old).status is Status.ACTIVE


def test_merge_does_not_need_an_offer(world):
    w = world
    old, new = add(w, "likes zqtea"), add(w, "files zqpapers on Fridays")
    c = consolidator(w)
    assert offered(c) == []
    assert isinstance(c.merge(old, new, Actor.HUMAN), int)
    is_archived(w, new)


def test_a_refused_pair_is_not_offered_again(world):
    w = world
    old, new = pair(w)
    set_cosine(w, old, new, 0.95)
    records = [get(w, old), get(w, new)]
    consolidator(w).refuse(old, new, Actor.HUMAN)
    for _ in range(2):
        assert offered(consolidator(w)) == [] and consolidator(w).recent() == []
        assert [get(w, old), get(w, new)] == records
        w.restart()


def test_without_the_real_model_there_are_no_suggestions(world, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("made-up: the model is not there")

    monkeypatch.setattr(pair_signals, "Nli", fail)
    monkeypatch.setattr(mod(), "Nli", fail, raising=False)
    w = world
    set_cosine(w, *pair(w), 0.95)
    assert mod().Consolidator(w.search).suggestions() == []


@pytest.mark.parametrize("actor", NOT_PEOPLE)
def test_only_the_person_changes_anything(world, actor):
    w = world
    old, new = pair(w)
    third, fourth = add(w, "went zqsailing in May"), add(w, "went zqsailing in June")
    c = consolidator(w)
    merge_id = c.merge(third, fourth, Actor.HUMAN)
    before = state(w)
    for step in (lambda: c.merge(old, new, actor), lambda: c.refuse(old, new, actor),
                 lambda: c.summarise([old, new], "keeps a zqledger", actor), lambda: c.undo(merge_id, actor)):
        with pytest.raises(RuleViolation):
            step()
    assert state(w) == before


# --- merge: versions and evidence are kept --------------------------------------------------------------------------


def turn_pair(w: World) -> tuple[str, str, tuple, tuple]:
    first, second = w.turn("I keep the zqledger in the hall"), w.turn("my zqledger lives in the hall cupboard")
    old = add(w, "keeps the zqledger in the hall", source_ref=first[1])
    new = add(w, "keeps a zqledger in the hall cupboard", source_ref=second[1])
    return old, new, first, second


def test_a_merge_keeps_the_words_versions_and_links_of_both(world):
    w = world
    old, new, first, second = turn_pair(w)
    w.search.update_content(new, "keeps a zqledger in the hall dresser", Actor.HUMAN, "moved")
    belief = add(w, "probably tidy", by=SourceType.AI_INFERENCE)
    w.search.memory.link_evidence(belief, new, EvidenceRole.SUPPORTS, EvidenceKind.REPORTED, Strength.STRONG,
                                  Actor.HUMAN)
    kept_before, copy_before = get(w, old), get(w, new)
    copy_versions = w.store.list_versions(new)
    evidence = w.store.evidence_for(belief)

    consolidator(w).merge(old, new, Actor.HUMAN)

    kept, copy = get(w, old), get(w, new)
    assert (kept.content, kept.status, kept.version) == (kept_before.content, Status.ACTIVE, kept_before.version + 1)
    last = w.store.list_versions(old)[-1]
    assert last.content == kept_before.content and "merged" in last.reason
    is_archived(w, new)
    assert copy.content == copy_before.content and w.store.list_versions(new) == copy_versions
    assert w.store.evidence_for(belief) == evidence and get(w, belief).status is Status.ACTIVE

    assert w.db.execute("SELECT 1 FROM lineage WHERE output_id = ? AND input_id = ? AND method = 'merged'",
                        (old, new)).fetchone()
    assert {("memory", new), first, second} <= lineage.ancestors(w.store, ("memory", old))
    assert ("turn", second[1]) in lineage.ancestors(w.store, ("memory", new))
    for turn in (first, second):
        assert w.db.execute("SELECT text FROM turns WHERE turn_id = ?", (turn[1],)).fetchone()[0]


def test_the_copy_is_never_brought_up(world):
    w = world
    old, new = pair(w)
    assert {old, new} <= seen(w, "zqledger hall cupboard")  # control
    consolidator(w).merge(old, new, Actor.HUMAN)
    for _ in range(2):
        found = seen(w, "zqledger hall cupboard")
        assert old in found and new not in found
        w.restart()


def test_the_copys_sources_count_for_the_kept_memory_until_undone(world):
    from eq_memory import trust

    w = world
    old, new, _first, _second = turn_pair(w)
    assert str(trust.status(w.store, ("memory", old)).status) == "verified"
    c = consolidator(w)
    merge_id = c.merge(old, new, Actor.HUMAN)
    assert str(trust.status(w.store, ("memory", old)).status) == "independently_confirmed"
    c.undo(merge_id, Actor.HUMAN)
    assert str(trust.status(w.store, ("memory", old)).status) == "verified"
    assert ("memory", new) not in lineage.ancestors(w.store, ("memory", old))
    assert ("memory", old) not in lineage.descendants(w.store, ("memory", new))


def test_adding_the_copys_words_again_returns_the_kept_memory(world):
    w = world
    old, new = pair(w)
    words_of_copy = get(w, new).content
    consolidator(w).merge(old, new, Actor.HUMAN)
    count = len(list(w.store.iter_ids()))
    assert add(w, words_of_copy) == old and add(w, words_of_copy.upper() + "!") == old
    assert len(list(w.store.iter_ids())) == count
    is_archived(w, new)


def test_recent_lists_what_can_be_undone(world):
    w = world
    old, new = pair(w)
    one, two = add(w, "went zqsailing in May"), add(w, "went zqsailing in June")
    c = consolidator(w)
    merge_id = c.merge(old, new, Actor.HUMAN)
    summary = c.summarise([one, two], "went zqsailing twice", Actor.HUMAN)
    found = {m.kind: m for m in c.recent()}
    assert set(found) == {"merged", "summary"}
    merged, summed = found["merged"], found["summary"]
    assert (merged.merge_id, merged.kept_id, list(merged.other_ids), merged.at) == (merge_id, old, [new], w.clock[0])
    assert summed.kept_id == summary.memory_id and sorted(summed.other_ids) == sorted([one, two])


# --- summaries -------------------------------------------------------------------------------------------------------


def outings(w: World, n: int = 3) -> list[str]:
    return [add(w, f"went zqsailing on outing {i}") for i in range(n)]


def test_a_summary_rests_on_all_its_originals_and_archives_them(world):
    w = world
    originals = outings(w)
    words_before = [get(w, i).content for i in originals]
    record = consolidator(w).summarise(originals, "often goes zqsailing", Actor.HUMAN)
    summary = record.memory_id
    assert (record.kind, record.source_type, record.status, record.content) == (
        Kind.SEMANTIC, SourceType.AI_INFERENCE, Status.ACTIVE, "often goes zqsailing")
    for ident, text in zip(originals, words_before, strict=True):
        is_archived(w, ident)
        assert get(w, ident).content == text
    rows = w.db.execute("SELECT group_id, input_id FROM lineage WHERE output_id = ? AND group_id IS NOT NULL",
                        (summary,)).fetchall()
    assert len({r[0] for r in rows}) == 1 and sorted(r[1] for r in rows) == sorted(originals)
    assert not w.db.execute("SELECT 1 FROM memory_statements WHERE memory_id = ?", (summary,)).fetchone()
    assert seen(w, "zqsailing outing") == {summary}


@pytest.mark.parametrize("case", ["one", "the same twice", "empty text", "a goal", "protected", "restricted",
                                  "dont_raise", "archived", "deleted", "held by Forget", "held by the chat"])
def test_what_may_not_be_summed_up(world, case):
    w = world
    one, two = outings(w, 2)
    ids, text = [one, two], "often goes zqsailing"
    if case == "one":
        ids = [one]
    elif case == "the same twice":
        ids = [one, one]
    elif case == "empty text":
        text = "   "
    elif case in ("a goal", "protected"):
        extra = {"kind": Kind.GOAL} if case == "a goal" else {"protected": True}
        ids = [one, add(w, "wants to sail to zqharbour", **extra)]
    else:
        BLOCKS[case](w, two)
    before = state(w)
    with pytest.raises(REFUSED):
        consolidator(w).summarise(ids, text, Actor.HUMAN)
    assert state(w) == before


def test_episodic_and_semantic_memories_can_be_summed_up_together(world):
    w = world
    ids = [add(w, "went zqsailing in May"), add(w, "owns a zqdinghy", kind=Kind.SEMANTIC)]
    assert consolidator(w).summarise(ids, "sails a zqdinghy", Actor.HUMAN).kind is Kind.SEMANTIC


# --- undo ------------------------------------------------------------------------------------------------------------


def test_undo_puts_the_copy_back_and_an_edit_made_since_stays(world):
    w = world
    old, new = pair(w)
    c = consolidator(w)
    before = get(w, new)
    merge_id = c.merge(old, new, Actor.HUMAN)
    w.search.update_content(old, "keeps the zqledger in the study", Actor.HUMAN, "moved")
    c.undo(merge_id, Actor.HUMAN)
    is_restored(w, new)
    assert get(w, new).content == before.content and get(w, old).content == "keeps the zqledger in the study"
    assert {old, new} <= seen(w, "zqledger hall cupboard study") and c.recent() == []
    with pytest.raises(REFUSED):
        c.undo(merge_id, Actor.HUMAN)


def test_undoing_a_summary_deletes_it_and_restores_the_originals(world):
    w = world
    originals = outings(w)
    c = consolidator(w)
    summary = c.summarise(originals, "often goes zqsummarised", Actor.HUMAN).memory_id
    slot = get(w, summary).slot_id
    migrations.make_backup(w.path)
    [entry] = c.recent()
    c.undo(entry.merge_id, Actor.HUMAN)
    assert get(w, summary).status is Status.DELETED and c.recent() == []
    assert slot not in w.store.get_embeddings([slot])
    assert raw_hits(w.data, ["zqsummarised"]) == []
    for ident in originals:
        is_restored(w, ident)


@pytest.mark.parametrize("kind", ["merged", "summary"])
def test_undo_is_possible_for_30_days_only(world, kind):
    w = world
    ids = outings(w, 2)
    c = consolidator(w)
    if kind == "merged":
        c.merge(*ids, Actor.HUMAN)
    else:
        c.summarise(ids, "often goes zqsailing", Actor.HUMAN)
    [entry] = c.recent()
    w.clock[0] += 29 * DAY
    assert [m.merge_id for m in c.recent()] == [entry.merge_id]
    w.clock[0] += 2 * DAY
    assert c.recent() == []
    before = state(w)
    with pytest.raises(REFUSED):
        c.undo(entry.merge_id, Actor.HUMAN)
    assert state(w) == before
    is_archived(w, ids[1])


def test_an_unknown_merge_cannot_be_undone(world):
    with pytest.raises(REFUSED):
        consolidator(world).undo(987654, Actor.HUMAN)


# --- expiry, fading and protected memories ---------------------------------------------------------------------------


def test_run_due_archives_what_expired_at_most_once_a_day(world):
    w = world
    w.clock[0] = NOW
    end = NOW + DAY
    gone = add(w, "parking permit zqalpha", expires_at=end)
    kept = add(w, "lasting fact zqbeta")
    later = add(w, "visitor pass zqgamma", expires_at=NOW + 900 * DAY)
    goal = add(w, "finish the zqthesis", kind=Kind.GOAL, expires_at=end)
    flagged = add(w, "passport zqdelta", protected=True, expires_at=end)
    soon = add(w, "library loan zqepsilon", expires_at=NOW + 3 * DAY)
    w.clock[0] = NOW + 2 * DAY
    assert consolidator(w).run_due() == [gone]
    record = get(w, gone)
    assert record.status is Status.ARCHIVED and record.content == "parking permit zqalpha"  # never erased
    for ident in (kept, later, goal, flagged, soon):
        assert get(w, ident).status is Status.ACTIVE, ident
    w.restart()
    w.clock[0] = NOW + 2 * DAY + DAY - 1000
    new = add(w, "cinema ticket zqzeta", expires_at=NOW + 2 * DAY)
    assert consolidator(w).run_due() == [] and get(w, new).status is Status.ACTIVE
    w.clock[0] = NOW + 4 * DAY
    assert sorted(consolidator(w).run_due()) == sorted([soon, new])


def test_run_due_accepts_the_time(world):
    w = world
    w.clock[0] = NOW
    gone = add(w, "parking permit zqalpha", expires_at=NOW + DAY)
    assert consolidator(w).run_due(now=NOW + 2 * DAY) == [gone]


def test_fading_lists_faded_unprotected_memories_and_changes_nothing(world):
    w = world
    faded = add(w, "saw a zqheron once")
    goal = add(w, "finish the zqthesis", kind=Kind.GOAL)
    flagged = add(w, "passport zqdelta", protected=True)
    w.clock[0] = get(w, faded).created_at + 1000
    assert faded not in consolidator(w).fading()  # control: fresh
    w.clock[0] += 3650 * DAY
    before = state(w)
    listed = consolidator(w).fading()
    assert faded in listed and not {goal, flagged} & set(listed) and state(w) == before


def test_protected_memories_are_untouched_by_everything(world):
    w = world
    goals = [add(w, "finish the zqthesis soon", kind=Kind.GOAL), add(w, "finish the zqthesis this year",
                                                                     kind=Kind.GOAL)]
    mine = [add(w, "allergic to zqnuts", protected=True), add(w, "has a zqnut allergy", protected=True)]
    set_cosine(w, *goals, 0.99)
    set_cosine(w, *mine, 0.99)
    before = [get(w, i) for i in goals + mine]
    w.clock[0] += 3650 * DAY
    c = consolidator(w)
    assert offered(c) == [] and c.run_due() == [] and c.fading() == []
    for ids in (goals, mine):
        for step in (lambda ids=ids: c.merge(*ids, Actor.HUMAN),
                     lambda ids=ids: c.summarise(ids, "zqsummary", Actor.HUMAN)):
            with pytest.raises(REFUSED):
                step()
    assert [get(w, i) for i in goals + mine] == before


# --- deleting: the same fact must not stay behind ---------------------------------------------------------------------


class Planted:
    """Linked sets of made-up memories. Every memory has a word of its own in its current text and another in an old
    version, so that each place can be shown to hold it first and not to hold it afterwards."""

    def __init__(self, w: World) -> None:
        self.w, self.c = w, consolidator(w)
        self.spare = iter(words(40))
        self.id: dict[str, str] = {}
        self.needles: dict[str, list[str]] = {}
        self.vectors: dict[str, bytes] = {}
        self.slots: dict[str, int] = {}
        self.backup_first = False
        self.first_backup: Path | None = None

    def plant(self, name: str, ident: str | None = None, source: str | None = None) -> str:
        """A memory with two versions; `ident` adds a second version to one that exists (a summary)."""
        w, first, second = self.w, next(self.spare), next(self.spare)
        if ident is None:
            ident = add(w, first, source_ref=source)
            self.needles[name] = [first, second]
        else:
            self.needles[name] = [get(w, ident).content.split()[0], second]
        w.search.update_content(ident, second, Actor.HUMAN, "reworded")
        self.id[name] = ident
        record = get(w, ident)
        self.slots[name] = record.slot_id
        self.vectors[name] = bytes(w.db.execute("SELECT vector FROM embeddings WHERE slot_id = ?",
                                                (record.slot_id,)).fetchone()[0])
        return ident

    def _before_tying(self) -> None:
        if self.backup_first and self.first_backup is None:
            self.first_backup = migrations.make_backup(self.w.path)

    def merge(self, kept: str, copy: str) -> None:
        self._before_tying()
        self.c.merge(self.id[kept], self.id[copy], Actor.HUMAN)

    def summarise(self, name: str, originals: str) -> None:
        self._before_tying()
        text = next(self.spare)
        record = self.c.summarise([self.id[n] for n in originals.split()], text, Actor.HUMAN)
        self.plant(name, record.memory_id)

    def places(self, name: str) -> set[str]:
        """Where this memory can still be found."""
        w, db, ident = self.w, self.w.db, self.id[name]
        out = set()
        if any(n in (r[0] or "") for table in ("memories", "memory_versions")
               for r in db.execute(f"SELECT content FROM {table} WHERE memory_id = ?", (ident,))
               for n in self.needles[name]):
            out.add("live")
        if db.execute("SELECT 1 FROM embeddings WHERE slot_id = ?", (self.slots[name],)).fetchone():
            out.add("vectors")
        saved = w.path.with_suffix(".tvim")
        if saved.exists() and turbovec.IdMapIndex.load(str(saved)).contains(self.slots[name]):
            out.add("index")
        if any("backups/" in hit for hit in raw_hits(w.data, self.needles[name])):
            out.add("backups")
        return out

    def assert_present(self, *names: str) -> None:
        for name in names:
            assert self.places(name) == {"live", "vectors", "index", "backups"}, name
            old, new = self.needles[name]
            hits = raw_hits(self.w.data, [old, new], [self.vectors[name]])
            assert any(h.endswith(f":{old}") for h in hits) and any(h.endswith(f":{new}") for h in hits), name
            assert any(h.endswith("vector0") for h in hits), name

    def assert_gone(self, *names: str) -> None:
        for name in names:
            record = get(self.w, self.id[name])
            assert record.status is Status.DELETED and record.content == "", name
            assert self.w.store.list_versions(self.id[name]) == [], name
            assert self.places(name) == set(), name
            assert raw_hits(self.w.data, self.needles[name], [self.vectors[name]]) == [], name


def pair_shape(p: Planted) -> None:
    for name in ["a", "b"]:
        p.plant(name)
    p.merge("a", "b")


def fan_shape(p: Planted) -> None:
    for name in ["a", "b", "c"]:
        p.plant(name)
    p.merge("a", "b")
    p.merge("a", "c")


def chain_shape(p: Planted) -> None:
    for name in ["a", "b", "c"]:
        p.plant(name)
    p.merge("b", "c")
    p.merge("a", "b")


def summary_shape(p: Planted) -> None:
    for name in ["a", "b", "d"]:
        p.plant(name)
    p.summarise("s", "a b d")


def merged_summary_shape(p: Planted) -> None:
    for name in ["a", "b", "d"]:
        p.plant(name)
    p.merge("a", "b")
    p.summarise("s", "a d")


def double_summary_shape(p: Planted) -> None:
    for name in ["a", "b", "d"]:
        p.plant(name)
    p.summarise("s", "a b")
    p.summarise("t", "s d")


# shape, the memory deleted, everything that goes with it, what is restored
CASES = [
    (pair_shape, "a", "a b", ""),
    (pair_shape, "b", "a b", ""),
    (fan_shape, "a", "a b c", ""),
    (fan_shape, "c", "a b c", ""),
    (chain_shape, "a", "a b c", ""),
    (chain_shape, "c", "a b c", ""),
    (chain_shape, "b", "a b c", ""),
    (summary_shape, "s", "s a b d", ""),
    (summary_shape, "a", "a s", "b d"),
    (merged_summary_shape, "b", "a b s", "d"),
    (merged_summary_shape, "a", "a b s", "d"),
    (merged_summary_shape, "d", "d s", "a"),
    (merged_summary_shape, "s", "s a b d", ""),
    (double_summary_shape, "a", "a s t", "b d"),
    (double_summary_shape, "s", "s a b t", "d"),
    (double_summary_shape, "t", "t s d a b", ""),
]
CASE_IDS = [f"{shape.__name__[:-6]}, delete {target}" for shape, target, _, _ in CASES]
FEW = [CASES[i] for i in (1, 7, 8, 9, 13)]
FEW_IDS = [CASE_IDS[i] for i in (1, 7, 8, 9, 13)]


def planted(w: World, shape) -> Planted:
    p = Planted(w)
    shape(p)
    migrations.make_backup(w.path)
    p.assert_present(*p.id)
    return p


def assert_after(p: Planted, goes: str, restored: str) -> None:
    p.assert_gone(*goes.split())
    for name in restored.split():
        is_restored(p.w, p.id[name])
    for name in set(p.id) - set(goes.split()):
        assert get(p.w, p.id[name]).status is not Status.DELETED, name
        assert {"live", "vectors", "index"} <= p.places(name), name
    left = {p.id[n] for n in goes.split()}
    listed = {i for m in consolidator(p.w).recent() for i in (m.kept_id, *m.other_ids)}
    assert not listed & left


def via_search(w: World, ident: str) -> None:
    w.search.delete(ident, Actor.HUMAN, WHY)


def via_deletion(w: World, ident: str) -> None:
    Deletion(w.search).delete(ident, Actor.HUMAN, WHY)


def via_purge(w: World, ident: str) -> None:
    created = get(w, ident).created_at
    w.search.memory.set_time_window(ident, Actor.HUMAN, start_time=None, expires_at=created + 1)
    w.search.purge_expired(now=created + DAY)


def via_forget(w: World, ident: str, **options):
    f = forget.Forgetting(w.search, clock=lambda: w.clock[0], **options)
    preview = f.start(("memory", ident), Actor.HUMAN)
    return f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)


ROUTES = {"search": via_search, "deletion": via_deletion, "purge": via_purge, "forget": via_forget}


@pytest.mark.parametrize(("shape", "target", "goes", "restored"), CASES, ids=CASE_IDS)
@pytest.mark.parametrize("route", ROUTES)
def test_every_delete_route_takes_the_whole_linked_set(world, route, shape, target, goes, restored):
    p = planted(world, shape)
    ROUTES[route](world, p.id[target])
    assert_after(p, goes, restored)
    world.restart()
    p.assert_gone(*goes.split())
    assert not {p.id[n] for n in goes.split()} & seen(world, "anything", user_initiated=True)


@pytest.mark.parametrize(("shape", "target", "goes", "restored"), CASES, ids=CASE_IDS)
def test_the_memory_service_delete_takes_the_whole_linked_set(world, shape, target, goes, restored):
    p = planted(world, shape)
    world.search.memory.delete(p.id[target], Actor.HUMAN, WHY)
    left_of_target = p.places(target)
    assert "live" not in left_of_target
    for name in goes.split():
        record = get(world, p.id[name])
        assert record.status is Status.DELETED and record.content == "", name
        assert world.store.list_versions(p.id[name]) == [] and p.places(name) <= left_of_target, name
    for name in restored.split():
        is_restored(world, p.id[name])


@pytest.mark.parametrize(("shape", "target", "goes", "restored"), CASES, ids=CASE_IDS)
def test_forget_shows_and_holds_the_whole_set_before_anything_goes(world, shape, target, goes, restored):
    p = planted(world, shape)
    f = forget.Forgetting(world.search)
    preview = f.start(("memory", p.id[target]), Actor.HUMAN)
    expected = {("memory", p.id[n]) for n in goes.split()}
    for _ in range(2):
        preview = f.preview(preview.request_id)
        assert {n for n in preview.erase if n[0] == "memory"} == expected
        assert expected <= forget.held(world.store)
        assert not {i for _, i in expected} & seen(world, "anything", user_initiated=True)
        p.assert_present(*p.id)
        world.restart()
        f = forget.Forgetting(world.search)
    f.cancel(preview.request_id, Actor.HUMAN)
    assert not expected & forget.held(world.store)
    p.assert_present(*p.id)


@pytest.mark.parametrize("step", ["database", "vector_index", "backups", "sweep"])
@pytest.mark.parametrize(("shape", "target", "goes", "restored"), FEW, ids=FEW_IDS)
def test_a_forget_stopped_at_any_step_is_finished_at_the_next_open(world, shape, target, goes, restored, step):
    p = planted(world, shape)

    def stop(name: str) -> None:
        if name == step:
            raise Crash(name)

    with pytest.raises(Crash):
        via_forget(world, p.id[target], after_step=stop)
    world.restart()
    assert_after(p, goes, restored)


@pytest.mark.parametrize("step", ["database", "vector_index", "backups"])
@pytest.mark.parametrize(("shape", "target", "goes", "restored"), FEW, ids=FEW_IDS)
def test_a_deletion_stopped_at_any_step_is_finished_at_the_next_open(world, shape, target, goes, restored, step):
    p = planted(world, shape)

    def stop(name: str) -> None:
        if name == step:
            raise Crash(name)

    with pytest.raises(Crash):
        Deletion(world.search, after_step=stop).delete(p.id[target], Actor.HUMAN, WHY)
    world.restart()
    assert_after(p, goes, restored)


@pytest.mark.parametrize(("shape", "target", "goes", "restored"), FEW, ids=FEW_IDS)
def test_the_set_is_still_tied_after_a_restart_and_after_the_30_days(world, shape, target, goes, restored):
    p = planted(world, shape)
    world.restart()
    world.clock[0] += 400 * DAY
    assert consolidator(world).recent() == []
    via_search(world, p.id[target])
    assert_after(p, goes, restored)


@pytest.mark.parametrize("when", ["before tying", "after tying"])
@pytest.mark.parametrize(("shape", "target", "goes", "restored"), FEW, ids=FEW_IDS)
def test_restoring_a_backup_does_not_bring_the_set_back(world, shape, target, goes, restored, when):
    p = Planted(world)
    p.backup_first = when == "before tying"
    shape(p)
    earlier = p.first_backup or migrations.make_backup(world.path)
    via_search(world, p.id[target])
    assert earlier.exists()
    world.restore(earlier)
    for name in goes.split():
        record = get(world, p.id[name])  # None: made after the backup, so not there at all
        assert record is None or (record.status is Status.DELETED and record.content == ""), name
        assert raw_hits(world.data, p.needles[name]) == [], name


@pytest.mark.parametrize("shape", [pair_shape, summary_shape])
def test_a_purge_of_memories_that_are_tied_to_each_other_does_not_fail(world, shape):
    w = world
    p = Planted(w)
    for name in ("a", "b", "d"):
        p.plant(name)
    for name in ("a", "b", "d"):
        w.search.memory.set_time_window(p.id[name], Actor.HUMAN, start_time=None, expires_at=NOW + DAY)
    if shape is pair_shape:
        p.merge("a", "b")
    else:
        p.summarise("s", "a b")
    migrations.make_backup(w.path)
    w.search.purge_expired(now=NOW + 2 * DAY)
    p.assert_gone(*p.id)


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(("target", "other"), [("a", "b"), ("b", "a")], ids=["delete kept", "delete copy"])
def test_an_undone_merge_ties_nothing(world, route, target, other):
    p = planted(world, pair_shape)
    [entry] = p.c.recent()
    p.c.undo(entry.merge_id, Actor.HUMAN)
    ROUTES[route](world, p.id[target])
    p.assert_gone(target)
    is_restored(world, p.id[other])
    assert {"live", "vectors", "index"} <= p.places(other)


def test_an_undone_summary_leaves_its_originals_independent(world):
    p = planted(world, summary_shape)
    [entry] = p.c.recent()
    p.c.undo(entry.merge_id, Actor.HUMAN)
    p.assert_gone("s")
    via_search(world, p.id["a"])
    p.assert_gone("a")
    for name in ("b", "d"):
        is_restored(world, p.id[name])
        assert {"live", "vectors", "index"} <= p.places(name)


@pytest.mark.parametrize(("shape", "undone", "target", "goes"), [
    (fan_shape, "b", "a", "a c"),
    (fan_shape, "b", "b", "b"),
    (chain_shape, "b", "a", "a"),
    (chain_shape, "b", "b", "b c"),
    (chain_shape, "b", "c", "b c"),
], ids=["fan, delete kept", "fan, delete the undone copy", "chain, delete top", "chain, delete middle",
        "chain, delete bottom"])
def test_undoing_one_merge_leaves_the_others_tied(world, shape, undone, target, goes):
    p = planted(world, shape)
    [entry] = [m for m in p.c.recent() if list(m.other_ids) == [p.id[undone]]]
    p.c.undo(entry.merge_id, Actor.HUMAN)
    via_search(world, p.id[target])
    p.assert_gone(*goes.split())
    for name in set(p.id) - set(goes.split()):
        assert get(world, p.id[name]).status is not Status.DELETED, name
        assert "live" in p.places(name), name


def test_a_deleted_set_cannot_be_undone_back_to_life(world):
    p = planted(world, pair_shape)
    [entry] = p.c.recent()
    via_search(world, p.id["a"])
    before = state(world)
    with pytest.raises(REFUSED):
        p.c.undo(entry.merge_id, Actor.HUMAN)
    assert state(world) == before
    p.assert_gone("a", "b")


@pytest.mark.parametrize(("shape", "target", "keep"), [(pair_shape, "a", "b"), (summary_shape, "s", "d")])
def test_the_person_may_keep_one_of_the_set(world, shape, target, keep):
    p = planted(world, shape)
    f = forget.Forgetting(world.search)
    preview = f.start(("memory", p.id[target]), Actor.HUMAN)
    preview = f.keep(preview.request_id, ("memory", p.id[keep]), Actor.HUMAN)
    assert ("memory", p.id[keep]) not in preview.erase
    f.confirm(preview.request_id, preview.stamp, Actor.HUMAN)
    assert get(world, p.id[keep]).status is not Status.DELETED and "live" in p.places(keep)
    p.assert_gone(*(set(p.id) - {keep}))


def turn_words(w: World, turn: tuple) -> str:
    return w.db.execute("SELECT text FROM turns WHERE turn_id = ?", (turn[1],)).fetchone()[0]


def said_pair(w: World) -> tuple[Planted, list[tuple]]:
    p = Planted(w)
    turns = [w.turn("said first zqmessageone"), w.turn("said again zqmessagetwo")]
    p.plant("a", source=turns[0][1])
    p.plant("b", source=turns[1][1])
    return p, turns


@pytest.mark.parametrize("target", ["a", "b"])
def test_forgetting_either_of_a_merged_pair_erases_both_messages(world, target):
    w = world
    p, turns = said_pair(w)
    p.merge("a", "b")
    migrations.make_backup(w.path)
    assert raw_hits(w.data, ["zqmessageone", "zqmessagetwo"])
    via_forget(w, p.id[target])
    assert [turn_words(w, t) for t in turns] == ["", ""]
    assert raw_hits(w.data, ["zqmessageone", "zqmessagetwo"]) == []


def test_after_undo_forgetting_the_kept_memory_leaves_the_other_message(world):
    w = world
    p, turns = said_pair(w)
    p.merge("a", "b")
    [entry] = p.c.recent()
    p.c.undo(entry.merge_id, Actor.HUMAN)
    via_forget(w, p.id["a"])
    assert turn_words(w, turns[0]) == "" and turn_words(w, turns[1])
    is_restored(w, p.id["b"])


@pytest.mark.parametrize(("target", "erased"), [("s", [True, True]), ("a", [True, False])])
def test_which_messages_go_with_a_summary(world, target, erased):
    w = world
    p, turns = said_pair(w)
    p.summarise("s", "a b")
    via_forget(w, p.id[target])
    assert [turn_words(w, t) == "" for t in turns] == erased


def test_deletion_coverage_of_the_merge_table(world):
    w = world
    p = planted(w, merged_summary_shape)
    p.c.refuse(add(w, "likes zqtea"), add(w, "likes zqcocoa"), Actor.HUMAN)
    columns = [r[1] for r in w.db.execute("PRAGMA table_info(memory_merges)")]
    assert columns and any(f.name.startswith("0017_") for f in Path(migrations.__file__).parent.glob("*.sql"))
    for column in columns:
        assert lineage.column_status("memory_merges", column) == "no_content", column
    held = repr([tuple(r) for r in w.db.execute("SELECT * FROM memory_merges")])
    assert not any(n in held for needles in p.needles.values() for n in needles) and "zq" not in held


def test_identical_words_after_a_deleted_merge_make_a_new_memory(world):
    w = world
    old, new = pair(w)
    text = get(w, new).content
    consolidator(w).merge(old, new, Actor.HUMAN)
    via_search(w, old)
    again = add(w, text)
    assert again not in (old, new) and get(w, again).status is Status.ACTIVE


# --- the draft --------------------------------------------------------------------------------------------------------


class Drafts:
    def __init__(self, reply: str) -> None:
        self.reply, self.sent = reply, []

    def chat(self, messages, system=None):
        self.sent.append((system, messages))
        return LlmResult(self.reply, "fake", 1, 1, 1.0, 1.0)


def test_the_draft_asks_the_local_model_about_the_originals(world):
    from eq_layer import memory_summary

    texts = ["sailed to Zqharbour in 2019", "sailed again in 2021"]
    client = Drafts("  Sailed to Zqharbour in 2019 and again in 2021.\n")
    before = state(world)
    assert memory_summary.draft(client, texts).strip() == "Sailed to Zqharbour in 2019 and again in 2021."
    assert len(client.sent) == 1 and all(t in str(client.sent[0]) for t in texts)
    assert state(world) == before


def test_unsupported_names_and_numbers_are_listed():
    from eq_layer.memory_summary import unsupported

    texts = ["sailed to Zqharbour in 2019 with Priya", "keeps 2 boats"]
    assert unsupported("Sailed to Zqharbour with Priya in 2019 and keeps 2 boats.", texts) == []
    assert unsupported("Keeps 2 boats.", texts) == []
    found = " ".join(unsupported("Sailed to Zqbay in 2031 with Marco and keeps 7 boats.", texts))
    for wrong in ("Zqbay", "2031", "Marco", "7"):
        assert wrong in found, wrong
    for right in ("Priya", "Zqharbour", "2019"):
        assert right not in found, right


# --- the window -------------------------------------------------------------------------------------------------------


@pytest.fixture
def app(tmp_path):
    return ChatApp(tmp_path / "chat", embedder=HashEmbedder())


def merged_in_app(app) -> tuple[str, str]:
    old = app.add_memory("keeps the zqledger in the hall")["id"]
    new = app.add_memory("keeps a zqledger in the hall cupboard")["id"]
    app._with_memory(lambda search: mod().Consolidator(search, nli=Entails()).merge(old, new, Actor.HUMAN))
    return old, new


def test_archived_memories_are_not_in_the_main_list(app):
    old, _new = merged_in_app(app)
    assert [m["id"] for m in app.list_memories()] == [old]


def test_deleting_in_the_window_takes_the_copy_too(app):
    old, new = merged_in_app(app)
    app.delete_memory(old)
    statuses = app._with_memory(lambda search: [search.store.get(i).status for i in (old, new)])
    assert statuses == [Status.DELETED, Status.DELETED] and app.list_memories() == []


def test_the_forget_preview_in_the_window_shows_the_copy(app):
    old, new = merged_in_app(app)
    preview = app.forget_start("memory", old)["preview"]
    assert {(i["kind"], i["id"]) for i in preview["erase"]} == {("memory", old), ("memory", new)}
    assert "keeps a zqledger in the hall cupboard" in [i["text"] for i in preview["erase"]]


def test_the_page_has_the_tidy_memory_card():
    page = (ROOT / "src/eq_ui/index.html").read_text()
    for needed in ("Tidy memory", "Merge", "Sum up", "Save", "Cancel", "Undo", "Forget"):
        assert needed in page, needed


# --- the real models on made-up pairs: written first, never reworded to pass -----------------------------------------


CACHE = Path("data/models")
REAL = pytest.mark.skipif(not (pair_signals.NLI_FILE.exists() and list(CACHE.glob("models--nomic*"))),
                          reason="models not downloaded (data/models)")
PAIRS = [
    ("I am allergic to peanuts.", "I'm allergic to peanuts.", True),
    ("My sister lives in Lisbon.", "My sister is living in Lisbon.", True),
    ("I work as a nurse at a children's hospital.", "I work as a nurse in a children's hospital.", True),
    ("I am allergic to peanuts.", "I am not allergic to peanuts.", False),
    ("My sister lives in Lisbon.", "My brother lives in Lisbon.", False),
    ("I go running on Tuesday mornings.", "I go running on Friday mornings.", False),
    ("I keep two cats at home.", "I work as a nurse at a children's hospital.", False),
]


@pytest.fixture(scope="module")
def real_models():
    from eq_memory.embedding import FastEmbedEmbedder

    return FastEmbedEmbedder(DEFAULT_MODEL, CACHE), pair_signals.Nli()


@REAL
@pytest.mark.parametrize(("first", "second", "same"), PAIRS)
def test_the_real_models_on_made_up_pairs(tmp_path, real_models, first, second, same):
    embedder, nli = real_models
    search = MemorySearch.open(tmp_path / "data", NS, embedder, "exact")
    try:
        ids = [search.add_memory(t, Kind.SEMANTIC, SourceType.USER, Actor.HUMAN).memory_id for t in (first, second)]
        found = mod().Consolidator(search, nli=nli).suggestions()
        assert [(s.kept_id, s.copy_id) for s in found] == ([tuple(ids)] if same else [])
    finally:
        search.close()


def test_every_pair_of_outings_can_be_offered_without_changing_anything(world):
    """Three alike memories: every pair is offered once, older first."""
    w = world
    ids = [add(w, f"keeps the zqledger in the hall {x}") for x in ("now", "today", "still")]
    for ident in ids:
        vector = np.zeros(256, np.float32)
        vector[0] = 1.0
        w.store.put_embedding(get(w, ident).slot_id, vector, w.search.embedder.name, w.search.embedder.version)
    before = state(w)
    assert sorted(offered(consolidator(w))) == sorted(itertools.combinations(ids, 2))
    assert state(w) == before


# --- independent review findings --------------------------------------------------------------------------------------


def two_summaries(w: World) -> tuple[list[str], list[str], str, str]:
    first = [add(w, "went zqsailing in May"), add(w, "went zqsailing in June")]
    second = [add(w, "went zqrowing in May"), add(w, "went zqrowing in June")]
    c = consolidator(w)
    one = c.summarise(first, "often goes zqsailing", Actor.HUMAN).memory_id
    two = c.summarise(second, "often goes zqrowing", Actor.HUMAN).memory_id
    return first, second, one, two


def merge_entry(c, kept: str):
    [entry] = [m for m in c.recent() if m.kind == "merged" and m.kept_id == kept]
    return entry


def summary_entry(c, summary: str):
    [entry] = [m for m in c.recent() if m.kind == "summary" and m.kept_id == summary]
    return entry


def assert_undo_refused(w: World, c, merge_id: int) -> None:
    before = state(w)
    with pytest.raises(REFUSED):
        c.undo(merge_id, Actor.HUMAN)
    assert state(w) == before


def deleted(w: World) -> set[str]:
    return {i for i in w.store.iter_ids() if get(w, i).status is Status.DELETED}


@pytest.mark.parametrize("side", ["kept", "copy"])
def test_a_summary_merged_with_another_cannot_be_undone_until_the_merge_is(world, side):
    w = world
    first, second, one, two = two_summaries(w)
    c = consolidator(w)
    c.merge(one, two, Actor.HUMAN)
    summary, originals = (one, first) if side == "kept" else (two, second)
    entry = summary_entry(c, summary)
    assert_undo_refused(w, c, entry.merge_id)

    c.undo(merge_entry(c, one).merge_id, Actor.HUMAN)
    assert deleted(w) == set()
    c.undo(entry.merge_id, Actor.HUMAN)
    assert deleted(w) == {summary}
    for ident in originals:
        is_restored(w, ident)
    is_restored(w, two if side == "kept" else one)
    for ident in (second if side == "kept" else first):
        is_archived(w, ident)


@pytest.mark.parametrize("side", ["summary kept", "summary the copy"])
def test_a_summary_merged_with_an_inference_cannot_be_undone_until_the_merge_is(world, side):
    w = world
    originals = outings(w, 2)
    c = consolidator(w)
    older = add(w, "seems to enjoy zqboats", kind=Kind.SEMANTIC, by=SourceType.AI_INFERENCE) \
        if side == "summary the copy" else None
    summary = c.summarise(originals, "often goes zqsailing", Actor.HUMAN).memory_id
    other = older or add(w, "likes going zqsailing", kind=Kind.SEMANTIC, by=SourceType.AI_INFERENCE)
    kept, copy = (summary, other) if older is None else (other, summary)
    c.merge(kept, copy, Actor.HUMAN)
    entry = summary_entry(c, summary)
    assert_undo_refused(w, c, entry.merge_id)

    c.undo(merge_entry(c, kept).merge_id, Actor.HUMAN)
    assert deleted(w) == set()
    is_restored(w, other)
    c.undo(entry.merge_id, Actor.HUMAN)
    assert deleted(w) == {summary}
    for ident in (*originals, other):
        is_restored(w, ident)


@pytest.mark.parametrize("route", ROUTES)
def test_a_backup_restored_after_deleting_an_original_leaves_no_original_stranded(world, route):
    w = world
    a, b = add(w, "zqharbour"), add(w, "zqmeadow")  # no shared word, so Forget holds neither for the other
    summary = consolidator(w).summarise([a, b], "zqoutdoors", Actor.HUMAN).memory_id
    backup = migrations.make_backup(w.path)
    ROUTES[route](w, a)
    is_restored(w, b)  # control: the deletion itself puts it back
    w.restore(backup)
    for _ in range(2):
        assert get(w, a).status is Status.DELETED and get(w, summary).status is Status.DELETED
        is_restored(w, b)
        assert b in seen(w, "zqmeadow")
        w.restart()


def label(w: World, ident: str, value: EmotionalLabel) -> None:
    w.search.memory.set_emotional_label(ident, value, Actor.HUMAN)


@pytest.mark.parametrize("labels", [
    (EmotionalLabel.PAINFUL, None), (None, EmotionalLabel.PAINFUL), (EmotionalLabel.PAINFUL, EmotionalLabel.FUN),
], ids=["older painful", "newer painful", "painful and fun"])
def test_memories_with_different_emotional_labels_are_not_merged(world, labels):
    w = world
    both = pair(w)
    set_cosine(w, *both, 0.95)
    assert offered(consolidator(w))  # control
    for ident, value in zip(both, labels, strict=True):
        if value:
            label(w, ident, value)
    before = state(w)
    c = consolidator(w)
    assert offered(c) == []
    with pytest.raises(REFUSED):
        c.merge(*both, Actor.HUMAN)
    assert state(w) == before


def test_memories_with_the_same_emotional_label_can_be_merged(world):
    w = world
    both = pair(w)
    set_cosine(w, *both, 0.95)
    for ident in both:
        label(w, ident, EmotionalLabel.PAINFUL)
    c = consolidator(w)
    assert offered(c) == [both]
    c.merge(*both, Actor.HUMAN)
    assert get(w, both[0]).emotional_label is EmotionalLabel.PAINFUL


@pytest.mark.parametrize("other", [None, EmotionalLabel.FUN], ids=["none", "fun"])
def test_originals_with_different_emotional_labels_are_not_summed_up(world, other):
    w = world
    ids = outings(w, 3)
    for ident in ids[:2]:
        label(w, ident, EmotionalLabel.PAINFUL)
    if other:
        label(w, ids[2], other)
    before = state(w)
    with pytest.raises(REFUSED):
        consolidator(w).summarise(ids, "often goes zqsailing", Actor.HUMAN)
    assert state(w) == before


def test_a_summary_carries_the_shared_emotional_label(world):
    w = world
    ids = outings(w, 2)
    for ident in ids:
        label(w, ident, EmotionalLabel.PAINFUL)
    record = consolidator(w).summarise(ids, "often goes zqsailing", Actor.HUMAN)
    assert record.emotional_label is EmotionalLabel.PAINFUL
    assert get(w, record.memory_id).emotional_label is EmotionalLabel.PAINFUL
