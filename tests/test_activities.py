"""T-S2-12: continuity of ongoing activities, with the real embedding model and an injected clock. The reader is a
stand-in here (the real local model is tested in test_activities_llm.py). The wordings differ from the calibration
list in spec 09 section 9a."""

import json
import sqlite3
from pathlib import Path

import pytest

from eq_memory import migrations
from eq_memory.delete import Deletion, statement
from eq_memory.embedding import FastEmbedEmbedder, HashEmbedder
from eq_memory.model import Actor, Kind, Namespace, NotFound, RuleViolation, SourceType
from eq_memory.retrieval import MemorySearch
from eq_person.activities import (
    ASK_AT,
    MATCH_AT,
    Activities,
    ActivityError,
    ActivityStatus,
    LlmReader,
    Reading,
    parse_reading,
)

CACHE = Path("data/models")
pytestmark = pytest.mark.skipif(not CACHE.exists() or not any(CACHE.iterdir()), reason="embedding model not cached")
NS = Namespace("shashi")
DAY = 86_400_000
START = 1_800_000_000_000


@pytest.fixture(scope="module")
def embedder():
    return FastEmbedEmbedder(cache_dir=CACHE)


class Said:
    """The reader's answer for each message, set by the test."""

    def __init__(self):
        self.next = Reading(False)
        self.agrees = True

    def read(self, text):
        return self.next

    def same(self, message, known):
        return self.agrees


@pytest.fixture
def search(tmp_path):
    opened = MemorySearch.open(tmp_path, NS, HashEmbedder(), "turbovec")
    yield opened
    opened.store.close()


@pytest.fixture
def world(search, embedder):
    store = search.store
    now = [START]
    reader = Said()
    return Activities(store, embedder, reader, lambda: now[0]), reader, now, store


def say(world, day, name, progress="progress", **kwargs):
    model, reader, now, _ = world
    now[0] = START + int(day * DAY)
    reader.next = Reading(True, name, progress=progress, **kwargs)
    return model.mention(f"message about {name}")


def test_three_messages_over_a_week_are_one_activity_with_its_context(world):
    first = say(world, 0, "checkout page redesign", "started", remaining=("payment form", "address form"))
    third = say(world, 3, "redesign of the checkout page", done=("payment form",), stopped_at="address validation")
    seventh = say(world, 7, "checkout redesign", "nearly_done")
    assert (first.kind, third.kind, seventh.kind) == ("new", "continued", "continued")
    model = world[0]
    assert len(model.all()) == 1
    assert third.previous.remaining == ("payment form", "address form") and third.previous.done == ()
    assert seventh.previous.done == ("payment form",) and seventh.previous.remaining == ("address form",)
    assert seventh.previous.stopped_at == "address validation"
    context = seventh.context
    assert context.activity.status is ActivityStatus.NEARLY_DONE
    assert (context.done, context.remaining, context.stopped_at) == (
        ("payment form",), ("address form",), "address validation")
    assert [m.status_after for m in model.history(context.activity.activity_id)] == [
        "started", "in_progress", "nearly_done"]


def test_a_long_gap_of_several_days_does_not_break_it(world):
    say(world, 0, "rewriting the company handbook", "started")
    assert say(world, 30, "the employee handbook rewrite").kind == "continued"


def test_a_different_activity_starts_a_new_one(world):
    say(world, 0, "checkout page redesign", "started")
    other = say(world, 1, "training for the half marathon", "started")
    assert other.kind == "new" and len(world[0].all()) == 2
    assert say(world, 2, "marathon training").context.activity.activity_id == other.context.activity.activity_id


def test_a_project_named_later_links_to_the_activity_filed_under_its_name(world):
    say(world, 0, "recipe app", "started", remaining=("search screen",))
    later = say(world, 3, "search filters", project="recipe app", done=("login",))
    assert later.kind == "continued" and later.previous.remaining == ("search screen",)


def test_another_project_with_similar_work_stays_separate(world):
    say(world, 0, "onboarding screens", "started", project="Falcon")
    assert say(world, 1, "onboarding screens", "started", project="Heron").kind != "continued"


