"""Tests for MVP-3: accessibility, staged ranking, profiles and cleanup list.

Accessibility values are worked out by hand from B = ln(sum of hours**-0.5).
"""

import hashlib
import math

import pytest

from eq_memory.embedding import HashEmbedder
from eq_memory.model import Actor, Kind, Namespace, SourceType, UseKind, UseRow
from eq_memory.ranking import (
    DEFAULT,
    GOAL_IDENTITY,
    MS_PER_HOUR,
    PROFILES,
    RECENT,
    RankingConfig,
    Weights,
    accessibility_level,
    accessibility_score,
    base_level,
    boost,
    combine,
    importance_score,
    scale_relevance,
    select_profile,
    suggest_importance,
)
from eq_memory.retrieval import MemorySearch

CFG = RankingConfig()
NOW = 1_000_000 * MS_PER_HOUR  # an arbitrary fixed "now"


def ago(hours):
    return NOW - int(hours * MS_PER_HOUR)


# --- the formula, with hand-worked values ----------------------------------


def test_one_use_one_hour_ago_is_zero():
    assert base_level([ago(1)], NOW, CFG) == pytest.approx(0.0, abs=1e-12)


def test_uses_one_and_four_hours_ago_is_ln_1_5():
    assert base_level([ago(1), ago(4)], NOW, CFG) == pytest.approx(math.log(1.5))
    assert base_level([ago(1), ago(4)], NOW, CFG) == pytest.approx(0.405465, abs=1e-6)


def test_one_use_100_hours_ago():
    assert base_level([ago(100)], NOW, CFG) == pytest.approx(-0.5 * math.log(100))


def test_very_recent_use_is_clamped_to_one_minute():
    expected = 0.5 * math.log(60)
    assert base_level([NOW], NOW, CFG) == pytest.approx(expected)
    assert base_level([NOW - 30_000], NOW, CFG) == pytest.approx(expected)


def test_no_uses_does_not_take_log_of_zero():
    level = base_level([], NOW, CFG)
    assert level == pytest.approx(CFG.floor_level)
    assert math.isfinite(level)


def test_memory_fades_with_time_and_a_use_raises_it():
    uses = [ago(2)]
    levels = [base_level(uses, NOW + h * MS_PER_HOUR, CFG) for h in (0, 10, 100, 1000)]
    assert levels == sorted(levels, reverse=True)
    assert len(set(levels)) == 4
    later = NOW + 100 * MS_PER_HOUR
    assert base_level([*uses, later], later, CFG) > base_level(uses, later, CFG)


def test_old_repeated_use_recovers_higher_than_a_single_old_use():
    month = 720
    repeated = [ago(month)] * 10 + [NOW]  # ten old uses, then used again now
    once = [ago(month), NOW]  # created long ago, used again now
    assert base_level(repeated, NOW, CFG) > base_level(once, NOW, CFG)


def test_protected_memory_never_falls_below_floor():
    ancient = [ago(5 * 8766)]
    plain = accessibility_level(ancient, NOW, False, CFG)
    protected = accessibility_level(ancient, NOW, True, CFG)
    assert plain < CFG.floor_level
    assert protected == pytest.approx(CFG.floor_level)
    assert CFG.floor_level == pytest.approx(-0.5 * math.log(8766))


def test_accessibility_score_is_half_at_one_week_and_stays_in_range():
    week = base_level([ago(168)], NOW, CFG)
    assert accessibility_score(week, CFG) == pytest.approx(0.5)
    for level in (-50, -4, 0, 4, 50):
        assert 0.0 <= accessibility_score(level, CFG) <= 1.0
    assert accessibility_score(1.0, CFG) > accessibility_score(-1.0, CFG)


def test_importance_scaling_and_suggested_defaults():
    assert importance_score(1) == 0.0
    assert importance_score(10) == 1.0
    assert importance_score(5) == pytest.approx(4 / 9)
    assert suggest_importance("identity") == 8
    assert suggest_importance("goal") == 8
    assert suggest_importance("episodic") == 4


def test_relevance_scaling():
    assert scale_relevance([0.2, 0.6, 0.4]) == pytest.approx([0.0, 1.0, 0.5])
    assert scale_relevance([0.5, 0.5]) == [1.0, 1.0]


