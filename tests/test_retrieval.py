"""Tests for MVP-2: embeddings, vector index backends and retrieval rules.

Uses a deterministic stand-in embedder, so no model files are needed.
"""

import numpy as np
import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    ModelMismatch,
    Namespace,
    SourceType,
)
from eq_memory.retrieval import MemorySearch
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_memory.vector_index import ExactIndex, TurboVecIndex

BACKENDS = ["turbovec", "exact"]
TEXTS = [
    "Shashi plays badminton on Saturday mornings",
    "Shashi is allergic to peanuts and carries tablets",
    "The team chose a compressed vector index for search",
    "Shashi drinks strong masala chai without sugar",
    "Shashi visits his parents every Sunday evening",
    "A quarterly report is due at the end of the month",
]


def open_search(tmp_path, backend="turbovec", embedder=None, user="shashi"):
    return MemorySearch.open(
        tmp_path, Namespace(user), embedder or HashEmbedder(), backend
    )


def fill(search, texts=TEXTS, **options):
    return [
        search.add_memory(t, Kind.EPISODIC, SourceType.USER, Actor.HUMAN, **options)
        for t in texts
    ]


# --- index backends --------------------------------------------------------


def _clustered(n, dim=384, seed=0):
    rng = np.random.default_rng(seed)
    centers = rng.standard_normal((max(20, n // 100), dim)).astype("float32")
    pick = rng.integers(0, len(centers), n + 50)
    x = centers[pick] + 1.5 * rng.standard_normal((n + 50, dim)).astype("float32")
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return x[:n], x[n:]


def test_turbovec_with_rerank_matches_exact_search():
    data, queries = _clustered(5000)
    ids = list(range(1, len(data) + 1))
    exact = ExactIndex(384)
    exact.add(ids, data)
    turbo = TurboVecIndex(384, lambda slots: data[np.asarray(slots) - 1])
    turbo.add(ids, data)
    hit = total = 0
    for q in queries:
        truth = {s for s, _ in exact.search(q, 10)}
        found = {s for s, _ in turbo.search(q, 10)}
        hit += len(truth & found)
        total += len(truth)
    assert hit / total >= 0.98


def test_exact_index_add_remove_and_allowed():
    index = ExactIndex(4)
    vecs = np.eye(4, dtype="float32")
    index.add([10, 20, 30, 40], vecs)
    assert index.search(vecs[1], 1)[0][0] == 20
    assert index.remove(20) is True
    assert index.remove(20) is False
    assert 20 not in {s for s, _ in index.search(vecs[1], 4)}
    assert [s for s, _ in index.search(vecs[2], 4, allowed={10, 40})] != [30]
    assert len(index) == 3


# --- retrieval rules -------------------------------------------------------


@pytest.mark.parametrize("backend", BACKENDS)
def test_search_finds_related_memory(tmp_path, backend):
    search = open_search(tmp_path, backend)
    fill(search)
    hits = search.search("allergic to peanuts", k=3)
    assert "peanuts" in hits[0].record.content


@pytest.mark.parametrize("backend", BACKENDS)
def test_deleted_memory_never_returned_and_vector_bytes_removed(tmp_path, backend):
    embedder = HashEmbedder()
    search = open_search(tmp_path, backend, embedder)
    records = fill(search)
    target = records[1]
    vector_bytes = embedder.embed_documents([target.content])[0].tobytes()
    assert vector_bytes in (tmp_path / "shashi" / "personal.db").read_bytes()

    search.delete(target.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)

    for user_initiated in (False, True):
        hits = search.search("peanuts allergy tablets", k=10, user_initiated=user_initiated)
        assert target.memory_id not in {h.record.memory_id for h in hits}
    assert search.store.count_embeddings() == len(TEXTS) - 1
    search.close()
    assert vector_bytes not in (tmp_path / "shashi" / "personal.db").read_bytes()


@pytest.mark.parametrize("backend", BACKENDS)
def test_hidden_memories_need_user_initiated_search(tmp_path, backend):
    search = open_search(tmp_path, backend)
    visible = search.add_memory("Shashi enjoys gardening on weekends", Kind.EPISODIC,
                                SourceType.USER, Actor.HUMAN)
    quiet = search.add_memory("Shashi gardening failure last spring was painful",
                              Kind.EPISODIC, SourceType.USER, Actor.HUMAN, dont_raise=True)
    private = search.add_memory("Shashi gardening medical note", Kind.EPISODIC,
                                SourceType.USER, Actor.HUMAN, restricted=True)

    normal = {h.record.memory_id for h in search.search("gardening", k=10)}
    asked = {h.record.memory_id for h in search.search("gardening", k=10,
                                                       user_initiated=True)}
    assert normal == {visible.memory_id}
    assert asked == {visible.memory_id, quiet.memory_id, private.memory_id}


def test_delete_and_rebuild_gives_identical_results(tmp_path):
    search = open_search(tmp_path, "turbovec")
    fill(search, TEXTS * 5 + [f"extra note number {i} about tea" for i in range(40)])
    queries = ["chai", "badminton Saturday", "report due", "parents Sunday", "index"]
    before = [[(h.record.memory_id, round(h.score, 5)) for h in search.search(q, 10)]
              for q in queries]
    search.close()

    index_file = tmp_path / "shashi" / "personal.tvim"
    assert index_file.exists()
    index_file.unlink()
    again = open_search(tmp_path, "turbovec")  # rebuilds from stored vectors
    after = [[(h.record.memory_id, round(h.score, 5)) for h in again.search(q, 10)]
             for q in queries]
    assert after == before
    assert index_file.exists()

    again.rebuild_index()
    third = [[(h.record.memory_id, round(h.score, 5)) for h in again.search(q, 10)]
             for q in queries]
    assert third == before


def test_backends_are_interchangeable(tmp_path):
    results = {}
    for backend in BACKENDS:
        search = open_search(tmp_path / backend, backend)
        fill(search, [f"{t} (copy {n})" for n in range(8) for t in TEXTS])  # distinct, so none merge
        results[backend] = [h.record.content for h in search.search("tea chai sugar", 5)]
        search.close()
    assert results["turbovec"] == results["exact"]

    # same files, other backend: open the turbovec memory with the exact index
    switched = open_search(tmp_path / "turbovec", "exact")
    assert len(switched.index) == switched.store.count_embeddings()
    assert [h.record.content for h in switched.search("tea chai sugar", 5)] == results["exact"]


def test_other_embedding_model_is_rejected(tmp_path):
    search = open_search(tmp_path)
    fill(search, TEXTS[:2])
    search.close()
    with pytest.raises(ModelMismatch):
        open_search(tmp_path, embedder=HashEmbedder(name="other-model"))
    with pytest.raises(ModelMismatch):
        open_search(tmp_path, embedder=HashEmbedder(version="2"))


def test_store_refuses_vector_from_another_model(tmp_path):
    search = open_search(tmp_path)
    record = fill(search, TEXTS[:1])[0]
    with pytest.raises(ModelMismatch):
        search.store.put_embedding(record.slot_id, np.zeros(256, "float32"),
                                   "other", "1")


def test_reembed_all_moves_to_a_new_model(tmp_path):
    search = open_search(tmp_path)
    fill(search, TEXTS)
    new = HashEmbedder(dim=128, name="hash-v2", version="1")
    assert search.reembed_all(new) == len(TEXTS)
    assert search.store.embedding_model() == ("hash-v2", "1", 128)
    assert "peanuts" in search.search("allergic to peanuts", k=1)[0].record.content
    search.close()
    reopened = open_search(tmp_path, embedder=new)
    assert len(reopened.index) == len(TEXTS)


def test_update_content_re_embeds(tmp_path):
    search = open_search(tmp_path)
    record = fill(search, ["Shashi likes tea"])[0]
    search.update_content(record.memory_id, "Shashi likes cycling", Actor.HUMAN, "edit")
    hits = search.search("cycling", k=1)
    assert hits[0].record.content == "Shashi likes cycling"
    assert len(search.index) == 1


def test_namespaces_have_separate_indexes(tmp_path):
    a = open_search(tmp_path, user="alice")
    b = open_search(tmp_path, user="bob")
    fill(a, ["alice private plan"])
    assert b.search("alice private plan", k=5) == []


def downgrade(store, version):
    """Turn a fresh current-schema file into a genuine older one, as an old install left it."""
    db = store._db
    for trigger in ("audit_no_update", "audit_no_delete", "audit_append_only"):
        db.execute(f"DROP TRIGGER {trigger}")
    for trigger in ("settings_retention_range_insert", "settings_retention_range_update", "turns_identity_fixed",
                    "turns_erased_stays", "turns_no_delete", "turns_no_overwrite"):
        db.execute(f"DROP TRIGGER {trigger}")
    for table in ("turns", "settings", "pinned_conversations"):
        db.execute(f"DROP TABLE {table}")
    db.execute("ALTER TABLE audit_log DROP COLUMN prev_hash")
    db.execute("ALTER TABLE audit_log DROP COLUMN row_hash")
    db.execute("DROP TABLE idempotency")
    db.execute("DROP INDEX memories_content_key")
    db.execute("ALTER TABLE memories DROP COLUMN start_time")
    db.execute("ALTER TABLE memories DROP COLUMN content_key")
    if version == 1:
        db.execute("DROP TABLE embeddings")
    db.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(version),))


@pytest.mark.parametrize("version", [1, 2])
def test_old_file_is_migrated(tmp_path, version):
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi"))
    downgrade(store, version)
    store.close()
    search = open_search(tmp_path)
    fill(search, TEXTS[:2])
    assert search.store.count_embeddings() == 2
    assert search.store.get_idempotency("nothing") is None  # the new table exists


def test_migration_backfills_the_identical_content_key(tmp_path):
    search = open_search(tmp_path)
    fill(search, TEXTS[:2])
    downgrade(search.store, 2)
    search.close()
    again = open_search(tmp_path)
    same = again.add_memory(TEXTS[0].upper() + ".", Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
    assert same.content == TEXTS[0]  # recognised as identical to an existing, migrated memory
    assert again.store.count() == 2


def test_index_file_is_owner_only(tmp_path):
    search = open_search(tmp_path)
    fill(search, TEXTS[:2])
    assert (tmp_path / "shashi" / "personal.tvim").stat().st_mode & 0o777 == 0o600


def test_opening_with_exact_backend_keeps_turbovec_file(tmp_path):
    search = open_search(tmp_path, "turbovec")
    fill(search, TEXTS[:3])
    search.close()
    open_search(tmp_path, "exact").close()
    assert (tmp_path / "shashi" / "personal.tvim").exists()
