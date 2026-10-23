"""Check 8 of MVP-3: importance and accessibility must not hurt search quality.

Real embedding model, the 50-question synthetic test set, and random
importance, ages and use histories (which carry no information about the right
answer, so this is the hardest case for adding them). Top-10 recall with the
full ranking must be no more than 2 points below relevance-only ranking.
Skipped if the model files are not cached in data/models.
"""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.model import Actor, Kind, Namespace, SourceType, UseKind, UseRow
from eq_memory.ranking import DEFAULT, GOAL_IDENTITY, MS_PER_HOUR, RECENT
from eq_memory.retrieval import MemorySearch

sys.path.insert(0, str(Path(__file__).parent))
from memory_eval_set import build

CACHE = Path("data/models")
pytestmark = pytest.mark.skipif(
    not CACHE.exists() or not any(CACHE.iterdir()), reason="embedding model not cached"
)
NOW = 1_800_000_000_000  # fixed "now" in UTC ms


def test_ranking_does_not_reduce_top10_recall_more_than_two_points(tmp_path):
    embedder = FastEmbedEmbedder(DEFAULT_MODEL, CACHE)
    search = MemorySearch.open(tmp_path, Namespace("q"), embedder, "turbovec")
    memories, questions = build()
    rng = np.random.default_rng(3)
    slot_of = {}
    for text in memories:
        rec = search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
        age_h = float(rng.uniform(1, 365 * 24))
        rec = replace(rec, created_at=NOW - int(age_h * MS_PER_HOUR),
                      importance=int(np.clip(round(rng.normal(5, 2.2)), 1, 10)))
        search.store.replace(rec)
        for _ in range(int(rng.geometric(0.4)) - 1):
            when = NOW - int(rng.uniform(0, age_h) * MS_PER_HOUR)
            search.store.add_use(UseRow(rec.memory_id, when, UseKind.RETRIEVED))
        slot_of[text] = rec.slot_id

    def in_top10_by_relevance(question, target_text):
        raw = search.index.search(embedder.embed_query(question), 10)
        return slot_of[target_text] in {slot for slot, _ in raw}

    base = np.mean([in_top10_by_relevance(q, memories[t]) for q, t in questions])
    for profile in (DEFAULT, GOAL_IDENTITY, RECENT):
        hit = np.mean([
            memories[t] in [h.record.content
                            for h in search.search(q, 10, now_ms=NOW, profile=profile)]
            for q, t in questions
        ])
        assert hit >= base - 0.02, f"{profile}: {hit:.2f} vs relevance-only {base:.2f}"
    search.close()