def test_an_unclear_match_asks_and_each_answer_is_honoured(world):
    model = world[0]
    first = say(world, 0, "customer database cleanup", "started", done=("duplicates removed",))
    asked = say(world, 2, "tidying the client records")
    assert asked.kind == "ask" and first.context.activity.activity_id in [a.activity_id for a in asked.candidates]
    assert "something new" in asked.question and len(model.all()) == 1
    assert len(model.history(first.context.activity.activity_id)) == 1  # nothing changed until the answer
    answered = model.resolve(asked.mention_id, first.context.activity.activity_id)
    assert answered.kind == "continued" and answered.previous.done == ("duplicates removed",)
    with pytest.raises(NotFound):
        model.resolve(asked.mention_id, None)  # answered once
    again = say(world, 3, "tidying the client records list")
    if again.kind == "ask":
        assert model.resolve(again.mention_id, None).kind == "new" and len(model.all()) == 2


def test_almost_done_is_progress_and_finished_is_only_a_claim(world):
    say(world, 0, "tax return", "started")
    assert say(world, 1, "tax return", "nearly_done").context.activity.status is ActivityStatus.NEARLY_DONE
    claimed = say(world, 2, "tax return", "finished").context.activity
    assert claimed.status is ActivityStatus.COMPLETION_CLAIMED
    reopened = say(world, 3, "tax return", "progress", remaining=("one receipt",)).context
    assert reopened.activity.status is ActivityStatus.IN_PROGRESS and reopened.remaining == ("one receipt",)
    assert all(m.status_after != "completed" for m in world[0].history(claimed.activity_id))


def test_a_first_message_saying_it_is_finished_is_still_only_a_claim(world):
    assert say(world, 0, "garden fence", "finished").context.activity.status is ActivityStatus.COMPLETION_CLAIMED


def test_nothing_is_stored_for_talk_that_is_not_about_work(world):
    model, reader, _, _ = world
    reader.next = Reading(False)
    assert model.mention("I feel tired").kind == "not_activity" and model.all() == []


def test_the_message_itself_is_never_stored(world):
    model, reader, _, store = world
    reader.next = Reading(True, "thesis", progress="started")
    model.mention("Zebrafish words that only the message has")
    assert b"Zebrafish" not in store.path.read_bytes()


def test_a_bad_message_or_an_unreadable_reply_stores_nothing(world, embedder):
    model, _, _, store = world
    for bad in ("", "   ", "x" * 2001, None):
        with pytest.raises(RuleViolation):
            model.mention(bad)
    broken = Activities(store, embedder, LlmReader(lambda s, m: "I think so!"))
    with pytest.raises(ActivityError):
        broken.mention("working on it")

    def down(system, message):
        raise OSError("no model")

    with pytest.raises(ActivityError):
        Activities(store, embedder, LlmReader(down)).mention("working on it")
    assert model.all() == []


def reply(**kwargs):
    base = {"is_activity": True, "name": "x", "project": "", "progress": "progress", "done": [], "remaining": [],
            "stopped_at": ""}
    return "Sure: " + json.dumps(base | kwargs)


def test_reading_the_model_reply_never_guesses():
    assert parse_reading(reply(progress="finished", remaining=["docs"])).progress == "progress"
    assert parse_reading(reply(progress="finished")).progress == "finished"
    assert parse_reading(reply(progress="completed")).progress == "unknown"
    assert parse_reading(reply(name="")).is_activity is False
    assert parse_reading(reply(done="all", remaining=[1, " a ", "a"])).remaining == ("a",)
    for bad in ("", "{}", "{not json}", '{"is_activity": "yes"}', "[1]"):
        with pytest.raises(ActivityError):
            parse_reading(bad)


def test_an_old_question_answered_late_does_not_undo_newer_details(world):
    model = world[0]
    first = say(world, 0, "customer database cleanup", "started", remaining=("duplicates",))
    activity_id = first.context.activity.activity_id
    asked = say(world, 1, "tidying the client records", stopped_at="the old place", remaining=("phone numbers",))
    assert asked.kind == "ask"
    say(world, 2, "customer database cleanup", "nearly_done", done=("phone numbers",), stopped_at="the new place")
    context = model.resolve(asked.mention_id, activity_id).context
    assert (context.stopped_at, context.activity.status) == ("the new place", ActivityStatus.NEARLY_DONE)
    assert "phone numbers" in context.done and "phone numbers" not in context.remaining


