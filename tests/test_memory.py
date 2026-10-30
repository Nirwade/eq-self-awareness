"""Tests for MVP-1: the memory record store and its rules. Synthetic data only."""

import itertools
import sqlite3

import pytest

from eq_memory import open_memory
from eq_memory.model import (
    Actor,
    ConfidenceBand,
    DeleteReason,
    EmotionalLabel,
    EvidenceKind,
    EvidenceRole,
    ImportanceBy,
    Kind,
    Namespace,
    NotFound,
    RuleViolation,
    SourceType,
    Status,
    Strength,
    UseKind,
)
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore


@pytest.fixture
def memory(tmp_path):
    ticks = itertools.count(1_000_000, 10)
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi", "personal"))
    service = MemoryService(store, clock=lambda: next(ticks))
    yield service
    store.close()


def add(memory, text="went for a run", kind=Kind.EPISODIC, **kw):
    return memory.add_memory(text, kind, SourceType.USER, Actor.HUMAN, **kw)


def belief_with_evidence(memory, n=2):
    belief = add(memory, "Shashi likes morning runs", Kind.SEMANTIC)
    episodes = [add(memory, f"ran on day {i}") for i in range(n)]
    for e in episodes:
        memory.link_evidence(belief.memory_id, e.memory_id, EvidenceRole.SUPPORTS,
                             EvidenceKind.OBSERVED, Strength.STRONG, Actor.SYSTEM)
    return belief, episodes


# 1. create / read / update keeps versions ---------------------------------


def test_create_and_read(memory):
    record = add(memory, importance=7)
    got = memory.get(record.memory_id)
    assert got.content == "went for a run"
    assert got.importance == 7
    assert got.slot_id == 1
    assert got.version == 1
    assert got.confidence_band is ConfidenceBand.UNKNOWN


def test_update_keeps_previous_version(memory):
    record = add(memory, "I like tea")
    memory.update_content(record.memory_id, "I like coffee", Actor.HUMAN, "changed mind")
    memory.update_content(record.memory_id, "I like water", Actor.HUMAN, "again")
    now = memory.get(record.memory_id)
    assert (now.content, now.version) == ("I like water", 3)
    old = memory.store.list_versions(record.memory_id)
    assert [(v.version, v.content) for v in old] == [(1, "I like tea"), (2, "I like coffee")]
    assert old[0].reason == "changed mind"


def test_importance_must_be_whole_number_1_to_10(memory):
    for bad in (0, 11, 2.5, True, "5"):
        with pytest.raises(RuleViolation):
            add(memory, importance=bad)


def test_empty_content_rejected(memory):
    with pytest.raises(RuleViolation):
        add(memory, "   ")


# 2. deleting evidence flags dependent beliefs ----------------------------


