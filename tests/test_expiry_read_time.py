"""T-S2-05: an expired memory is never returned, even if cleanup has not run (D-063).

Paths that deliberately still show expired memories, because a person may ask to see them (D-063 point 4) or they
manage or measure memories rather than retrieve them for EQ to use: a search with user_initiated=True,
cleanup_candidates, MemoryService.recall(memory_id) (nothing calls it yet), eq_ui list_memories, eq_eval
stored_memories and the adapter's count(). A new retrieval path for EQ itself must go through MemorySearch._visible.
"""

from __future__ import annotations

import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Kind, Namespace, SourceType, Status, TimeState
from eq_memory.retrieval import MemorySearch

DAY = 86_400_000
T0 = 1_800_000_000_000
BACKENDS = ["exact", "turbovec"]
EXPIRED_TEXT = "Dentist appointment on Tuesday at nine"


def open_search(tmp_path, backend):
    return MemorySearch.open(tmp_path, Namespace("shashi"), HashEmbedder(), backend)


def add(search, text, **options):
    return search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN, **options)


def texts(hits):
    return [h.record.content for h in hits]


@pytest.fixture(params=BACKENDS)
def search(tmp_path, request):
    return open_search(tmp_path, request.param)


def test_an_expired_memory_is_still_stored_but_never_returned(search):
    record = add(search, EXPIRED_TEXT, expires_at=T0 + DAY)
    later = T0 + 3 * DAY
    # nothing has cleaned it up: it is still in the database and in the index
    assert search.store.get(record.memory_id).status is Status.ACTIVE
    assert len(search.index) == 1
    for query in (EXPIRED_TEXT, "dentist", "something unrelated about gardening"):
        assert search.search(query, 10, now_ms=later) == []
    assert search.search(EXPIRED_TEXT, 10, now_ms=later, profile="recent") == []


def test_the_default_clock_decides_when_no_time_is_given(tmp_path):
    clock_now = [T0]
    search = open_search(tmp_path, "exact")
    search._clock = lambda: clock_now[0]
    add(search, EXPIRED_TEXT, expires_at=T0 + DAY)
    assert texts(search.search(EXPIRED_TEXT, 5)) == [EXPIRED_TEXT]
    clock_now[0] = T0 + DAY
    assert search.search(EXPIRED_TEXT, 5) == []


def test_live_memories_are_found_even_when_many_expired_ones_match_better(search):
    for number in range(130):  # more than ranking.gate (100), all nearer to the query than the live one
        add(search, f"{EXPIRED_TEXT} number {number}", expires_at=T0 + DAY)
    add(search, "Dentist on Tuesday, bring the insurance card")
    hits = search.search(EXPIRED_TEXT, 3, now_ms=T0 + 2 * DAY)
    assert texts(hits) == ["Dentist on Tuesday, bring the insurance card"]


def test_a_memory_expiring_later_is_returned_until_that_moment(search):
    add(search, EXPIRED_TEXT, expires_at=T0 + 2 * DAY)
    assert texts(search.search(EXPIRED_TEXT, 5, now_ms=T0 + 2 * DAY - 1)) == [EXPIRED_TEXT]
    assert search.search(EXPIRED_TEXT, 5, now_ms=T0 + 2 * DAY) == []


def test_changing_the_expiry_takes_effect_on_the_next_read(search):
    record = add(search, EXPIRED_TEXT)
    assert texts(search.search(EXPIRED_TEXT, 5, now_ms=T0)) == [EXPIRED_TEXT]
    search.memory.set_time_window(record.memory_id, Actor.HUMAN, start_time=None, expires_at=T0 - 1)
    assert search.search(EXPIRED_TEXT, 5, now_ms=T0) == []


def test_only_a_person_asking_directly_can_still_see_it_and_it_is_labelled_past(search):
    add(search, EXPIRED_TEXT, expires_at=T0 + DAY)
    hits = search.search(EXPIRED_TEXT, 5, now_ms=T0 + 2 * DAY, user_initiated=True)
    assert [h.time_state for h in hits] == [TimeState.PAST]


def test_the_search_really_depends_on_the_visibility_rule(search, monkeypatch):
    """Checks the harness: with a rule that ignores time, an expired memory comes back. The other tests carry the proof."""
    add(search, EXPIRED_TEXT, expires_at=T0 + DAY)
    later = T0 + 3 * DAY
    assert search.search(EXPIRED_TEXT, 5, now_ms=later) == []

    def without_the_time_check(record, user_initiated, now):
        return record.status is not Status.DELETED

    monkeypatch.setattr(MemorySearch, "_visible", staticmethod(without_the_time_check))
    assert texts(search.search(EXPIRED_TEXT, 5, now_ms=later)) == [EXPIRED_TEXT]


def test_every_read_path_of_the_search_goes_through_the_visibility_rule(search, monkeypatch):
    """A new way to read memories must call _visible, or this fails."""
    add(search, EXPIRED_TEXT, expires_at=T0 + DAY)
    calls = []
    real = MemorySearch._visible

    def spy(record, user_initiated, now):
        calls.append(record.memory_id)
        return real(record, user_initiated, now)

    monkeypatch.setattr(MemorySearch, "_visible", staticmethod(spy))
    search.search(EXPIRED_TEXT, 5, now_ms=T0 + 2 * DAY)
    assert calls