def test_combine_matches_hand_calculation():
    weights = Weights(2.0, 0.5)  # importance 2, accessibility 0.5
    lift = (2.0 * 0.5 + 0.5 * 0.2) / 2.5  # 0.44
    assert boost(0.5, 0.2, weights) == pytest.approx(0.44)
    assert combine(0.8, 0.5, 0.2, weights) == pytest.approx(0.8 * (0.7 + 0.3 * lift))
    assert combine(0.8, 0.5, 0.2, weights) == pytest.approx(0.6656)


def test_boost_cannot_overpower_relevance():
    weights = PROFILES[DEFAULT]
    best_boost = combine(1.0, 0.0, 0.0, weights)  # most relevant, no boost
    worst_boost = combine(0.0, 1.0, 1.0, weights)  # irrelevant, full boost
    assert worst_boost == 0.0
    assert best_boost == pytest.approx(0.7)
    # a clearly less relevant memory cannot win on boost alone
    assert combine(0.65, 1.0, 1.0, weights) < best_boost


@pytest.mark.parametrize(
    ("query", "profile"),
    [
        ("What is my career goal?", GOAL_IDENTITY),
        ("What are his long-term values?", GOAL_IDENTITY),
        ("What did I discuss yesterday?", RECENT),
        ("What did we talk about last week?", RECENT),
        ("What does he usually eat for breakfast?", DEFAULT),
        ("Who has a peanut allergy?", DEFAULT),
    ],
)
def test_profile_selection(query, profile):
    assert select_profile(query) == profile


# --- ranking through search ------------------------------------------------


def make(tmp_path, ranking=None):
    return MemorySearch.open(tmp_path, Namespace("rank"), HashEmbedder(), "exact", ranking)


def add_at(search, text, created, importance, kind=Kind.EPISODIC):
    """Add a memory and set its creation time (the test clock is fixed)."""
    record = search.add_memory(text, kind, SourceType.USER, Actor.HUMAN,
                               importance=importance)
    from dataclasses import replace

    search.store.replace(replace(record, created_at=created))
    return record


def test_profile_changes_which_memory_ranks_first(tmp_path):
    search = make(tmp_path)
    old_important = add_at(search, "plan the kerala trip in january", ago(8766), 9)
    new_minor = add_at(search, "plan the kerala trip in january", NOW, 2)
    q = "plan the kerala trip in january"

    default = search.search(q, 2, now_ms=NOW, profile=DEFAULT)
    goal = search.search(q, 2, now_ms=NOW, profile=GOAL_IDENTITY)
    recent = search.search(q, 2, now_ms=NOW, profile=RECENT)

    assert default[0].record.memory_id == new_minor.memory_id
    assert goal[0].record.memory_id == old_important.memory_id
    assert recent[0].record.memory_id == new_minor.memory_id
    assert goal[0].profile == GOAL_IDENTITY


def test_profile_is_chosen_from_the_wording(tmp_path):
    search = make(tmp_path)
    add_at(search, "my goal is to do research", NOW, 5)
    assert search.search("what is my goal", 1, now_ms=NOW)[0].profile == GOAL_IDENTITY
    assert search.search("what happened yesterday", 1, now_ms=NOW)[0].profile == RECENT


def test_breakdown_is_returned_with_every_hit(tmp_path):
    search = make(tmp_path)
    add_at(search, "badminton on saturday morning", ago(48), 7)
    hit = search.search("badminton saturday", 1, now_ms=NOW)[0]
    assert hit.relevance > 0
    assert hit.relevance_scaled == 1.0
    assert hit.importance_scaled == pytest.approx(6 / 9)
    assert hit.base_level == pytest.approx(-0.5 * math.log(48))
    assert hit.accessibility == pytest.approx(accessibility_score(hit.base_level, CFG))
    assert hit.use_count == 1
    expected = combine(hit.relevance_scaled, hit.importance_scaled, hit.accessibility,
                       CFG.profiles[DEFAULT], CFG.boost_share)
    assert hit.boost == pytest.approx(
        boost(hit.importance_scaled, hit.accessibility, CFG.profiles[DEFAULT]))
    assert hit.score == pytest.approx(expected)


