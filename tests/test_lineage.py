"""T-S2-15: memory lineage (design 27 sections 5, 6 and 12; D-097).

Written from the acceptance criteria before any implementation, by `test-author-lineage`, who does not build the stage.
The implementer makes these pass without changing them. All facts are made up. The canary words and the raw byte scan
come from the EXP-06 deletion harness (experiments/memory/exp06_delete/run.py), which these tests extend.

REQUIRED INTERFACE
==================
Migration `0012_*.sql`, plus the backfill. After an older database has been opened once with `SqliteMemoryStore.open`,
every existing item is linked or marked "origin unknown".

A node is a tuple `(kind, id)` of two strings. Kinds: "turn", "memory", "claim", "activity", "activity_item"
(the id of an activity item is `str(item_id)`).

View `lineage`: columns output_kind, output_id, input_kind, input_id, group_id, method.
  - group_id is NULL for a link that is not support (contradicting evidence, claim replaced_by). Otherwise inputs of
    one output with the same group_id were needed together; different group_ids support it independently, also
    across the tables the view reads.
  - replaced_by appears as output = the new claim, input = the old claim, group_id NULL.
  - method is one of said, observed, inferred, merged, corrected, copied.
Table `lineage_links`: output_kind, output_id, input_kind, input_id, group_id, method, maker, maker_version, at
  (an integer key column `link_id` is allowed). No UPDATE, DELETE or replacing INSERT, enforced by the database.

Module `eq_memory.lineage`:
  record(store, output, groups, *, method, maker, maker_version, at, contradicting=())
      The one shared writer of lineage_links. `groups` is a sequence of sequences of nodes; each inner sequence is one
      new group. `contradicting` nodes are written with group_id NULL. Joins the caller's transaction. Refuses (with
      RuleViolation or ValueError) an unknown kind or method and an id that is not an id (turn id shape:
      letters, digits, . _ : - ). Callers use it as `lineage.record(...)`, so that it can be replaced in a test.
      A source_ref that names a turn and the source of every activity item are written through it.
  descendants(store, node) -> set of nodes built on it through support links, at any depth (not the node itself)
  ancestors(store, node) -> set of nodes it was built on through support links, at any depth (not the node itself)
  fallen(store, erased_nodes) -> set of nodes (not the erased ones) for which every support group has an erased or
      fallen input, repeated until nothing new. A node with no support group never falls.
      All three read the view `lineage`.
  origin_unknown(store) -> set of nodes marked "origin unknown" that still have no support link. The mark is not a
      link: it never appears in the view. An item made with no source (a memory typed by hand, a mention with neither
      turn nor memory) is marked.
  unlinked(store) -> set of live (not deleted or forgotten) derived items with no support link and no such mark
  DERIVED -> a mapping or collection whose members (keys) include "memory", "claim", "activity", "activity_item"
  column_status(table, column) -> "covered" | "no_content" | None (not registered)
  file_status(path_relative_to_the_data_folder) -> "covered" | "no_content" | None (not registered)
"""

from __future__ import annotations

