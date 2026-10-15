"""Meaning-level search tests with the real embedding model.

These check that related wording is matched: singular and plural, synonyms and
different phrasings. They are skipped if the model files are not cached in
data/models (run `uv run eq-memory stats` once to download them). The queries
are written the way a person would ask, not adjusted to pass.
"""

from pathlib import Path

import pytest

from eq_memory.embedding import DEFAULT_MODEL, FastEmbedEmbedder
from eq_memory.model import Actor, Kind, Namespace, SourceType
from eq_memory.retrieval import MemorySearch

CACHE = Path("data/models")
pytestmark = pytest.mark.skipif(
    not CACHE.exists() or not any(CACHE.iterdir()), reason="embedding model not cached"
)

MEMORIES = [
    "Shashi is allergic to peanuts and carries tablets.",
    "Shashi plays badminton on Saturday mornings.",
    "Shashi bought a car last year and drives it to the metro.",
    "Shashi gets nervous when he has to talk in front of a big audience.",
    "The physician told Shashi to sleep earlier and drink more water.",
    "Shashi goes to the gym every morning before work.",
    "Shashi's mother was born in June and likes marigold flowers.",
    "Shashi saves money each month for a down payment on a flat.",
    "Shashi is learning German with a daily app.",
    "Shashi feels lonely since moving to a new city.",
]

# (question, expected memory index, what it tests)
CASES = [
    ("Who has a peanut allergy?", 0, "singular vs plural"),
    ("Does Shashi have a nut allergy?", 0, "category word"),
    ("When did he purchase an automobile?", 2, "synonym: car / automobile"),
    ("Is he afraid of public speaking?", 3, "paraphrase of nervous before an audience"),
    ("What did the doctor advise?", 4, "synonym: physician / doctor"),
    ("Where does he exercise?", 5, "paraphrase: gym / exercise"),
    ("Which racket sport does he enjoy?", 1, "category: badminton"),
    ("How is he planning to buy a home?", 7, "paraphrase: flat / home"),
    ("What foreign language is he studying?", 8, "paraphrase: German / foreign language"),
    ("Does he feel isolated in his new town?", 9, "synonym: lonely / isolated"),
]


@pytest.fixture(scope="module")
def embedder():
    return FastEmbedEmbedder(DEFAULT_MODEL, CACHE)


@pytest.fixture(params=["turbovec", "exact"])
def search(request, tmp_path, embedder):
    memory = MemorySearch.open(tmp_path, Namespace("sem"), embedder, request.param)
    for text in MEMORIES:
        memory.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)
    yield memory
    memory.close()


@pytest.mark.parametrize(("question", "expected", "note"), CASES)
def test_related_wording_is_matched(search, question, expected, note):
    hits = search.search(question, k=3)
    contents = [h.record.content for h in hits]
    assert MEMORIES[expected] in contents, f"{note}: got {contents}"
    assert hits[0].record.content == MEMORIES[expected], f"{note}: not ranked first"