def test_ties_break_by_memory_id(tmp_path):
    search = make(tmp_path)
    for _ in range(4):
        add_at(search, "identical note about tea", ago(10), 5)
    hits = search.search("identical note about tea", 4, now_ms=NOW)
    ids = [h.record.memory_id for h in hits]
    assert len({h.score for h in hits}) == 1
    assert ids == sorted(ids)


def test_protected_memory_keeps_floor_in_search(tmp_path):
    search = make(tmp_path)
    add_at(search, "name is shashi identity fact", ago(5 * 8766), 8, Kind.IDENTITY)
    add_at(search, "name is shashi plain note", ago(5 * 8766), 8, Kind.EPISODIC)
    hits = {h.record.kind: h for h in search.search("name is shashi", 2, now_ms=NOW)}
    assert hits[Kind.IDENTITY].base_level == pytest.approx(CFG.floor_level)
    assert hits[Kind.EPISODIC].base_level < CFG.floor_level


def test_recall_raises_accessibility_but_not_confidence(tmp_path):
    search = make(tmp_path)
    record = add_at(search, "swimming on sunday", ago(500), 5)
    before = search.search("swimming sunday", 1, now_ms=NOW)[0]
    search.store.add_use(UseRow(record.memory_id, ago(2), UseKind.RETRIEVED))  # 2 h ago
    after = search.search("swimming sunday", 1, now_ms=NOW)[0]
    assert after.accessibility > before.accessibility
    assert after.record.confidence_band == before.record.confidence_band
    assert after.record.version == before.record.version


def test_hidden_memories_stay_hidden_with_ranking(tmp_path):
    search = make(tmp_path)
    shown = add_at(search, "gardening on weekends", ago(5), 5)
    hidden = search.add_memory("gardening was painful", Kind.EPISODIC, SourceType.USER,
                               Actor.HUMAN, dont_raise=True, importance=10)
    plain = {h.record.memory_id for h in search.search("gardening", 5, now_ms=NOW)}
    asked = {h.record.memory_id
             for h in search.search("gardening", 5, user_initiated=True, now_ms=NOW, purpose="view")}
    assert plain == {shown.memory_id}
    assert asked == {shown.memory_id, hidden.memory_id}


def test_gate_limits_candidates(tmp_path):
    search = make(tmp_path, RankingConfig(gate=3))
    for i in range(10):
        add_at(search, f"tea note number {i}", ago(i + 1), 5)
    hits = search.search("tea note", 10, now_ms=NOW)  # k above the gate: gate is raised to k
    assert len(hits) == 10
    narrow = search.search("tea note", 2, now_ms=NOW)
    assert len(narrow) == 2
    candidates = search._gather(search.embedder.embed_query("tea note"), 3, False, NOW)
    assert len(candidates) == 3


# --- cleanup candidates ------------------------------------------------------


def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cleanup_list_is_read_only_and_skips_protected(tmp_path):
    search = make(tmp_path)
    old = add_at(search, "an old forgotten errand", ago(8766), 3)
    fresh = add_at(search, "something from today", NOW, 3)
    goal = add_at(search, "finish the research paper", ago(8766), 8, Kind.GOAL)
    db = tmp_path / "rank" / "personal.db"
    rows_before = (search.store.count(), len(search.store.list_audit()))
    digest = _file_hash(db)

    far_future = NOW + 5 * 8766 * MS_PER_HOUR
    listed = search.cleanup_candidates(now_ms=far_future)
    ids = [r.memory_id for r, _ in listed]

    assert old.memory_id in ids
    assert goal.memory_id not in ids  # protected
    assert fresh.memory_id in ids  # also faded after five more years
    assert [r.memory_id for r, _ in search.cleanup_candidates(now_ms=NOW)] == []
    assert all(0.0 <= acc < CFG.cleanup_below for _, acc in listed)
    assert (search.store.count(), len(search.store.list_audit())) == rows_before
    assert _file_hash(db) == digest
    assert search.memory.get(old.memory_id).content == "an old forgotten errand"
