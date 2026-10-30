"""Memory lifecycle invariants (MEMORY_LIFECYCLE_INVARIANTS.md): time, duplicates, idempotency, deletion."""

import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import (
    Actor,
    DeleteReason,
    Kind,
    Namespace,
    NotFound,
    RuleViolation,
    SourceType,
    Status,
    TimeState,
)
from eq_memory.retrieval import MemorySearch

DAY = 86_400_000
T0 = 1_800_000_000_000
BACKENDS = ["exact", "turbovec"]


def open_search(tmp_path, backend="exact"):
    return MemorySearch.open(tmp_path, Namespace("shashi"), HashEmbedder(), backend)


def add(search, text, **options):
    return search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN, **options)


def found(search, query, now, **options):
    return [h.record.content for h in search.search(query, 10, now_ms=now, **options)]


@pytest.fixture(params=BACKENDS)
def search(tmp_path, request):
    return open_search(tmp_path, request.param)


# --- I4: time lifecycle ------------------------------------------------------


def test_expired_memory_is_hidden_from_the_moment_it_expires(search):
    add(search, "Dentist appointment on Tuesday", expires_at=T0 + DAY)
    assert found(search, "dentist appointment", T0 + DAY - 1) == ["Dentist appointment on Tuesday"]
    assert found(search, "dentist appointment", T0 + DAY) == []
    assert found(search, "dentist appointment", T0 + 30 * DAY) == []


def test_a_person_can_still_ask_for_expired_memories(search):
    add(search, "Dentist appointment on Tuesday", expires_at=T0 + DAY)
    hits = search.search("dentist appointment", 5, now_ms=T0 + 2 * DAY, user_initiated=True)
    assert [h.time_state for h in hits] == [TimeState.PAST]


def test_future_memory_is_found_and_labelled_future(search):
    add(search, "Flight to Berlin leaves at 7 am", start_time=T0 + 5 * DAY, expires_at=T0 + 6 * DAY)
    hit = search.search("flight to berlin", 5, now_ms=T0)[0]
    assert hit.time_state is TimeState.FUTURE
    present = search.search("flight to berlin", 5, now_ms=T0 + 5 * DAY + 1)[0]
    assert present.time_state is TimeState.PRESENT
    assert found(search, "flight to berlin", T0 + 6 * DAY) == []


def test_memory_without_times_never_expires(search):
    add(search, "My dog is called Luna")
    assert found(search, "dog called", T0 + 10_000 * DAY) == ["My dog is called Luna"]


def test_window_must_end_after_it_starts(search):
    with pytest.raises(RuleViolation):
        add(search, "x", start_time=T0 + DAY, expires_at=T0)


def test_changing_the_time_window_takes_effect_in_search(search):
    record = add(search, "Project review on Friday")
    search.memory.set_time_window(record.memory_id, Actor.HUMAN, start_time=None, expires_at=T0)
    assert found(search, "project review", T0 + 1) == []


def test_purge_removes_expired_memories_for_good(tmp_path):
    search = open_search(tmp_path, "turbovec")
    gone = add(search, "Dentist appointment on Tuesday secretword", expires_at=T0 + DAY)
    keep = add(search, "My dog is called Luna")
    assert search.purge_expired(now=T0 + DAY - 1) == 0
    assert search.purge_expired(now=T0 + DAY) == 1
    assert search.store.get(gone.memory_id).status is Status.DELETED
    assert search.store.get(keep.memory_id).status is Status.ACTIVE
    assert search.store.count_embeddings() == 1 and len(search.index) == 1
    assert [r.reason for r in search.store.list_audit(gone.memory_id) if r.action == "deleted"] == ["expired"]
    search.close()
    assert b"secretword" not in (tmp_path / "shashi" / "personal.db").read_bytes()


def test_purge_grace_period(search):
    add(search, "Dentist appointment on Tuesday", expires_at=T0 + DAY)
    assert search.purge_expired(now=T0 + DAY + 100, grace_ms=1000) == 0
    assert search.purge_expired(now=T0 + DAY + 1000, grace_ms=1000) == 1


# --- I8: duplicates and idempotency ------------------------------------------


def test_identical_text_is_not_stored_twice(search):
    first = add(search, "My dog is called Luna.")
    again = add(search, "  my DOG is called luna ")
    assert again.memory_id == first.memory_id
    assert search.store.count() == 1 and search.store.count_embeddings() == 1 and len(search.index) == 1
    assert [r.action for r in search.store.list_audit(first.memory_id)] == ["created", "duplicate_ignored"]