import importlib.util
import json
import os
import random
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from eq_core.clock import SystemClock
from eq_memory import lineage, migrations, sqlite_store
from eq_memory.delete import Deletion
from eq_memory.embedding import HashEmbedder
from eq_memory.export import export_memories
from eq_memory.model import (
    Actor,
    ConfidenceBand,
    DeleteReason,
    EmotionalLabel,
    EvidenceKind,
    EvidenceRole,
    ImportanceBy,
    Kind,
    Lifetime,
    MemoryRecord,
    Namespace,
    RuleViolation,
    SourceType,
    Status,
    Strength,
    TurnRole,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog
from eq_person import PersonModel
from eq_person import SourceType as Evidence
from eq_person.activities import Activities, Reading
from eq_person.progress import ProgressCheck
from eq_safety.resources.present import REGISTRY_FILE
from eq_safety.resources.refresh import set_consent
from eq_safety.resources.registry import CrisisRegistry
from eq_safety.state import JsonFileStateStore
from eq_ui.instance_lock import only_one_app

AUTHOR = "test-author-lineage"  # D-097: the deletion tests' author did not build the stage
ROOT = Path(__file__).resolve().parents[1]
NS = Namespace("synthetic")
NOW = 1_800_000_000_000
WHY = DeleteReason.USER_REQUESTED
METHODS = {"said", "observed", "inferred", "merged", "corrected", "copied"}


def _harness():
    spec = importlib.util.spec_from_file_location("exp06_run", ROOT / "experiments/memory/exp06_delete/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EXP06 = _harness()


def words(n: int) -> list[str]:
    rng = random.Random(215)
    return [EXP06.canary(rng) for _ in range(n)]


def raw_hits(data: Path, needles: list[str], vectors: list[bytes] | None = None) -> list[str]:
    return EXP06.raw_hits(SimpleNamespace(data=data), needles, vectors or [])


class Said:
    """Stands in for the local model that reads a message: the experiment is about links, not reading."""

    def __init__(self) -> None:
        self.next = Reading(False)

    def read(self, _text):
        return self.next

    def same(self, _message, _known):
        return True


class Refuses:
    def check(self, *_args):
        return "denied"


class World:
    """One data folder, opened through the real code paths."""

    def __init__(self, data: Path) -> None:
        self.data = data
        self.clock = [NOW]
        self.open()

    def open(self) -> None:
        self.search = MemorySearch.open(self.data, NS, HashEmbedder(), "turbovec")
        self.store = self.search.store
        self.path = self.store.path
        self.turns = TurnLog(self.store, lambda: self.clock[0])
        self.person = PersonModel(self.store, lambda: self.clock[0])
        self.reader = Said()
        self.activities = Activities(self.store, self.search.embedder, self.reader, lambda: self.clock[0])

    @property
    def db(self):
        return self.store.connection

    def close(self) -> None:
        self.store.close()

    def restart(self) -> None:
        self.close()
        self.open()

    def restore(self, backup: Path) -> None:
        self.close()
        migrations.restore(self.path, backup, namespace=str(NS))
        self.open()

    def turn(self, text: str) -> tuple:
        self.clock[0] += 1000
        return ("turn", self.turns.add_turn("conv-1", TurnRole.USER, text).turn_id)

    def memory(self, text: str, source: tuple | None = None, by: SourceType = SourceType.USER, **options) -> tuple:
        record = self.search.add_memory(text, Kind.EPISODIC, by, Actor.HUMAN,
                                        source_ref=source[1] if source else None, **options)
        return ("memory", record.memory_id)

    def supports(self, belief: tuple, evidence: tuple, role: EvidenceRole = EvidenceRole.SUPPORTS) -> None:
        self.search.memory.link_evidence(belief[1], evidence[1], role, EvidenceKind.REPORTED, Strength.STRONG,
                                         Actor.HUMAN)

    def claim(self, key: str, value: str, source: tuple, **options) -> tuple:
        ref = {"turn_id" if source[0] == "turn" else "memory_id": source[1]}
        return ("claim", self.person.observe(key, value, Evidence.USER_STATED, **ref, **options).claim_id)

    def mention(self, reading: Reading, source: tuple | None = None):
        self.reader.next = reading
        ref = {} if source is None else {"turn_id" if source[0] == "turn" else "memory_id": source[1]}
        self.clock[0] += 1000
        return self.activities.mention("x", **ref)

    def items(self, activity: tuple) -> dict[str, tuple]:
        rows = self.db.execute("SELECT item_id, text FROM activity_items WHERE activity_id = ?", (activity[1],))
        return {row[1]: ("activity_item", str(row[0])) for row in rows}

    def delete(self, memory: tuple, **options):
        return Deletion(self.search).delete(memory[1], Actor.HUMAN, WHY, **options)


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data")
    yield w
    w.close()


def view(db) -> set[tuple]:
    """(output, input, is_support) for every link."""
    rows = db.execute("SELECT output_kind, output_id, input_kind, input_id, group_id FROM lineage").fetchall()
    return {((r[0], r[1]), (r[2], r[3]), r[4] is not None) for r in rows}


def groups_of(db, node: tuple) -> list[frozenset]:
    """The distinct support groups of a node, each as the set of its inputs. The same input set twice counts once."""
    found: dict[object, set] = {}
    for group, kind, ident in db.execute(
            "SELECT group_id, input_kind, input_id FROM lineage WHERE output_kind = ? AND output_id = ? "
            "AND group_id IS NOT NULL", node):
        found.setdefault(group, set()).add((kind, ident))
    return sorted({frozenset(v) for v in found.values()}, key=sorted)


def stored_links(db) -> list[tuple]:
    return [tuple(r) for r in db.execute(
        "SELECT output_kind, output_id, input_kind, input_id, group_id, method, maker, maker_version, at "
        "FROM lineage_links ORDER BY 1, 2, 3, 4, 5, 6, 7, 8, 9")]


# --- the planted fact ------------------------------------------------------------------------------------------------


class Planted:
    """A made-up fact said in turn T1, built on through every existing path, beside things that must stay out."""

    def __init__(self, w: World, folder: Path) -> None:
        self.a, self.b, self.c = words(3)
        a, b = self.a, self.b
        self.t1 = w.turn(f"I keep the {a} ledger")
        self.t2 = w.turn(f"I water the {b} fern")
        self.t3 = w.turn(f"As I said, {a} glazing is my hobby")
        self.m1 = w.memory(f"keeps the {a} ledger", self.t1, idempotency_key="k-planted")
        w.search.update_content(self.m1[1], f"keeps the {a} ledger upstairs", Actor.HUMAN, "moved")
        w.search.memory.recall(self.m1[1])
        w.search.memory.set_emotional_label(self.m1[1], EmotionalLabel.FUN, Actor.HUMAN)
        self.m2 = w.memory(f"probably proud of the {a} ledger", by=SourceType.AI_INFERENCE)
        w.supports(self.m2, self.m1)
        self.m3 = w.memory(f"waters the {b} fern", self.t2)
        self.c1 = w.claim("skill", f"{a} bookkeeping", self.m1)  # rests on the memory, two steps below T1
        self.c2 = w.claim("hobby", f"{a} glazing", self.t1)
        w.claim("hobby", f"{a} glazing", self.t3)  # said again on its own, the same day
        self.c3 = w.claim("plant", f"{b} fern", self.t2)
        w.person.contradict("plant", f"{b} fern", Evidence.USER_STATED, turn_id=self.t1[1])
        first = w.mention(Reading(True, f"{a} kiln project", progress="progress", done=(f"{a} bricks",),
                                  remaining=(f"{a} chimney",), stopped_at=f"{a} mortar"), self.t1)
        self.act = ("activity", first.context.activity.activity_id)
        self.items = set(w.items(self.act).values())
        second = w.mention(Reading(True, f"{b} trellis", progress="progress", remaining=(f"{b} twine",)), self.m3)
        self.other_act = ("activity", second.context.activity.activity_id)
        self.other_items = set(w.items(self.other_act).values())
        project = folder / f"proj-{a}"
        project.mkdir(parents=True)
        check = ProgressCheck(w.store, w.activities, Refuses(), str(NS), clock=lambda: w.clock[0])
        check.link(self.act[1], project, {"checklist": "TASKS.md"}, Actor.HUMAN)
        check.check(self.act[1])

        self.below_t1 = {self.m1, self.m2, self.c1, self.c2, self.act, *self.items}
        self.falls_with_t1 = self.below_t1 - {self.c2}
        self.below_t2 = {self.m3, self.c3, self.other_act, *self.other_items}


def walks(w: World, p: Planted) -> dict:
    return {
        "down_t1": lineage.descendants(w.store, p.t1), "fall_t1": lineage.fallen(w.store, [p.t1]),
        "down_t2": lineage.descendants(w.store, p.t2), "down_m1": lineage.descendants(w.store, p.m1),
        "fall_t1_t3": lineage.fallen(w.store, [p.t1, p.t3]), "up_m2": lineage.ancestors(w.store, p.m2),
        "up_c2": lineage.ancestors(w.store, p.c2),
    }


def expected(p: Planted) -> dict:
    return {
        "down_t1": p.below_t1, "fall_t1": p.falls_with_t1, "down_t2": p.below_t2, "down_m1": {p.m2, p.c1},
        "fall_t1_t3": p.below_t1, "up_m2": {p.m1, p.t1}, "up_c2": {p.t1, p.t3},
    }


@pytest.fixture
def planted(world, tmp_path):
    return Planted(world, tmp_path / "projects")


def test_the_planted_fact_is_in_every_representation_that_exists(world, planted):
    """Positive control: without it, a later "not there" or "all accounted for" would mean nothing."""
    migrations.make_backup(world.path)
    for table, column in [("turns", "text"), ("memories", "content"), ("memory_versions", "content"),
                          ("person_claims", "value"), ("activities", "name"), ("activity_items", "text"),
                          ("activity_mentions", "reading"), ("activity_projects", "folder")]:
        found = world.db.execute(f"SELECT COUNT(*) FROM {table} WHERE instr({column}, ?)", (planted.a,)).fetchone()[0]
        assert found, f"{table}.{column}"
    for table in ("embeddings", "memory_uses", "label_history", "idempotency", "claim_history", "claim_evidence",
                  "activity_checks"):
        assert world.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], table
    hits = raw_hits(world.data, [planted.a])
    assert any("backups/" in h for h in hits) and any("backups/" not in h for h in hits)
    assert world.path.with_suffix(".tvim").exists()


def test_the_walk_returns_exactly_the_expected_set(world, planted):
    assert walks(world, planted) == expected(planted)


def test_every_place_holding_the_planted_word_is_reached_by_the_walk(world, planted):
    owners = {
        "turns": ("turn", "turn_id"), "memories": ("memory", "memory_id"), "memory_versions": ("memory", "memory_id"),
        "person_claims": ("claim", "claim_id"), "activities": ("activity", "activity_id"),
        "activity_items": ("activity_item", "item_id"), "activity_mentions": ("activity", "activity_id"),
        "activity_projects": ("activity", "activity_id"), "activity_checks": ("activity", "activity_id"),
    }
    reached = lineage.descendants(world.store, planted.t1) | {planted.t1, planted.t3}
    holders = set()
    tables = [r[0] for r in world.db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    for table in tables:
        for row in world.db.execute(f'SELECT * FROM "{table}"'):
            if any(isinstance(v, str) and planted.a in v for v in row):
                assert table in owners, f"the planted word is in {table}, which no item owns"
                kind, column = owners[table]
                holders.add((kind, str(row[column])))
    assert holders and holders <= reached, holders - reached


def test_a_walk_from_a_memory_does_not_take_what_else_its_message_said(world):
    said = world.turn("I row on Tuesdays and keep a sourdough")
    rowing = world.memory("rows on Tuesdays", said)
    bread = world.memory("keeps a sourdough", said)
    assert lineage.ancestors(world.store, rowing) == {said}
    assert lineage.descendants(world.store, rowing) == set()
    assert bread not in lineage.fallen(world.store, [rowing])


def test_the_walk_is_the_same_after_a_restart_and_a_restore(world, planted):
    want = expected(planted)
    links = view(world.db)
    backup = migrations.make_backup(world.path)
    world.restart()
    assert walks(world, planted) == want and view(world.db) == links
    later = world.turn("something said after the backup")
    world.memory("said after the backup", later)
    world.restore(backup)
    assert walks(world, planted) == want and view(world.db) == links


def test_the_walk_still_finds_everything_after_a_deletion_and_a_restore_of_an_older_backup(world, planted):
    backup = migrations.make_backup(world.path)
    world.delete(planted.m1)
    assert walks(world, planted) == expected(planted)
    world.restore(backup)
    assert world.store.get(planted.m1[1]).status is Status.DELETED
    assert walks(world, planted) == expected(planted)


BROKEN = [("memory", "turn"), ("memory", "memory"), ("claim", "memory"), ("claim", "turn"), ("activity", "turn"),
          ("activity", "memory"), ("activity_item", "turn"), ("activity_item", "memory")]


@pytest.mark.parametrize(("output", "input_"), BROKEN)
def test_with_one_kind_of_link_missing_the_walk_check_fails(world, planted, output, input_):
    """Disabled variant: the walk check above must be able to tell."""
    assert walks(world, planted) == expected(planted)
    sql = world.db.execute("SELECT sql FROM sqlite_master WHERE type = 'view' AND name = 'lineage'").fetchone()[0]
    body = re.split(r"\bAS\b", sql, maxsplit=1, flags=re.IGNORECASE)[1].strip().rstrip(";")
    world.db.execute("DROP VIEW lineage")
    world.db.execute(f"CREATE VIEW lineage AS SELECT * FROM ({body}) "
                     f"WHERE NOT (output_kind = '{output}' AND input_kind = '{input_}')")
    assert walks(world, planted) != expected(planted)


# --- the view and the table ------------------------------------------------------------------------------------------


def test_the_view_covers_the_existing_link_tables(world, planted):
    links = view(world.db)
    for output, input_ in [(planted.m1, planted.t1), (planted.m2, planted.m1), (planted.c1, planted.m1),
                           (planted.c2, planted.t1), (planted.c2, planted.t3), (planted.act, planted.t1),
                           (planted.other_act, planted.m3), *((i, planted.t1) for i in planted.items)]:
        assert (output, input_, True) in links, (output, input_)
    assert (planted.c3, planted.t1, False) in links and (planted.c3, planted.t1, True) not in links
    methods = {r[0] for r in world.db.execute("SELECT method FROM lineage")}
    assert methods and methods <= METHODS


def test_the_view_cannot_be_written(world, planted):
    with pytest.raises(sqlite3.DatabaseError):
        world.db.execute("DELETE FROM lineage")


def test_every_end_of_every_link_exists(world, planted):
    """The database cannot enforce references across kinds, so a test must (design 27 section 5)."""
    tables = {"turn": ("turns", "turn_id"), "memory": ("memories", "memory_id"), "claim": ("person_claims", "claim_id"),
              "activity": ("activities", "activity_id"), "activity_item": ("activity_items", "item_id")}
    links = view(world.db)
    assert links
    for output, input_, _support in links:
        for kind, ident in (output, input_):
            table, column = tables[kind]
            assert world.db.execute(f"SELECT 1 FROM {table} WHERE {column} = ?", (ident,)).fetchone(), (kind, ident)


def test_lineage_holds_ids_only_never_words(world, planted):
    columns = {r[1] for r in world.db.execute("PRAGMA table_info(lineage_links)")}
    required = {"output_kind", "output_id", "input_kind", "input_id", "group_id", "method", "maker",
                "maker_version", "at"}
    assert required <= columns <= required | {"link_id"}
    for source in ("lineage_links", "lineage"):
        rows = world.db.execute(f"SELECT * FROM {source}").fetchall()
        assert rows
        text = " ".join(str(v) for row in rows for v in row)
        assert not any(word in text for word in (planted.a, planted.b, "ledger", "fern"))


@pytest.mark.parametrize("bad", [
    {"input": ("turn", "the teal heron pottery class")},
    {"input": ("teal heron", "turn_1")},
    {"method": "teal heron"},
])
def test_words_cannot_be_written_into_lineage(world, bad):
    belief = world.memory("an inference", by=SourceType.AI_INFERENCE)
    said = world.turn("a made-up remark")
    before = stored_links(world.db)
    with pytest.raises((RuleViolation, ValueError)):
        lineage.record(world.store, belief, [[bad.get("input", said)]], method=bad.get("method", "inferred"),
                       maker="test", maker_version="1", at=NOW)
    assert stored_links(world.db) == before


LINK_EDITS = [
    "UPDATE lineage_links SET input_id = 'other'",
    "UPDATE lineage_links SET group_id = NULL",
    "DELETE FROM lineage_links",
    "replace",
]


@pytest.mark.parametrize("statement", LINK_EDITS)
@pytest.mark.parametrize("recursive", [True, False])
def test_links_cannot_be_edited_or_deleted(world, statement, recursive):
    said = world.turn("I fly a box kite")
    world.memory("flies a box kite", said)
    before = stored_links(world.db)
    assert before
    with closing(sqlite3.connect(world.path, isolation_level=None)) as other:  # not only this program's connection
        other.execute(f"PRAGMA recursive_triggers = {int(recursive)}")
        if statement == "replace":  # the same row again, keys and all, saying someone else made it
            names = [r[1] for r in other.execute("PRAGMA table_info(lineage_links)")]
            values = ", ".join("'other'" if n == "maker" else n for n in names)
            try:
                other.execute(f"INSERT OR REPLACE INTO lineage_links ({', '.join(names)}) "
                              f"SELECT {values} FROM lineage_links")
            except sqlite3.DatabaseError:
                pass
        else:
            with pytest.raises(sqlite3.DatabaseError):
                other.execute(statement)
    assert set(before) <= set(stored_links(world.db))  # every row is still there, exactly as written


def test_without_its_guards_a_link_could_be_changed(world):
    """Disabled variant of the append-only check: the triggers are what refuse the change."""
    said = world.turn("I fly a box kite")
    world.memory("flies a box kite", said)
    for (name,) in world.db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'lineage_links'").fetchall():
        world.db.execute(f'DROP TRIGGER "{name}"')
    assert world.db.execute("DELETE FROM lineage_links").rowcount > 0


def test_no_deletion_removes_or_changes_a_link(world, planted):
    links, stored = view(world.db), stored_links(world.db)
    world.delete(planted.m1, forget_claims=True)
    world.delete(planted.m3, forget_claims=True)
    world.activities.forget(planted.act[1], Actor.HUMAN)
    world.turns.erase_turn(planted.t1[1])
    world.turns.delete_conversation("conv-1")
    assert links <= view(world.db), links - view(world.db)
    assert set(stored) <= set(stored_links(world.db))
    assert walks(world, planted) == expected(planted)


def test_a_source_ref_link_survives_the_deletion_that_empties_source_ref(world):
    said = world.turn("I bind notebooks")
    memory = world.memory("binds notebooks", said)
    world.delete(memory)
    assert world.store.get(memory[1]).source_ref is None
    assert lineage.ancestors(world.store, memory) == {said}
    assert lineage.descendants(world.store, said) == {memory}


def test_with_the_shared_writer_disabled_the_source_link_is_lost(world, monkeypatch):
    monkeypatch.setattr(lineage, "record", lambda *a, **k: None)
    said = world.turn("I bind notebooks")
    memory = world.memory("binds notebooks", said)
    world.delete(memory)
    assert lineage.ancestors(world.store, memory) == set()


# --- groups ----------------------------------------------------------------------------------------------------------


def built_from(world, output, groups, **more):
    lineage.record(world.store, output, groups, method="inferred", maker="test", maker_version="1", at=NOW, **more)


@pytest.fixture
def grouped(world):
    """Design 27 section 5: built from A and B together, and said again on its own in C."""
    a, c = world.turn("I coded it at the makerspace"), world.turn("I built a queue system")
    b = world.memory("the makerspace work was about queues")
    out = world.memory("built a queue system", by=SourceType.AI_INFERENCE)
    built_from(world, out, [[a, b]])
    return world, a, b, c, out


def test_inputs_needed_together_fall_if_any_one_goes(grouped):
    world, a, b, _c, out = grouped
    assert groups_of(world.db, out) == [frozenset({a, b})]
    assert out in lineage.fallen(world.store, [a])
    assert out in lineage.fallen(world.store, [b])


def test_independent_support_keeps_an_item_up(grouped):
    world, a, b, c, out = grouped
    built_from(world, out, [[c]])  # added later: it must be a new group, not part of the first one
    assert len(groups_of(world.db, out)) == 2
    assert out not in lineage.fallen(world.store, [a])
    assert out not in lineage.fallen(world.store, [c])
    assert out in lineage.fallen(world.store, [a, c])
    assert out in lineage.fallen(world.store, [b, c])
    assert lineage.descendants(world.store, c) == {out} and lineage.ancestors(world.store, out) == {a, b, c}
    world.restart()
    assert len(groups_of(world.db, out)) == 2 and out in lineage.fallen(world.store, [a, c])


def test_each_source_the_view_reads_is_a_group_of_its_own(world):
    said = world.turn("I swim at the lido")
    swim = world.memory("swims at the lido", world.turn("lido again"))
    belief = world.memory("likes the water", said, by=SourceType.AI_INFERENCE)
    world.supports(belief, swim)
    assert len(groups_of(world.db, belief)) == 2
    built_from(world, belief, [[world.turn("one more"), world.turn("and another")]])
    assert len(groups_of(world.db, belief)) == 3
    assert belief not in lineage.fallen(world.store, [said])
    assert belief not in lineage.fallen(world.store, [swim])


def test_the_fall_passes_down_through_several_steps(grouped):
    world, a, _b, _c, out = grouped
    claim = world.claim("skill", "queue design", out)
    belief = world.memory("knows queues", by=SourceType.AI_INFERENCE)
    world.supports(belief, out)
    assert lineage.fallen(world.store, [a]) == {out, claim, belief}


def test_contradicting_evidence_never_forms_a_group(world):
    for_it, against = world.turn("I eat olives"), world.turn("I cannot stand olives")
    claim = world.claim("food", "olives", for_it)
    world.person.contradict("food", "olives", Evidence.USER_STATED, turn_id=against[1])
    belief = world.memory("likes olives", by=SourceType.AI_INFERENCE)
    pro, con = world.memory("ordered olives", for_it), world.memory("left the olives", against)
    world.supports(belief, pro)
    world.supports(belief, con, EvidenceRole.CONTRADICTS)
    links = view(world.db)
    for output, input_ in [(claim, against), (belief, con)]:
        assert (output, input_, False) in links and (output, input_, True) not in links
    assert {claim, belief} <= lineage.fallen(world.store, [for_it])
    assert not {claim, belief} & lineage.descendants(world.store, against)
    assert not {claim, belief} & lineage.fallen(world.store, [against])


def test_contradicting_nodes_given_to_the_shared_writer_keep_nothing_alive(world):
    for_it, against = world.turn("yes"), world.turn("no")
    out = world.memory("an inference", by=SourceType.AI_INFERENCE)
    built_from(world, out, [[for_it]], contradicting=[against])
    assert (out, against, False) in view(world.db)
    assert groups_of(world.db, out) == [frozenset({for_it})]
    assert out in lineage.fallen(world.store, [for_it])


def test_a_replaced_claim_does_not_hold_up_or_pull_down_its_successor(world):
    first, second = world.turn("I work at Pelican Orchard"), world.turn("I now work at Marigold Foundry")
    old = world.claim("employer", "Pelican Orchard", first)
    new = world.claim("employer", "Marigold Foundry", second)
    assert (new, old, False) in view(world.db)
    assert lineage.fallen(world.store, [first]) == {old}
    assert lineage.fallen(world.store, [second]) == {new}


def test_a_walk_over_links_that_go_in_a_circle_ends(world):
    one = world.memory("first guess", by=SourceType.AI_INFERENCE)
    two = world.memory("second guess", by=SourceType.AI_INFERENCE)
    world.supports(one, two)
    world.supports(two, one)
    assert lineage.descendants(world.store, one) == {two}
    assert lineage.ancestors(world.store, one) == {two}


# --- activities ------------------------------------------------------------------------------------------------------


def test_an_activity_item_said_twice_has_two_independent_supports(world):
    first, second = world.turn("glazing the bowls"), world.turn("still the bowls")
    reading = Reading(True, "pottery bowls", progress="progress", remaining=("glaze",))
    act = ("activity", world.mention(reading, first).context.activity.activity_id)
    assert world.mention(reading, second).kind == "continued"
    (item,) = world.items(act).values()
    assert lineage.fallen(world.store, [first]) == set()
    assert lineage.fallen(world.store, [first, second]) == {act, item}


def test_an_unanswered_question_is_linked_only_once_answered(world):
    first = world.turn("sorting the seed library")
    act = ("activity", world.mention(Reading(True, "seed library catalogue"), first).context.activity.activity_id)
    said = world.turn("more on the seed library")
    world.reader.same = lambda *_: False  # close wording but the model disagrees: the person is asked
    asked = world.mention(Reading(True, "seed library catalogue", done=("sorted beans",)), said)
    assert asked.kind == "ask"
    assert not [link for link in view(world.db) if link[1] == said]
    world.activities.resolve(asked.mention_id, act[1])
    (item,) = world.items(act).values()
    assert lineage.descendants(world.store, said) == {act, item}


# --- one transaction -------------------------------------------------------------------------------------------------


def counts(db) -> dict[str, int]:
    tables = ("memories", "embeddings", "memory_uses", "evidence_links", "person_claims", "claim_evidence",
              "claim_history", "activities", "activity_items", "activity_mentions", "lineage_links")
    return {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}


def _writes(world, said):
    """Every path that makes a derived item whose link can only be kept in lineage_links."""
    reading = Reading(True, "rope ladder", progress="progress", remaining=("rungs",))
    return {"memory_with_source": lambda: world.memory("ties rope ladders", said),
            "activity_and_items": lambda: world.mention(reading, said)}


@pytest.mark.parametrize("path", ["memory_with_source", "activity_and_items"])
@pytest.mark.parametrize("failure", ["the database refuses the link", "the shared writer fails"])
def test_a_failure_leaves_neither_item_nor_lineage(world, monkeypatch, path, failure):
    said = world.turn("I tie rope ladders")
    before = counts(world.db)
    if failure == "the shared writer fails":
        def boom(*_a, **_k):
            raise sqlite3.IntegrityError("planted failure")

        monkeypatch.setattr(lineage, "record", boom)
    else:
        world.db.execute("CREATE TEMP TRIGGER planted BEFORE INSERT ON lineage_links "
                         "BEGIN SELECT RAISE(ABORT, 'planted failure'); END")
    with pytest.raises(sqlite3.DatabaseError, match="planted failure"):
        _writes(world, said)[path]()
    assert counts(world.db) == before
    monkeypatch.undo()
    world.db.execute("DROP TRIGGER IF EXISTS temp.planted")
    _writes(world, said)[path]()  # positive control: the same call does write both
    after = counts(world.db)
    assert after["lineage_links"] > before["lineage_links"]
    assert after["memories"] + after["activity_items"] > before["memories"] + before["activity_items"]


@pytest.mark.parametrize(("table", "path"), [("claim_evidence", "claim"), ("evidence_links", "belief")])
def test_a_failure_in_an_existing_link_table_leaves_no_half_item(world, table, path):
    said = world.turn("I tie rope ladders")
    source, belief = world.memory("ties ladders", said), world.memory("handy", by=SourceType.AI_INFERENCE)
    before, record = counts(world.db), world.store.get(belief[1])
    world.db.execute(f"CREATE TEMP TRIGGER planted BEFORE INSERT ON {table} "
                     "BEGIN SELECT RAISE(ABORT, 'planted failure'); END")
    with pytest.raises(sqlite3.DatabaseError, match="planted failure"):
        if path == "claim":
            world.claim("skill", "knots", said)
        else:
            world.supports(belief, source)
    assert counts(world.db) == before and world.store.get(belief[1]) == record


def test_a_rolled_back_transaction_takes_the_lineage_with_it(world):
    said = world.turn("I tie rope ladders")
    out = world.memory("an inference", by=SourceType.AI_INFERENCE)
    before = stored_links(world.db)
    with pytest.raises(KeyError), world.store.transaction():
        built_from(world, out, [[said]])
        raise KeyError("stop")
    assert stored_links(world.db) == before


# --- the registry ----------------------------------------------------------------------------------------------------


def live_derived(db) -> set[tuple]:
    queries = {"memory": "SELECT memory_id FROM memories WHERE status <> 'deleted'",
               "claim": "SELECT claim_id FROM person_claims WHERE forgotten_at IS NULL",
               "activity": "SELECT activity_id FROM activities WHERE forgotten_at IS NULL",
               "activity_item": "SELECT item_id FROM activity_items"}
    return {(kind, str(r[0])) for kind, sql in queries.items() for r in db.execute(sql)}


def without_lineage(world) -> set[tuple]:
    """Worked out here from the tables, so the check does not only take the module's word for it."""
    supported = {output for output, _input, support in view(world.db) if support}
    return live_derived(world.db) - supported - set(lineage.origin_unknown(world.store))


def test_every_kind_of_derived_item_is_registered():
    assert {"memory", "claim", "activity", "activity_item"} <= set(lineage.DERIVED)


def test_every_item_made_by_the_real_paths_has_lineage_or_is_marked_unknown(world, planted):
    typed = world.memory("typed in by hand, from no message")
    reply = world.mention(Reading(True, "ukulele practice", progress="started", remaining=("chords",)))
    loose = ("activity", reply.context.activity.activity_id)
    unknown = set(lineage.origin_unknown(world.store))
    assert {typed, loose, *world.items(loose).values()} <= unknown
    assert not unknown & {planted.m1, planted.m3, planted.c1, planted.c2, planted.act, *planted.items}
    assert lineage.unlinked(world.store) == set() and without_lineage(world) == set()
    world.restart()
    assert lineage.unlinked(world.store) == set() and set(lineage.origin_unknown(world.store)) == unknown


def test_an_item_stops_being_unknown_once_it_has_a_source(world):
    typed = world.memory("typed in by hand")
    assert typed in lineage.origin_unknown(world.store)
    built_from(world, typed, [[world.turn("now said")]])
    assert typed not in lineage.origin_unknown(world.store)


def _rogue(world, kind: str) -> tuple:
    """An item written around the shared function, as careless new code would."""
    db = world.db
    if kind == "memory":
        columns = sqlite_store._COLUMNS
        db.execute(f"INSERT INTO memories ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                   sqlite_store._to_row(old_record("mem_rogue", "rogue", None)))
        return ("memory", "mem_rogue")
    if kind == "claim":
        raw_claim(db, "clm_rogue", "skill", "rogue")
        return ("claim", "clm_rogue")
    db.execute("INSERT INTO activities (activity_id, name, status, created_at, updated_at) "
               "VALUES ('act_rogue', 'rogue', 'started', 1, 1)")
    if kind == "activity":
        return ("activity", "act_rogue")
    cursor = db.execute("INSERT INTO activity_items (activity_id, text, state, updated_at) "
                        "VALUES ('act_rogue', 'rogue', 'done', 1)")
    return ("activity_item", str(cursor.lastrowid))


@pytest.mark.parametrize("kind", ["memory", "claim", "activity", "activity_item"])
def test_the_registry_check_fails_on_an_item_without_lineage(world, kind):
    assert lineage.unlinked(world.store) == set()
    rogue = _rogue(world, kind)
    assert rogue in lineage.unlinked(world.store) and rogue in without_lineage(world)


def test_an_activity_item_fails_the_check_when_the_shared_writer_is_disabled(world, monkeypatch):
    said = world.turn("I tie rope ladders")
    monkeypatch.setattr(lineage, "record", lambda *a, **k: None)
    reply = world.mention(Reading(True, "rope ladder", remaining=("rungs",)), said)
    items = set(world.items(("activity", reply.context.activity.activity_id)).values())
    assert items and items <= lineage.unlinked(world.store)


# --- older databases and the backfill --------------------------------------------------------------------------------


def old_record(memory_id: str, content: str, source_ref: str | None) -> MemoryRecord:
    return MemoryRecord(memory_id, str(NS), Kind.EPISODIC, content, SourceType.USER, source_ref, 1, 5,
                        ImportanceBy.RULE, False, False, False, None, Lifetime.MONTHS_YEARS, None, Status.ACTIVE,
                        ConfidenceBand.UNKNOWN, 0, 0, None, 1, 3, 1, None)


def raw_claim(db, claim_id, key, value, status="active", replaced_by=None) -> None:
    db.execute("INSERT INTO person_claims (claim_id, key, value, layer, status, alpha, beta, created_at, updated_at, "
               "replaced_by) VALUES (?, ?, ?, 'current', ?, 2, 1, 1, 1, ?)",
               (claim_id, key, value, status, replaced_by))


def raw_evidence(db, claim_id, turn_id, polarity="support") -> None:
    db.execute("INSERT INTO claim_evidence (claim_id, source_type, polarity, weight, day, at, counted, turn_id) "
               "VALUES (?, 'user_stated', ?, 1, '2027-01-15', 1, 0, ?)", (claim_id, polarity, turn_id))


class Old:
    """A database exactly as version 11 left it: no lineage table, no view."""

    t1, t2 = ("turn", "turn_old_1"), ("turn", "turn_old_2")
    linked, belief = ("memory", "mem_a"), ("memory", "mem_belief")
    free, wordy, dangling = ("memory", "mem_free"), ("memory", "mem_wordy"), ("memory", "mem_dangling")
    was, now, contra = ("claim", "clm_was"), ("claim", "clm_now"), ("claim", "clm_contra")
    act, loose = ("activity", "act_a"), ("activity", "act_loose")

    def __init__(self, data: Path, scratch: Path) -> None:
        folder = scratch / "sql11"
        folder.mkdir(parents=True)
        for path in migrations.FOLDER.glob("*.sql"):
            if int(path.name[:4]) <= 11:
                shutil.copy(path, folder / path.name)
        self.path = data / NS.user_id / f"{NS.memory_space}.db"
        self.path.parent.mkdir(parents=True)
        with closing(migrations.connect(self.path, isolation_level=None)) as db:
            db.executescript(sqlite_store._SCHEMA + sqlite_store._IDEMPOTENCY_SCHEMA + sqlite_store._EMBEDDINGS_SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?, ?)", [("namespace", str(NS)), ("schema_version", "3")])
            migrations.upgrade(db, self.path, folder=folder, take_backup=False)
            self._fill(db)

    def _fill(self, db) -> None:
        for _kind, turn_id in (self.t1, self.t2):
            db.execute("INSERT INTO turns (turn_id, conv_id, role, text, at, day) "
                       "VALUES (?, 'conv', 'user', 'made-up words', 1, '2027-01-15')", (turn_id,))
        columns = sqlite_store._COLUMNS
        for node, text, ref in [
                (self.linked, "keeps bees", self.t1[1]), (self.belief, "patient", None),
                (self.free, "typed by hand", None), (self.wordy, "from a diary", "my quokka diary page four"),
                (self.dangling, "from a lost turn", "turn_never_saved")]:
            db.execute(f"INSERT INTO memories ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
                       sqlite_store._to_row(old_record(node[1], text, ref)))
        db.execute("INSERT INTO evidence_links VALUES (?, ?, 'supports', 'reported', 'strong', 1, 1)",
                   (self.belief[1], self.linked[1]))
        raw_claim(db, self.now[1], "employer", "Marigold Foundry")
        raw_claim(db, self.was[1], "employer", "Pelican Orchard", "superseded", self.now[1])
        raw_claim(db, self.contra[1], "food", "olives")
        raw_evidence(db, self.was[1], self.t1[1])
        raw_evidence(db, self.now[1], self.t2[1])
        raw_evidence(db, self.contra[1], self.t2[1])
        raw_evidence(db, self.contra[1], self.t1[1], "contradict")
        for _kind, activity_id in (self.act, self.loose):
            db.execute("INSERT INTO activities (activity_id, name, status, created_at, updated_at) "
                       "VALUES (?, 'hive work', 'in_progress', 1, 1)", (activity_id,))
        self.items = {}
        for activity, text in [(self.act, "frames"), (self.act, "smoker"), (self.act, "untraceable"),
                               (self.loose, "jars")]:
            cursor = db.execute("INSERT INTO activity_items (activity_id, text, state, updated_at) "
                                "VALUES (?, ?, 'remaining', 1)", (activity[1], text))
            self.items[text] = ("activity_item", str(cursor.lastrowid))
        for activity, item, turn_id in [(self.act, "frames", self.t1[1]), (self.act, "smoker", self.t2[1]),
                                        (self.loose, "jars", None)]:
            reading = json.dumps(asdict(Reading(True, "hive work", remaining=(item,))))
            db.execute("INSERT INTO activity_mentions (activity_id, reading, at, turn_id) VALUES (?, ?, 1, ?)",
                       (activity[1], reading, turn_id))


def check_backfill(world, old) -> None:
    assert lineage.unlinked(world.store) == set() and without_lineage(world) == set()
    unknown = set(lineage.origin_unknown(world.store))
    assert {old.free, old.wordy, old.dangling, old.loose, old.items["untraceable"], old.items["jars"]} <= unknown
    assert not unknown & {old.linked, old.belief, old.was, old.now, old.contra, old.act}
    # An old item is linked to the message that named it, or said to be unknown; never to another one.
    for text, turn in [("frames", old.t1), ("smoker", old.t2)]:
        inputs = {i for o, i, _s in view(world.db) if o == old.items[text]}
        assert inputs <= {turn} and (inputs or old.items[text] in unknown), text
    for text in ("untraceable", "jars"):
        assert not {i for o, i, _s in view(world.db) if o == old.items[text]}, text
    for node in (old.wordy, old.dangling, old.free):
        assert lineage.ancestors(world.store, node) == set()
    assert "quokka" not in " ".join(str(v) for row in stored_links(world.db) for v in row)
    fallen = {n for n in lineage.fallen(world.store, [old.t1]) if n[0] != "activity_item"}
    assert fallen == {old.linked, old.belief, old.was}
    assert lineage.ancestors(world.store, old.belief) == {old.linked, old.t1}
    assert (old.now, old.was, False) in view(world.db)
    assert (old.contra, old.t1, False) in view(world.db)


@pytest.fixture
def old(tmp_path):
    return Old(tmp_path / "data", tmp_path / "scratch")


def test_the_old_database_really_has_no_lineage(old):
    with closing(sqlite3.connect(old.path)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name IN ('lineage', 'lineage_links')").fetchone()
        assert db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == ("11",)


def test_opening_an_old_database_links_every_existing_item(old, tmp_path):
    world = World(tmp_path / "data")
    try:
        check_backfill(world, old)
        once = stored_links(world.db)
        world.restart()
        check_backfill(world, old)
        assert stored_links(world.db) == once  # not backfilled twice
    finally:
        world.close()


def test_links_made_by_the_backfill_survive_the_first_deletion(old, tmp_path):
    world = World(tmp_path / "data")
    try:
        world.delete(old.linked)
        assert world.store.get(old.linked[1]).source_ref is None
        assert lineage.ancestors(world.store, old.linked) == {old.t1}
        assert lineage.fallen(world.store, [old.t1]) >= {old.linked, old.belief}
    finally:
        world.close()


def test_the_backfill_is_done_again_after_an_old_backup_is_restored(old, tmp_path):
    backup = migrations.make_backup(old.path)
    world = World(tmp_path / "data")
    try:
        world.restore(backup)
        check_backfill(world, old)
    finally:
        world.close()


def test_a_stop_during_the_upgrade_leaves_nothing_half_linked(old, tmp_path, monkeypatch):
    real = migrations._apply

    def stop_after(db, migration, clock):
        real(db, migration, clock)
        if migration.number == 12:
            raise OSError("planted stop")

    monkeypatch.setattr(migrations, "_apply", stop_after)
    with pytest.raises(migrations.MigrationError, match="planted stop"):
        World(tmp_path / "data")
    with closing(sqlite3.connect(old.path)) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'lineage_links'").fetchone()
    monkeypatch.undo()
    world = World(tmp_path / "data")
    try:
        check_backfill(world, old)
    finally:
        world.close()


# --- the scan: nothing in the schema or the data folder is unaccounted for -------------------------------------------


def scan(world) -> list[str]:
    found = []
    tables = [r[0] for r in world.db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    for table in tables:
        for row in world.db.execute(f'PRAGMA table_info("{table}")').fetchall():
            if lineage.column_status(table, row[1]) not in ("covered", "no_content"):
                found.append(f"column {table}.{row[1]}")
    for file in sorted(world.data.rglob("*")):
        name = file.relative_to(world.data).as_posix()
        if file.is_file() and lineage.file_status(name) not in ("covered", "no_content"):
            found.append(f"file {name}")
    return found


@pytest.fixture
def lived_in(world, planted, tmp_path):
    migrations.make_backup(world.path)
    export_memories(world.search, tmp_path / "outside.json", [planted.m3[1]])
    world.delete(planted.m2)
    world.restart()
    return world


def test_the_scan_of_the_schema_and_data_folder_is_clean(lived_in):
    names = {p.name for p in lived_in.data.rglob("*")}
    assert {"personal.db", "personal.tvim", "personal.exports.jsonl", "backups"} <= names  # there is something to scan
    assert scan(lived_in) == []


@pytest.mark.parametrize("statement", [
    "CREATE TABLE unregistered_summaries (memory_id TEXT, summary TEXT)",
    "ALTER TABLE memories ADD COLUMN unregistered_gist TEXT",
    "ALTER TABLE lineage_links ADD COLUMN unregistered_note TEXT",
])
def test_the_scan_fails_on_an_unregistered_table_or_column(lived_in, statement):
    assert scan(lived_in) == []
    lived_in.db.execute(statement)
    assert any("unregistered" in found for found in scan(lived_in))


@pytest.mark.parametrize("name", [
    "synthetic/notes.txt", "synthetic/personal.db.bak", "synthetic/personal.summaries.json",
    "synthetic/backups/extra.txt", "synthetic/cache/personal.tvim.copy", "leak.log",
])
def test_the_scan_fails_on_an_unregistered_file(lived_in, name):
    assert scan(lived_in) == []
    target = lived_in.data / name
    target.parent.mkdir(exist_ok=True)
    target.write_text("made-up text")
    assert scan(lived_in) == [f"file {name}"]


def test_the_files_the_program_can_leave_behind_are_registered():
    for name in ("personal.db", "personal.db-journal", "personal.db.restoring", "personal.db.restoring-journal",
                 "personal.db.lock", "personal.db.anchor", "personal.tvim", "personal.tvim.ver",
                 "personal.exports.jsonl", "backups/personal-v12-1800000000000.db",
                 "backups/personal-v12-1800000000000.db-journal"):
        assert lineage.file_status(f"synthetic/{name}") in ("covered", "no_content"), name


@pytest.mark.parametrize(("table", "column"), [
    ("memories", "content"), ("memories", "source_ref"), ("memory_versions", "content"), ("embeddings", "vector"),
    ("turns", "text"), ("person_claims", "key"), ("person_claims", "value"), ("person_claims", "context"),
    ("activities", "name"), ("activities", "project"), ("activities", "stopped_at"), ("activity_items", "text"),
    ("activity_mentions", "reading"), ("activity_projects", "folder"), ("activity_projects", "rule"),
    ("deletion_journal", "fingerprints"), ("quarantine_memory_versions", "content"),
    ("memory_versions", "reason"), ("quarantine_memory_versions", "reason"),
])
def test_a_column_that_holds_content_is_never_registered_as_holding_none(table, column):
    assert lineage.column_status(table, column) == "covered"


# --- added after independent review ----------------------------------------------------------------------------------


def test_a_callers_reason_never_reaches_the_audit_log(world):
    """The audit log cannot be deleted from, so it takes a fixed code and never the caller's words."""
    edit_one, edit_two, shelve_one, shelve_two = words(7)[3:]
    memories = [world.memory("grows chillies"), world.memory("mends nets")]
    for memory, edit, shelve in zip(memories, (edit_one, edit_two), (shelve_one, shelve_two), strict=True):
        world.search.update_content(memory[1], f"{world.store.get(memory[1]).content} often", Actor.HUMAN,
                                    f"because {edit}")
        world.search.memory.archive(memory[1], Actor.HUMAN, f"since {shelve}")
    logged = " ".join(str(v) for row in world.db.execute("SELECT * FROM audit_log") for v in row)
    assert not [w for w in (edit_one, edit_two, shelve_one, shelve_two) if w in logged]
    for action in ("updated", "archived"):  # a fixed code: the same whatever the caller said
        reasons = [r[0] for r in world.db.execute("SELECT reason FROM audit_log WHERE action = ?", (action,))]
        assert len(reasons) == 2 and len(set(reasons)) == 1, (action, reasons)


def test_a_word_planted_in_a_reason_is_gone_from_every_database_file_after_deletion(world):
    content, edit, shelve = words(10)[7:]
    memory = world.memory(f"grows {content} chillies")
    world.search.update_content(memory[1], f"grows {content} chillies often", Actor.HUMAN, f"because {edit}")
    world.search.memory.archive(memory[1], Actor.HUMAN, f"since {shelve}")
    migrations.make_backup(world.path)
    hits = raw_hits(world.data, [content])  # positive control: the scan reads the live file and the backup
    assert any("backups/" in h for h in hits) and any("backups/" not in h for h in hits)
    world.delete(memory)
    assert raw_hits(world.data, [edit, shelve, content]) == []
    world.restart()
    assert raw_hits(world.data, [edit, shelve, content]) == []


def test_the_audit_reason_column_is_registered_as_holding_no_content():
    assert lineage.column_status("audit_log", "reason") == "no_content"


# Files the chat app keeps directly in the data folder. None of these holds anything the person wrote.
APP_FILES = ("crisis_resources.db", "crisis_resources.db-journal", "safety_state.json", "safety_state.json.bad",
             ".safety-a1b2_c3d.tmp", ".eq-chat.lock")
# Also written there by the crisis lookup (src/eq_safety/resources/refresh.py, src/eq_core/egress.py).
LOOKUP_FILES = ("consent.db", "consent.db-journal", "crisis_lookup_IN.yaml", "crisis_lookup_IN.yaml.sig",
                "crisis_lookup_state.json", "crisis_lookup_log.jsonl", "egress_allow.json", "egress_allow.json.tmp",
                "egress_log.jsonl")


@pytest.mark.parametrize("name", APP_FILES)
def test_the_apps_own_files_are_registered_as_holding_no_words(name):
    assert lineage.file_status(name) == "no_content"


@pytest.mark.parametrize("name", LOOKUP_FILES)
def test_the_crisis_lookups_files_are_registered(name):
    assert lineage.file_status(name) in ("covered", "no_content")


def test_the_scan_is_clean_on_the_files_the_real_app_code_writes(world):
    world.memory("grows chillies")
    with only_one_app(world.data):
        state = JsonFileStateStore(world.data / "safety_state.json")
        (world.data / "safety_state.json").write_text("not json")
        state.save(state.load())  # keeps the unreadable one as .bad, then writes a fresh one
    CrisisRegistry(world.data / REGISTRY_FILE, clock=SystemClock()).close()
    set_consent(world.data, True, by="person", clock=SystemClock())
    handle, temporary = tempfile.mkstemp(dir=world.data, prefix=".safety-", suffix=".tmp")  # as a stop would leave
    os.close(handle)
    names = {p.name for p in world.data.iterdir()}
    assert {".eq-chat.lock", "safety_state.json", "safety_state.json.bad", REGISTRY_FILE, "consent.db",
            Path(temporary).name} <= names
    assert scan(world) == []


@pytest.mark.parametrize("name", ["notes.txt", "extra.db", "safety_state.json.backup", ".safety-notes.json",
                                  "crisis_resources.db.bak"])
def test_the_scan_still_fails_on_an_unknown_file_directly_in_the_data_folder(name):
    assert lineage.file_status(name) is None


def test_the_same_content_from_the_same_message_adds_no_second_link(world):
    said = world.turn("I keep bees on the roof")
    memory = world.memory("keeps bees on the roof", said)
    once = stored_links(world.db)
    assert once
    for _ in range(3):
        assert world.memory("keeps bees on the roof", said) == memory
    world.restart()
    assert world.memory("keeps bees on the roof", said) == memory
    assert stored_links(world.db) == once and groups_of(world.db, memory) == [frozenset({said})]


def test_the_same_content_from_another_message_adds_its_own_group_once(world):
    first, second = world.turn("I keep bees on the roof"), world.turn("the roof bees again")
    memory = world.memory("keeps bees on the roof", first)
    one = stored_links(world.db)
    assert world.memory("keeps bees on the roof", second) == memory
    two = stored_links(world.db)
    assert len(two) == len(one) + 1
    assert len(groups_of(world.db, memory)) == 2
    assert memory not in lineage.fallen(world.store, [first])
    assert memory not in lineage.fallen(world.store, [second])
    assert memory in lineage.fallen(world.store, [first, second])
    for source in (second, first, second):
        world.memory("keeps bees on the roof", source)
    assert stored_links(world.db) == two