def test_deleting_all_evidence_flags_belief(memory):
    belief, episodes = belief_with_evidence(memory, 1)
    assert memory.get(belief.memory_id).confidence_band is ConfidenceBand.POSSIBLE
    memory.delete(episodes[0].memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    after = memory.get(belief.memory_id)
    assert after.status is Status.FLAGGED
    assert after.support_count == 0
    assert after.confidence_band is ConfidenceBand.UNKNOWN


def test_deleting_one_of_two_pieces_weakens_but_keeps_belief(memory):
    belief, episodes = belief_with_evidence(memory, 2)
    before = memory.get(belief.memory_id)
    assert before.confidence_band is ConfidenceBand.STRONGLY_SUPPORTED
    memory.delete(episodes[0].memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    after = memory.get(belief.memory_id)
    assert after.status is Status.ACTIVE
    assert after.support_count == 1
    assert after.confidence_band is ConfidenceBand.POSSIBLE


def test_contradicting_evidence_lowers_band(memory):
    belief, _ = belief_with_evidence(memory, 2)
    note = add(memory, "skipped runs all month")
    memory.link_evidence(belief.memory_id, note.memory_id, EvidenceRole.CONTRADICTS,
                         EvidenceKind.OBSERVED, Strength.STRONG, Actor.SYSTEM)
    after = memory.get(belief.memory_id)
    assert after.contradict_count == 1
    assert after.confidence_band is ConfidenceBand.POSSIBLE


def test_memory_cannot_be_its_own_evidence(memory):
    record = add(memory)
    with pytest.raises(RuleViolation):
        memory.link_evidence(record.memory_id, record.memory_id, EvidenceRole.SUPPORTS,
                             EvidenceKind.OBSERVED, Strength.STRONG, Actor.SYSTEM)


# 3. recall never changes confidence ---------------------------------------


def test_recall_records_use_and_leaves_confidence_alone(memory):
    belief, _ = belief_with_evidence(memory, 2)
    before = memory.get(belief.memory_id)
    for _ in range(25):
        memory.recall(belief.memory_id)
    after = memory.get(belief.memory_id)
    assert after.confidence_band == before.confidence_band
    assert after.support_count == before.support_count
    assert after.version == before.version
    uses = memory.store.list_uses(belief.memory_id)
    retrieved = [u for u in uses if u.how is UseKind.RETRIEVED]
    confirmed = [u for u in uses if u.how is UseKind.CONFIRMED_BY_EVIDENCE]
    assert len(retrieved) == 25
    assert len(confirmed) == 2  # one per supporting link (D-062: a confirmation is a use)


def test_get_does_not_record_a_use(memory):
    record = add(memory)
    memory.get(record.memory_id)
    assert memory.store.list_uses(record.memory_id) == []


# 4. AI suggestions are never the user's memories ---------------------------


def test_ai_cannot_store_output_as_user_memory(memory):
    with pytest.raises(RuleViolation):
        memory.add_memory("you felt ignored", Kind.EPISODIC, SourceType.USER, Actor.LLM)


def test_ai_inference_is_stored_as_inference_with_ai_importance(memory):
    guess = memory.add_memory("maybe felt ignored", Kind.SEMANTIC,
                              SourceType.AI_INFERENCE, Actor.LLM, importance=6)
    assert guess.source_type is SourceType.AI_INFERENCE
    assert guess.importance_by is ImportanceBy.AI


def test_only_a_human_can_confirm_an_inference(memory):
    guess = memory.add_memory("maybe felt ignored", Kind.SEMANTIC,
                              SourceType.AI_INFERENCE, Actor.LLM)
    with pytest.raises(RuleViolation):
        memory.confirm_ai_inference(guess.memory_id, Actor.LLM)
    confirmed = memory.confirm_ai_inference(guess.memory_id, Actor.HUMAN)
    assert confirmed.source_type is SourceType.USER
    assert confirmed.version == 2
    assert any(a.action == "user_confirmed" for a in memory.store.list_audit(guess.memory_id))


def test_ai_cannot_rewrite_a_user_memory(memory):
    record = add(memory)
    with pytest.raises(RuleViolation):
        memory.update_content(record.memory_id, "something else", Actor.LLM, "tidy")


# 5. namespaces are isolated -------------------------------------------------


def test_namespaces_use_separate_files_and_cannot_see_each_other(tmp_path):
    a = open_memory(tmp_path, Namespace("alice", "personal"))
    b = open_memory(tmp_path, Namespace("bob", "personal"))
    p = open_memory(tmp_path, Namespace("alice", "project-x"))
    record = a.add_memory("alice secret", Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
    for other in (b, p):
        with pytest.raises(NotFound):
            other.get(record.memory_id)
        assert other.store.count() == 0
    assert (tmp_path / "alice" / "personal.db").exists()
    assert (tmp_path / "bob" / "personal.db").exists()
    assert (tmp_path / "alice" / "project-x.db").exists()


def test_file_cannot_be_opened_as_another_namespace(tmp_path):
    SqliteMemoryStore.open(tmp_path, Namespace("alice", "personal")).close()
    (tmp_path / "bob").mkdir()
    (tmp_path / "alice" / "personal.db").rename(tmp_path / "bob" / "personal.db")
    with pytest.raises(ValueError):
        SqliteMemoryStore.open(tmp_path, Namespace("bob", "personal"))


def test_namespace_names_are_validated():
    for bad in ("../x", "a/b", "", "x" * 65, "a b"):
        with pytest.raises(ValueError):
            Namespace(bad)


def test_files_are_owner_only(tmp_path):
    open_memory(tmp_path, Namespace("alice"))
    assert (tmp_path / "alice").stat().st_mode & 0o777 == 0o700
    assert (tmp_path / "alice" / "personal.db").stat().st_mode & 0o777 == 0o600


# 6. deletion leaves an audit entry and no content ---------------------------


def test_deleted_memory_leaves_audit_and_no_content_anywhere(memory, tmp_path):
    secret = "UNIQUE-SECRET-PHRASE-12345"
    record = add(memory, secret)
    memory.update_content(record.memory_id, secret + " v2", Actor.HUMAN, "edit")
    memory.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)

    tomb = memory.get(record.memory_id)
    assert tomb.status is Status.DELETED
    assert tomb.content == ""
    assert tomb.deleted_at is not None
    assert memory.store.list_versions(record.memory_id) == []
    actions = [a.action for a in memory.store.list_audit(record.memory_id)]
    assert actions[-1] == "deleted"
    with pytest.raises(NotFound):
        memory.recall(record.memory_id)

    memory.store.close()
    raw = (tmp_path / "shashi" / "personal.db").read_bytes()
    assert secret.encode() not in raw


def test_ids_are_never_reused(memory):
    first = add(memory, "one")
    memory.delete(first.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    second = add(memory, "two")
    assert second.slot_id > first.slot_id
    assert second.memory_id != first.memory_id


# rules for protection, flags, labels, archive --------------------------------


def test_identity_and_goal_are_protected_by_rule(memory):
    assert add(memory, "name is Shashi", Kind.IDENTITY).protected
    assert add(memory, "finish MVP-1", Kind.GOAL).protected
    assert not add(memory, "had tea", Kind.EPISODIC).protected


def test_flags_and_archive(memory):
    record = add(memory)
    flagged = memory.set_flags(record.memory_id, Actor.HUMAN, dont_raise=True,
                               restricted=True)
    assert flagged.dont_raise and flagged.restricted
    archived = memory.archive(record.memory_id, Actor.HUMAN, "moved past")
    assert archived.status is Status.ARCHIVED
    assert archived.dont_raise


def test_label_history_is_kept(memory):
    record = add(memory)
    memory.set_emotional_label(record.memory_id, EmotionalLabel.PAINFUL, Actor.HUMAN)
    memory.set_emotional_label(record.memory_id, EmotionalLabel.MOVED_PAST, Actor.HUMAN)
    assert memory.get(record.memory_id).emotional_label is EmotionalLabel.MOVED_PAST
    labels = [label for label, _, _ in memory.store.list_labels(record.memory_id)]
    assert labels == ["painful", "moved_past"]


def test_failed_write_rolls_back(memory):
    record = add(memory)
    before = memory.store.count()
    with pytest.raises(sqlite3.IntegrityError), memory.store.transaction():
        memory.store.insert(memory.get(record.memory_id))  # duplicate memory_id
    assert memory.store.count() == before