def test_similar_facts_with_different_meaning_stay_separate(search):
    add(search, "I drive a red car.")
    add(search, "I drive a green car.")
    add(search, "My dog's name is Luna")
    add(search, "My dog is called Luna")
    assert search.store.count() == 4


def test_same_text_in_a_different_time_window_is_a_different_memory(search):
    add(search, "Team meeting on Friday", start_time=T0, expires_at=T0 + DAY)
    add(search, "Team meeting on Friday", start_time=T0 + 7 * DAY, expires_at=T0 + 8 * DAY)
    assert search.store.count() == 2


def test_same_text_but_different_kind_is_a_different_memory(search):
    add(search, "Learn Spanish")
    search.add_memory("Learn Spanish", Kind.GOAL, SourceType.USER, Actor.HUMAN)
    assert search.store.count() == 2


def test_retry_with_the_same_key_does_nothing_new(search):
    first = add(search, "My manager is Priya", idempotency_key="k1")
    for _ in range(3):
        again = add(search, "My manager is Priya", idempotency_key="k1")
        assert again.memory_id == first.memory_id
    assert search.store.count() == 1 and len(search.index) == 1
    assert len(search.store.list_audit(first.memory_id)) == 1  # only "created"


def test_a_key_cannot_be_reused_for_a_different_request(search):
    add(search, "My manager is Priya", idempotency_key="k1")
    with pytest.raises(RuleViolation):
        add(search, "My manager is Omar", idempotency_key="k1")
    assert search.store.count() == 1


def test_update_retry_with_the_same_key_creates_one_version(search):
    record = add(search, "My manager is Priya")
    for _ in range(3):
        updated = search.update_content(record.memory_id, "My manager is Omar", Actor.HUMAN,
                                        "correction", idempotency_key="u1")
    assert updated.version == 2
    assert [v.version for v in search.store.list_versions(record.memory_id)] == [1]
    assert found(search, "my manager", T0) == ["My manager is Omar"]


def test_updating_to_the_text_it_already_has_changes_nothing(search):
    record = add(search, "My manager is Priya")
    same = search.update_content(record.memory_id, "my manager is priya.", Actor.HUMAN, "again")
    assert same.version == 1 and search.store.list_versions(record.memory_id) == []


def test_update_cannot_create_a_duplicate_of_another_memory(search):
    add(search, "My manager is Priya")
    other = add(search, "My neighbour is Omar")
    with pytest.raises(RuleViolation):
        search.update_content(other.memory_id, "My manager is Priya", Actor.HUMAN, "oops")


def test_a_retried_add_cannot_bring_back_a_forgotten_memory(search):
    record = add(search, "I am allergic to sesame", idempotency_key="k-allergy")
    search.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    again = add(search, "I am allergic to sesame", idempotency_key="k-allergy")
    assert again.status is Status.DELETED
    assert found(search, "allergic", T0) == []
    assert search.store.count() == 1


def test_delete_retry_with_the_same_key_is_safe(search):
    record = add(search, "My dog is called Luna")
    first = search.delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED, idempotency_key="d1")
    again = search.delete(record.memory_id, Actor.HUMAN, DeleteReason.OUTDATED, idempotency_key="d1")
    assert first.memory_id == again.memory_id and again.status is Status.DELETED
    assert [r.action for r in search.store.list_audit(record.memory_id)].count("deleted") == 1


def test_delete_without_a_key_on_a_deleted_memory_still_reports_not_found(search):
    record = add(search, "x memory")
    search.delete(record.memory_id, Actor.HUMAN, DeleteReason.INCORRECT)
    with pytest.raises(NotFound):
        search.delete(record.memory_id, Actor.HUMAN, DeleteReason.INCORRECT)


def test_a_key_used_for_one_action_cannot_be_reused_for_another(search):
    record = add(search, "My dog is called Luna", idempotency_key="shared")
    with pytest.raises(RuleViolation):
        search.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED,
                      idempotency_key="shared")


# --- I2: deletion leaves no fact behind ---------------------------------------


def test_delete_reason_must_come_from_the_fixed_list(search):
    record = add(search, "My dog is called Luna")
    with pytest.raises(RuleViolation):
        search.delete(record.memory_id, Actor.HUMAN, "he asked me to forget that Luna is my dog")
    assert search.store.get(record.memory_id).status is Status.ACTIVE