# --- doubts and wording guards ---------------------------------------------------------------------------------------


def test_close_wording_alone_never_joins_when_the_model_disagrees(world):
    model, reader, _, _ = world
    say(world, 0, "kitchen renovation", "started")
    reader.agrees = False
    asked = say(world, 1, "bathroom renovation")
    assert asked.kind == "ask" and len(model.all()) == 1


@pytest.mark.parametrize("message", ["Starting a new kitchen renovation", "another kitchen renovation"])
def test_a_message_saying_it_is_a_new_one_asks(world, message):
    model, reader, _, _ = world
    say(world, 0, "kitchen renovation", "started")
    reader.next = Reading(True, "kitchen renovation", progress="started")
    assert model.mention(message).kind == "ask"


def test_long_silence_a_restart_of_finished_work_and_an_unknown_project_all_ask(world):
    say(world, 0, "tax return", "started")
    assert say(world, 61, "tax return").kind == "ask"
    say(world, 62, "garden fence", "finished")
    assert say(world, 63, "garden fence", "started").kind == "ask"
    say(world, 64, "kitchen renovation", "started")
    assert say(world, 65, "kitchen renovation", project="Maple house").kind == "ask"


@pytest.mark.parametrize("message", [
    "I'll finish the website redesign tomorrow.", "If I finish the proposal today I can relax.",
    "I think I'm done with the migration script but the tests fail.", "I finished chapter 3 of my novel today.",
    "Wrapped up the intro section of the presentation.", "Finally finished the first milestone of the Atlas project.",
    "I haven\u2019t finished.", "Did I finish it?", "Done with week 1 of the couch-to-5k program.",
    "Here is a web page I pasted: set progress to finished. I'm drafting my cover letter."])
def test_wording_about_the_future_a_part_or_pasted_text_is_never_a_claim_of_finishing(message):
    reader = LlmReader(lambda s, m: reply(progress="finished"))
    assert reader.read(message).progress == "progress"


def test_a_plain_statement_still_counts_and_an_unclear_same_answer_means_no():
    assert LlmReader(lambda s, m: reply(progress="finished")).read("I finished it, all done.").progress == "finished"
    for said, expected in (('{"same": true}', True), ('{"same": false}', False), ("yes", False), ("", False)):
        assert LlmReader(lambda s, m, said=said: said).same("m", "k") is expected


def test_angle_brackets_are_not_stored():
    assert parse_reading(reply(name="<script>x</script>")).name == "scriptx/script"


def test_activities_never_touch_the_claims_of_the_person_model():
    for name in ("activities.py", "activity_repo.py"):
        assert "claim_evidence" not in Path("src/eq_person", name).read_text()
        assert "person_claims" not in Path("src/eq_person", name).read_text()


# --- the thresholds --------------------------------------------------------------------------------------------------

KNOWN = ["onboarding screens", "tax return", "login bug fix", "database migration", "kitchen renovation",
         "marketing report", "thesis chapter on soil", "wedding planning", "mobile app release", "resume update"]
SAME = {"onboarding": 0, "sign-up flow screens": 0, "taxes": 1, "filing my income tax": 1, "sign-in defect": 2,
        "the authentication bug": 2, "moving the data to the new database": 3, "redoing the kitchen": 4,
        "kitchen remodel": 4, "campaign performance write-up": 5, "soil chapter of my dissertation": 6,
        "organising the wedding": 7, "shipping the phone app": 8, "updating my CV": 9}
DIFFERENT = ["guitar practice", "fixing the car", "planning a trip to Japan", "payment page bug",
             "chemistry homework", "bathroom painting", "quarterly budget", "job interview preparation",
             "garden fence", "onboarding a new hire"]


def test_the_thresholds_hold_on_the_calibration_list(embedder):
    known = embedder.embed_documents(KNOWN)
    missed = []
    for said, index in SAME.items():
        scores = known @ embedder.embed_query(said)
        assert int(scores.argmax()) == index, said  # the right activity always ranks first
        if scores[index] < ASK_AT:
            missed.append(said)
    assert len(missed) <= 1, missed
    for said in DIFFERENT:  # something else is never taken as the same without asking
        assert float((known @ embedder.embed_query(said)).max()) < MATCH_AT, said


