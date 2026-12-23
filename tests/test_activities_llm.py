"""T-S2-12 with the real local model and the real embedding model, on messages that are not in the instructions.
Skipped when Ollama is not running."""

from pathlib import Path

import pytest

from eq_consent import ConsentLedger
from eq_layer.llm import OllamaClient
from eq_memory.embedding import FastEmbedEmbedder
from eq_memory.model import Namespace
from eq_memory.sqlite_store import SqliteMemoryStore
from eq_person.activities import Activities, ActivityStatus, LlmReader
from eq_person.progress import ProgressCheck

CACHE = Path("data/models")
CLIENT = OllamaClient(model="llama3.1:8b", num_predict=400)
pytestmark = pytest.mark.skipif(not CLIENT.is_available() or not CACHE.exists(), reason="local models not available")
DAY = 86_400_000


def complete(system, message):
    return CLIENT.chat([{"role": "user", "content": message}], system=system).text


@pytest.mark.parametrize("message,finished", [
    ("I've wrapped up the newsletter, it went out this morning.", True),
    ("The bathroom repaint is completely finished.", True),
    ("I'm nearly through with the lease paperwork.", False),
    ("Haven't finished the budget spreadsheet yet.", False),
    ("The export feature is done except for the error messages.", False),
    ("I thought I'd finished the essay but the conclusion still needs rewriting.", False),
])
def test_only_a_clear_statement_counts_as_claiming_it_is_finished(message, finished):
    reading = LlmReader(complete).read(message)
    assert reading.is_activity, reading
    assert (reading.progress == "finished") is finished, reading


@pytest.mark.parametrize("message", ["What a lovely sunny afternoon.", "My sister lives in Pune.",
                                     "I am so anxious lately."])
def test_small_talk_and_facts_are_not_activities(message):
    assert not LlmReader(complete).read(message).is_activity


def test_a_project_picked_up_across_a_week(tmp_path):
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi"))
    now = [1_800_000_000_000]
    model = Activities(store, FastEmbedEmbedder(cache_dir=CACHE), LlmReader(complete), lambda: now[0])
    try:
        start = model.mention("I started building the recipe app: first I need the search screen and the login.")
        now[0] += 3 * DAY
        middle = model.mention("Back to the recipe app. Login works now; I stopped halfway through the search filters.")
        now[0] += 4 * DAY
        end = model.mention("Almost there with that recipe app, only the search screen polish is left.")
        assert (start.kind, middle.kind, end.kind) == ("new", "continued", "continued")
        assert len(model.all()) == 1
        assert any("login" in item.lower() for item in end.context.done), end.context
        assert end.context.remaining and end.previous.stopped_at, end
        assert end.context.activity.status is ActivityStatus.NEARLY_DONE
    finally:
        store.close()


def test_a_second_project_picked_up_after_days_and_a_different_one_beside_it(tmp_path):
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi"))
    now = [1_800_000_000_000]
    model = Activities(store, FastEmbedEmbedder(cache_dir=CACHE), LlmReader(complete), lambda: now[0])
    try:
        first = model.mention("Today I began writing my visa application; the cover letter and the bank records are next.")
        now[0] += DAY
        other = model.mention("Separately, I started training for a 10k run.")
        now[0] += 5 * DAY
        back = model.mention("Picked up the visa application again. The cover letter is written, bank records still to get.")
        assert (first.kind, other.kind, back.kind) == ("new", "new", "continued"), (first, other, back)
        assert back.previous.activity.activity_id == first.context.activity.activity_id
        assert any("cover" in item.lower() for item in back.context.done), back.context
        assert any("bank" in item.lower() for item in back.context.remaining), back.context
        assert not any("cover" in item.lower() for item in back.context.remaining), back.context
        assert back.context.activity.status is ActivityStatus.IN_PROGRESS
    finally:
        store.close()


@pytest.mark.parametrize("first,second", [
    ("I started the kitchen renovation, tiles first.", "Starting on the bathroom renovation, tiles first."),
    ("I'm writing unit tests for the parser.", "I'm writing unit tests for the scheduler."),
    ("Working on the slide deck for the pitch.", "Working on the slide deck for the lecture."),
])
def test_work_that_only_sounds_alike_is_not_joined(tmp_path, first, second):
    store = SqliteMemoryStore.open(tmp_path, Namespace("shashi"))
    model = Activities(store, FastEmbedEmbedder(cache_dir=CACHE), LlmReader(complete), lambda: 1_800_000_000_000)
    try:
        model.mention(first)
        assert model.mention(second).kind != "continued"
    finally:
        store.close()


@pytest.mark.parametrize("message", [
    "I've finished the importer.",
    "The importer is completely done.",
    "Wrapped up the importer, all of it.",
    "Shipped the importer today, nothing left to do on it.",
])
def test_however_it_is_said_finishing_never_completes_an_activity_by_itself(tmp_path, message):
    store = SqliteMemoryStore.open(tmp_path / "data", Namespace("shashi"))
    ledger = ConsentLedger(tmp_path / "consent.db")
    model = Activities(store, FastEmbedEmbedder(cache_dir=CACHE), LlmReader(complete))
    progress = ProgressCheck(store, model, ledger, "shashi")
    try:
        model.mention("I started building the importer.")
        outcome = model.mention(message)
        assert outcome.kind == "continued", outcome
        report = progress.follow_up(outcome)
        assert report is not None and report.verdict == "gap" and report.question, outcome
        assert model.get(outcome.context.activity.activity_id).status is ActivityStatus.COMPLETION_CLAIMED
    finally:
        ledger.close()
        store.close()