def test_nothing_about_a_deleted_fact_remains_in_the_database(tmp_path):
    search = open_search(tmp_path, "turbovec")
    secret = "my passphrase is zebra-quartz-9921"
    record = add(search, secret, idempotency_key="k-secret")
    search.update_content(record.memory_id, secret + " v2", Actor.HUMAN, "edit")
    search.delete(record.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    tomb = search.store.get(record.memory_id)
    assert tomb.content == "" and tomb.content_key is None
    assert search.store.get_idempotency("k-secret").fingerprint == "deleted"
    search.close()
    for path in (tmp_path / "shashi").iterdir():
        assert b"zebra-quartz" not in path.read_bytes(), path.name
    assert [r.reason for r in open_search(tmp_path).store.list_audit(record.memory_id)
            if r.action == "deleted"] == ["user_requested"]


# --- I3: superseded values ----------------------------------------------------


def test_old_value_is_never_returned_after_a_correction(search):
    record = add(search, "My review is on Monday")
    search.update_content(record.memory_id, "My review is on Thursday", Actor.HUMAN, "changed")
    assert found(search, "my review", T0) == ["My review is on Thursday"]
    assert found(search, "my review monday", T0) == ["My review is on Thursday"]


# --- I7: restart keeps the exact state ----------------------------------------


@pytest.mark.parametrize("backend", BACKENDS)
def test_restart_keeps_state_and_idempotency(tmp_path, backend):
    first = open_search(tmp_path, backend)
    kept = add(first, "My dog is called Luna", idempotency_key="a1")
    changed = add(first, "My review is on Monday")
    first.update_content(changed.memory_id, "My review is on Thursday", Actor.HUMAN, "changed")
    gone = add(first, "Old plan secretword")
    first.delete(gone.memory_id, Actor.HUMAN, DeleteReason.OUTDATED, idempotency_key="d9")
    timed = add(first, "Dentist on Tuesday", start_time=T0, expires_at=T0 + DAY)
    before = {r.memory_id: r for r in map(first.store.get, first.store.iter_ids())}
    first.close()

    second = open_search(tmp_path, backend)
    after = {r.memory_id: r for r in map(second.store.get, second.store.iter_ids())}
    assert after == before
    assert add(second, "My dog is called Luna", idempotency_key="a1").memory_id == kept.memory_id
    retried = second.delete(gone.memory_id, Actor.HUMAN, DeleteReason.OUTDATED, idempotency_key="d9")
    assert retried.status is Status.DELETED
    assert second.store.count() == 4 and second.store.count_embeddings() == 3
    assert found(second, "dentist on tuesday", T0 + DAY // 2)[0] == "Dentist on Tuesday"
    assert "Dentist on Tuesday" not in found(second, "dentist on tuesday", T0 + DAY)
    assert "Old plan secretword" not in found(second, "old plan", T0)
    assert second.store.get(timed.memory_id).start_time == T0


# --- I6: a crash between the database commit and the index save ----------------


class Crash(Exception):
    pass


def crash_on(obj, name):
    def boom(*args, **kwargs):
        raise Crash(name)

    setattr(obj, name, boom)


def test_crash_after_a_delete_never_returns_the_deleted_memory(tmp_path):
    search = open_search(tmp_path, "turbovec")
    gone = add(search, "I am allergic to sesame")
    add(search, "My dog is called Luna")
    crash_on(search.index, "remove")
    with pytest.raises(Crash):
        search.delete(gone.memory_id, Actor.HUMAN, DeleteReason.USER_REQUESTED)
    again = open_search(tmp_path, "turbovec")
    assert "I am allergic to sesame" not in found(again, "allergic sesame", T0)
    assert len(again.index) == again.store.count_embeddings() == 1


def test_crash_after_an_update_does_not_leave_a_stale_vector(tmp_path):
    search = open_search(tmp_path, "turbovec")
    for n in range(400):  # far more than the index's 100-candidate pool, so a stale vector can hide a memory
        add(search, f"filler note {n} about gardens and weather")
    record = add(search, "My review is on Monday")
    crash_on(search.index, "add")  # the database already holds the new text and vector
    with pytest.raises(Crash):
        search.update_content(record.memory_id, "Dentist appointment tomorrow", Actor.HUMAN, "edit")
    again = open_search(tmp_path, "turbovec")
    assert again._saved_version() == again.store.index_version()  # the file was rebuilt, not trusted
    top = again.search("dentist appointment tomorrow", 1, now_ms=T0)[0].record.content
    assert top == "Dentist appointment tomorrow"