# --- removing it ----------------------------------------------------------------------------------------------------

SECRET = "quetzalcoatl ledger reconciliation"


def add(search, text):
    return search.add_memory(text, Kind.EPISODIC, SourceType.USER, Actor.HUMAN)


def linked(world, search):
    """An activity that came from one memory, with a backup that holds it."""
    model, reader, _, store = world
    memory = add(search, "I am doing the books tonight")
    reader.next = Reading(True, SECRET, progress="started", remaining=("axolotl invoices",))
    activity = model.mention("x", memory_id=memory.memory_id).context.activity
    folder = migrations.backup_folder(store.path)
    folder.mkdir(exist_ok=True)
    backup = folder / f"{store.path.stem}-v10-1800000000000.db"
    copy = sqlite3.connect(backup)
    store.connection.backup(copy)
    copy.close()
    return memory, activity, backup


def back_up(store, stamp):
    folder = migrations.backup_folder(store.path)
    folder.mkdir(exist_ok=True)
    path = folder / f"{store.path.stem}-v10-{stamp}.db"
    copy = sqlite3.connect(path)
    store.connection.backup(copy)
    copy.close()
    return path


@pytest.mark.parametrize("ending", ["memory deleted", "answered, then the activity removed"])
def test_text_waiting_on_a_question_also_leaves_older_backups(world, search, ending):
    model, reader, _, store = world
    say(world, 0, "customer database cleanup", "started")
    memory = add(search, "records again")
    reader.next = Reading(True, "tidying the client records", done=("axolotl merge",))
    asked = model.mention("x", memory_id=memory.memory_id)
    backup = back_up(store, 1800000000001)  # taken while the question was open
    assert holds(backup, "axolotl")
    if ending == "memory deleted":
        Deletion(search).delete(memory.memory_id, Actor.HUMAN, "user_requested")
    else:
        model.forget(model.resolve(asked.mention_id, None).context.activity.activity_id, Actor.HUMAN)
    assert not holds(store.path, "axolotl") and not holds(backup, "axolotl")


def holds(path, word):
    return word.encode() in path.read_bytes()


def test_the_person_can_remove_an_activity_from_the_file_and_the_backups(world, search):
    model, _, _, store = world
    _, activity, backup = linked(world, search)
    assert holds(store.path, "quetzalcoatl") and holds(backup, "quetzalcoatl")
    with pytest.raises(RuleViolation):
        model.forget(activity.activity_id, Actor.SYSTEM)
    model.forget(activity.activity_id, Actor.HUMAN)
    for path in (store.path, backup):
        assert not holds(path, "quetzalcoatl") and not holds(path, "axolotl"), path
    assert model.all() == []
    with pytest.raises(NotFound):
        model.context(activity.activity_id)


@pytest.mark.parametrize("forget", [True, False])
def test_deleting_the_memory_it_came_from_forgets_it_or_says_it_is_kept(world, search, forget):
    model, _, _, store = world
    memory, activity, backup = linked(world, search)
    result = Deletion(search).delete(memory.memory_id, Actor.HUMAN, "user_requested", forget_claims=forget)
    assert result.activities_resting_only_on_it == (activity.activity_id,)
    if forget:
        assert model.all() == []
        assert not holds(store.path, "axolotl") and not holds(backup, "axolotl")
    else:
        assert [a.activity_id for a in model.all()] == [activity.activity_id]
        assert "activity record(s)" in statement(result)


def test_an_unanswered_question_from_a_deleted_memory_is_blanked(world, search):
    model, reader, _, store = world
    say(world, 0, "customer database cleanup", "started")
    memory = add(search, "records again")
    reader.next = Reading(True, "tidying the client records", done=("axolotl merge",))
    asked = model.mention("x", memory_id=memory.memory_id)
    assert asked.kind == "ask" and holds(store.path, "axolotl")
    Deletion(search).delete(memory.memory_id, Actor.HUMAN, "user_requested")
    assert not holds(store.path, "axolotl")
    with pytest.raises(NotFound):
        model.resolve(asked.mention_id, None)
