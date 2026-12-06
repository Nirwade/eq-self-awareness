"""T-S1-02: every message of docs/design/02_ARCHITECTURE.md section 2.3, with validation."""

import copy
import dataclasses
import math
import pickle
import re
from pathlib import Path

import pytest

from eq_core import Distribution
from eq_core import messages as m
from eq_memory.model import Kind, SourceType

DESIGN = Path(__file__).resolve().parents[1] / "docs" / "design" / "02_ARCHITECTURE.md"
COMMON = {"id", "source", "timestamp", "evidence", "confidence"}

# One valid example of every message (values follow walkthroughs A to C of the design).
VALID = {
    "UserTurn": {"text": "I'm so stressed", "modality": "text", "conv_id": "c1", "day": 20000},
    "SafetyVerdict": {"allow": True, "flags": (), "required_notice": ""},
    "Observation": {"text": "I'm so stressed", "context": {"topic": "work"},
                        "cues": (m.Cue("stress", "stressed", 0.8, "user_reported", "self", "affirmed"),), "memories": (m.RetrievedItem("mem1", "boss changed scope", "existing_memory", 0.7, {}),)},
    "StateEstimate": {"probs": {"stress": 0.55, "anxiety": 0.1, "unknown": 0.35}, "label": "stress", "band": "medium",
                          "confidence": "medium", "state_source": "user_reported"},
    "CauseHypotheses": {"causes": (m.CauseHypothesis("work", "medium", ("turn1", "mem1")),)},
    "Impact": {"reasoning_risks": ("narrow focus",), "behaviour_risks": (), "is_pattern": False, "note": "passing state"},
    "ResponsePlan": {"tone": "warm", "max_words": 50, "check_in_first": True, "hedge": True, "ask_to_confirm": False,
                         "rules": ("no diagnosis",)},
    "RetrievalRequest": {"query": "boss deadline", "filters": {"kind": "episodic"}, "profile": "default"},
    "RetrievalResult": {"items": (m.RetrievedItem("mem1", "boss changed scope", "existing_memory", 0.7, {"relevance": 0.7}),)},
    "MemoryWrite": {"op": "add", "key": "deadline", "text": "deadline moved", "memory_kind": "episodic",
                        "memory_source": "user", "turn_id": "turn1", "evidence": ("turn1",)},
    "PersonClaimUpdate": {"layer": "current", "key": "state:stress", "value": "stressed", "polarity": 1, "evidence": ("turn1",)},
    "Recommendation": {"action_type": "prioritise", "text": "write the three things due first", "expected_value": 0.6,
                           "reasons": ("worked before",), "uncertainty": "I have not seen how this works for you yet"},
    "OutcomeRecord": {"rec_id": "r1", "taken": "yes", "result": "success", "rating": None, "outcome_source": "user_statement"},
    "LearningSignal": {"rec_id": "r1", "expected": 0.6, "actual": 1.0, "delta": 0.4},
    "GraphUpdate": {"changes": (m.GraphChange("edge", "reinforce", "e1", "recommendation worked"),)},
    "ConsentCheck": {"scope": "store_memory", "action": "write"},
    "ConsentResult": {"allowed": False, "needs_confirm": True},
    "Checkpoint": {"conv_id": "c1", "step": "adjust", "state": {"turn": 3, "open": ["r1"]}},
}


def build(name, **changes):
    return getattr(m, name)(**{"source": "M26", "timestamp": 5, **VALID[name], **changes})


def design_table():
    section = DESIGN.read_text().split("## 2.3 The messages")[1].split("## 2.4")[0]
    rows = [line.split("|")[1:3] for line in section.splitlines() if line.startswith("| `")]
    return [(re.findall(r"`(\w+)`", names), fields) for names, fields in rows]


# ---------------------------------------------------------------- all messages exist with their fields
def test_every_message_in_the_design_exists_and_nothing_else():
    names = [n for group, _ in design_table() for n in group]
    assert len(names) == 18
    assert sorted(names) == sorted(cls.kind for cls in m.MESSAGE_TYPES) == sorted(VALID)


# Design fields carried under another name: the common names `kind` and `source` were already taken.
RENAMED = {("MemoryWrite", "kind"): "memory_kind", ("MemoryWrite", "source"): "memory_source",
           ("StateEstimate", "source"): "state_source", ("OutcomeRecord", "source"): "outcome_source",
           ("CauseHypotheses", "cause"): "causes"}


@pytest.mark.parametrize(("name", "field"), [
    (n, f) for n, fields in [
        ("UserTurn", "text modality conv_id day"), ("SafetyVerdict", "allow flags required_notice"),
        ("Observation", "text context cues memories"), ("StateEstimate", "probs label band source evidence"),
        ("CauseHypotheses", "cause confidence"), ("Impact", "reasoning_risks behaviour_risks is_pattern note"),
        ("ResponsePlan", "tone max_words check_in_first hedge ask_to_confirm rules"),
        ("RetrievalRequest", "query filters profile"), ("RetrievalResult", "items"),
        ("MemoryWrite", "op key text kind source turn_id evidence"), ("PersonClaimUpdate", "layer key value polarity evidence"),
        ("Recommendation", "action_type text expected_value reasons uncertainty"),
        ("OutcomeRecord", "rec_id taken result rating source"), ("LearningSignal", "rec_id expected actual delta"),
        ("GraphUpdate", "changes"), ("ConsentCheck", "scope action"), ("ConsentResult", "allowed needs_confirm"),
        ("Checkpoint", "conv_id step state"),
    ] for f in fields.split()])
def test_every_design_field_is_present(name, field):
    carried = {f.name for f in dataclasses.fields(getattr(m, name))}
    assert RENAMED.get((name, field), field) in carried


@pytest.mark.parametrize("name", sorted(VALID))
def test_a_valid_message_has_the_common_fields_and_is_frozen(name):
    msg = build(name)
    assert COMMON <= {f.name for f in dataclasses.fields(msg)} and msg.kind == name and msg.id
    assert msg.timestamp == 5 and msg.confidence in m.CONFIDENCE and isinstance(msg.evidence, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        msg.source = "other"
    assert copy.deepcopy(msg) == msg and pickle.loads(pickle.dumps(msg)) == msg
    assert dataclasses.replace(msg, timestamp=6).timestamp == 6


def test_ids_are_unique_and_time_and_sender_have_no_default():
    assert build("ConsentCheck").id != build("ConsentCheck").id
    for missing in ("source", "timestamp"):
        kwargs = {"source": "M26", "timestamp": 5, **VALID["ConsentCheck"]}
        del kwargs[missing]
        with pytest.raises(TypeError):
            m.ConsentCheck(**kwargs)


def test_kind_cannot_be_chosen_by_the_sender():
    with pytest.raises(TypeError):
        build("UserTurn", kind="SafetyVerdict")


def test_contents_cannot_be_changed_after_validation():
    state = {"turn": 3, "open": ["r1"]}
    cp = build("Checkpoint", state=state)
    state["turn"] = 99
    state["open"].append("r2")
    assert cp.state["turn"] == 3 and cp.state["open"] == ("r1",)
    with pytest.raises(TypeError):
        cp.state["turn"] = 4
    est = build("StateEstimate")
    for attempt in (lambda: est.probs.update(stress=1), lambda: est.probs.pop("stress"), lambda: est.probs.clear()):
        with pytest.raises(TypeError):
            attempt()
    flags = ["a"]
    verdict = build("SafetyVerdict", flags=flags)
    flags.append("b")
    assert verdict.flags == ("a",)


# ---------------------------------------------------------------- invalid messages are rejected, clearly
@pytest.mark.parametrize("name", sorted(VALID))
@pytest.mark.parametrize(("field", "bad"), [
    ("source", ""), ("source", "   "), ("source", None), ("id", ""), ("timestamp", -1), ("timestamp", 1.5),
    ("timestamp", True), ("timestamp", None), ("confidence", "certain"), ("confidence", 0.9), ("evidence", "turn1"),
    ("evidence", ("",)), ("evidence", (1,)),
])
def test_bad_common_fields_are_rejected_by_every_message(name, field, bad):
    with pytest.raises(m.MessageError, match=f"{name}.{field}"):
        build(name, **{field: bad})


BAD = [
    ("UserTurn", "text", ""), ("UserTurn", "modality", "smell"), ("UserTurn", "conv_id", ""), ("UserTurn", "day", -1),
    ("UserTurn", "day", "today"), ("SafetyVerdict", "allow", 1), ("SafetyVerdict", "allow", "yes"),
    ("SafetyVerdict", "flags", "crisis"), ("SafetyVerdict", "required_notice", None),
    ("Observation", "text", ""), ("Observation", "context", {"topic": 3}), ("Observation", "cues", ("stressed",)),
    ("Observation", "memories", (None,)), ("Observation", "memories", ("mem1",)),
    ("StateEstimate", "probs", {}), ("StateEstimate", "probs", {"stress": 1.0}),
    ("StateEstimate", "probs", {"stress": 0.9, "unknown": 0.35}), ("StateEstimate", "probs", {"stress": math.nan, "unknown": 1.0}),
    ("StateEstimate", "probs", {"stress": 1.5, "unknown": -0.5}), ("StateEstimate", "label", "joy"),
    ("StateEstimate", "band", "high"), ("StateEstimate", "confidence", "high"), ("StateEstimate", "state_source", "guess"),
    ("CauseHypotheses", "causes", ({"cause": "work"},)), ("Impact", "is_pattern", 0), ("Impact", "reasoning_risks", "x"),
    ("ResponsePlan", "tone", ""), ("ResponsePlan", "max_words", 0), ("ResponsePlan", "max_words", True),
    ("ResponsePlan", "hedge", None), ("RetrievalRequest", "query", " "), ("RetrievalRequest", "filters", {"k": object()}),
    ("RetrievalRequest", "profile", ""), ("RetrievalResult", "items", ("mem1",)),
    ("MemoryWrite", "op", "upsert"), ("MemoryWrite", "key", ""), ("MemoryWrite", "text", ""),
    ("MemoryWrite", "memory_kind", "dream"), ("MemoryWrite", "memory_source", "rumour"),
    ("PersonClaimUpdate", "layer", "forever"), ("PersonClaimUpdate", "polarity", 0), ("PersonClaimUpdate", "polarity", True),
    ("PersonClaimUpdate", "evidence", ()), ("PersonClaimUpdate", "key", ""), ("PersonClaimUpdate", "value", ""),
    ("Recommendation", "action_type", ""), ("Recommendation", "expected_value", 1.2),
    ("Recommendation", "expected_value", math.inf), ("Recommendation", "expected_value", "high"),
    ("Recommendation", "uncertainty", " "), ("OutcomeRecord", "rec_id", ""), ("OutcomeRecord", "taken", "maybe"),
    ("OutcomeRecord", "result", "great"), ("OutcomeRecord", "rating", 0), ("OutcomeRecord", "rating", 6),
    ("OutcomeRecord", "rating", 4.5), ("OutcomeRecord", "outcome_source", ""),
    ("LearningSignal", "expected", -0.1), ("LearningSignal", "actual", 2.0), ("LearningSignal", "delta", -0.4),
    ("LearningSignal", "delta", math.nan), ("GraphUpdate", "changes", ()), ("GraphUpdate", "changes", ("e1",)),
    ("ConsentCheck", "scope", ""), ("ConsentCheck", "action", ""), ("ConsentResult", "allowed", "no"),
    ("ConsentResult", "needs_confirm", None), ("Checkpoint", "step", ""), ("Checkpoint", "state", ["a"]),
    ("Checkpoint", "state", {"x": object()}), ("Checkpoint", "state", {1: "a"}), ("Checkpoint", "state", {"x": math.nan}),
]


@pytest.mark.parametrize(("name", "field", "bad"), BAD)
def test_bad_fields_are_rejected_with_the_message_and_field_named(name, field, bad):
    with pytest.raises(m.MessageError, match=rf"^{name}\.{field}"):
        build(name, **{field: bad})


@pytest.mark.parametrize(("make", "where"), [
    (lambda: m.Cue("stress", "stressed", 1.6, "user_reported", "self", "affirmed"), "Cue.strength"),
    (lambda: m.Cue("", "stressed", 0.4, "user_reported", "self", "affirmed"), "Cue.state"),
    (lambda: m.Cue("stress", "stressed", 0.4, "overheard", "self", "affirmed"), "Cue.source"),
    (lambda: m.CauseHypothesis("work", "certain", ("t1",)), "CauseHypothesis.confidence"),
    (lambda: m.RetrievedItem("m1", "x", "remembered", 0.5, {}), "RetrievedItem.origin"),
    (lambda: m.RetrievedItem("m1", "x", "existing_memory", math.nan, {}), "RetrievedItem.score"),
    (lambda: m.RetrievedItem("m1", "x", "existing_memory", 0.5, {"r": "high"}), "RetrievedItem.breakdown"),
    (lambda: m.GraphChange("graph", "create", "n1", "why"), "GraphChange.target"),
    (lambda: m.GraphChange("node", "rename", "n1", "why"), "GraphChange.change"),
    (lambda: m.GraphChange("node", "create", "n1", ""), "GraphChange.reason"),
])
def test_bad_parts_are_rejected_too(make, where):
    with pytest.raises(m.MessageError, match=where):
        make()


def test_an_error_message_says_what_was_expected_without_repeating_private_text():
    secret = "my locker code is 4417"
    with pytest.raises(m.MessageError) as err:
        build("UserTurn", modality=secret)
    assert "text" in str(err.value) and "4417" not in str(err.value)


# ---------------------------------------------------------------- rules the design states
def test_existing_memory_newly_stored_and_newly_retrieved_are_told_apart():  # R-P26-16
    with pytest.raises(TypeError):
        m.RetrievedItem("m1", "x")  # the origin has no default
    items = (m.RetrievedItem("m1", "a", "existing_memory", 0.5, {}),
             m.RetrievedItem("m2", "b", "newly_stored", 0.5, {}, written_by="w1"),
             m.RetrievedItem("d1", "c", "newly_retrieved", 0.4, {}))
    assert [i.origin for i in build("RetrievalResult", items=items).items] == [
        "existing_memory", "newly_stored", "newly_retrieved"]
    assert build("RetrievalResult", items=()).items == ()
    assert m.ORIGINS == ("existing_memory", "newly_stored", "newly_retrieved")


def test_a_newly_stored_item_names_the_write_that_stored_it_and_others_do_not():
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        m.RetrievedItem("m1", "x", "newly_stored", 0.5, {})
    for origin in ("existing_memory", "newly_retrieved"):
        with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
            m.RetrievedItem("m1", "x", origin, 0.5, {}, written_by="w1")
    assert m.RetrievedItem("m1", "x", "existing_memory", 0.5, {}).written_by == ""


def test_the_old_ambiguous_origin_is_gone():
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.origin"):
        m.RetrievedItem("m1", "x", "stored", 0.5, {})


def test_a_delete_carries_no_text_so_forgotten_content_cannot_travel():
    assert build("MemoryWrite", op="delete", text="").op == "delete"
    with pytest.raises(m.MessageError, match="MemoryWrite.text"):
        build("MemoryWrite", op="delete", text="locker code 4417")


def test_unknown_stays_unknown():
    est = build("StateEstimate", probs={"unknown": 1.0}, label="unknown", band="unknown", confidence="unknown",
                state_source="none")
    assert est.label == "unknown"
    assert build("OutcomeRecord", taken="unknown", result="unknown", rating=None).rating is None
    assert build("UserTurn").confidence == "unknown"


def test_memory_values_match_the_memory_store():
    assert m.MEMORY_KINDS == {k.value for k in Kind} and m.MEMORY_SOURCES == {s.value for s in SourceType}


@pytest.mark.parametrize("name", sorted(VALID))
def test_a_message_can_be_kept_in_a_set(name):
    msg = build(name, id="fixed")
    assert len({msg, copy.deepcopy(msg)}) == 1


# ---------------------------------------------------------------- findings of the independent review (EV-000344)
def estimate(probs, label, band, source="ai_inferred", **kw):
    return build("StateEstimate", probs=probs, label=label, band=band, confidence=band, state_source=source, **kw)


@pytest.mark.parametrize(("probs", "label", "band", "source", "where"), [
    ({"stress": 0.1, "joy": 0.6, "unknown": 0.3}, "stress", "low", "ai_inferred", "label"),
    ({"stress": 0.99, "unknown": 0.01}, "unknown", "unknown", "none", "label"),
    ({"stress": 0.0, "unknown": 1.0}, "stress", "unknown", "ai_inferred", "label"),
    ({"stress": 0.3, "anxiety": 0.3, "unknown": 0.4}, "stress", "unknown", "ai_inferred", "label"),
    ({"  ": 0.6, "unknown": 0.4}, "  ", "medium", "ai_inferred", "probs"),
    ({"stress": 0.6, "unknown": 0.4}, "stress", "medium", "none", "state_source"),
    ({"unknown": 1.0}, "unknown", "unknown", "ai_inferred", "state_source"),
    ({"stress": 0.6, "unknown": 0.400001}, "stress", "medium", "ai_inferred", "probs"),
])
def test_s1_the_label_is_the_leading_state(probs, label, band, source, where):
    with pytest.raises(m.MessageError, match=rf"StateEstimate\.{where}"):
        estimate(probs, label, band, source)


def test_s1_ties_go_to_the_alphabetically_first_state():
    assert estimate({"anger": 0.35, "stress": 0.35, "unknown": 0.3}, "anger", "low", mixed=True).label == "anger"


@pytest.mark.parametrize(("scores", "label", "band", "mixed"), [
    ({"stress": 3.0, "anxiety": 2.8}, "stress", "low", True),      # medium, lowered
    ({"stress": 1.0, "anxiety": 0.9}, "stress", "low", True),      # low stays low (D-085, Option 1)
    ({"stress": 2.0, "anxiety": 0.5}, "stress", "medium", False),  # spec 09 section 1 example
    ({"stress": 0.7}, "stress", "medium", False),                  # unknown being close does not make it mixed
])
def test_s2_a_mixed_state_has_its_band_lowered(scores, label, band, mixed):
    probs = Distribution.from_scores(scores).probs
    assert estimate(probs, label, band, mixed=mixed).mixed is mixed
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):
        estimate(probs, label, band, mixed=not mixed)


@pytest.mark.parametrize("note", ["other_person_only", "negated_only"])
def test_s2_an_unknown_state_can_say_why(note):
    assert estimate({"unknown": 1.0}, "unknown", "unknown", "none", note=note).note == note
    with pytest.raises(m.MessageError, match=r"StateEstimate\.note"):
        estimate({"stress": 0.6, "unknown": 0.4}, "stress", "medium", note=note)


def cue(**changes):
    return m.Cue(**{"state": "sadness", "word": "sad", "strength": 0.7, "source": "ai_inferred", "experiencer": "self",
                    "status": "affirmed", **changes})


def test_s3_a_cue_says_whose_feeling_it_is_and_whether_it_was_negated():
    assert cue(experiencer="other", status="negated").experiencer == "other"
    assert cue(source="user_reported", strength=1.365).strength == 1.365  # spec 09 section 2 example
    for missing in ("experiencer", "status"):
        with pytest.raises(TypeError):
            m.Cue(**{k: v for k, v in dataclasses.asdict(cue()).items() if k != missing})
    for changes, where in [({"experiencer": "boss"}, "experiencer"), ({"status": "maybe"}, "status"),
                           ({"source": "user_reported", "experiencer": "other"}, "source")]:
        with pytest.raises(m.MessageError, match=rf"Cue\.{where}"):
            cue(**changes)


def test_s3_a_failed_extraction_is_flagged_and_carries_no_cues():
    assert build("Observation", cues=(), extraction_error=True).extraction_error
    with pytest.raises(m.MessageError, match=r"Observation\.cues"):
        build("Observation", extraction_error=True)


def test_s4_cause_rules():
    ok = m.CauseHypothesis("work", "low", ("t1",), user_stated=True)
    assert ok.user_stated and not m.CauseHypothesis("work", "low", ("t1",)).user_stated
    for bad, where in [(("work", "high", ("t1",)), "confidence"), (("work", "unknown", ("t1",)), "confidence"),
                       (("work", "low", ()), "evidence")]:
        with pytest.raises(m.MessageError, match=rf"CauseHypothesis\.{where}"):
            m.CauseHypothesis(*bad)
    assert len(build("CauseHypotheses", causes=(ok,) * 3).causes) == 3 and build("CauseHypotheses", causes=()).causes == ()
    with pytest.raises(m.MessageError, match=r"CauseHypotheses\.causes"):
        build("CauseHypotheses", causes=(ok,) * 4)
    with pytest.raises(m.MessageError, match=r"CauseHypotheses\.confidence"):
        build("CauseHypotheses", confidence="high")


@pytest.mark.parametrize("sentence", ["I haven't seen how this works for you yet",
                                      "this is something to try, not something I know works"])
def test_s5_a_recommendation_carries_its_uncertainty_sentence(sentence):
    assert build("Recommendation", uncertainty=sentence, confidence="low").uncertainty == sentence


SECRET = "locker4417"
EVERY_FIELD = [(name, f.name) for name in sorted(VALID) for f in dataclasses.fields(getattr(m, name))]


@pytest.mark.parametrize(("name", "field"), EVERY_FIELD)
@pytest.mark.parametrize("value", [[SECRET, 7], {SECRET: object()}, {SECRET: 7.0, "unknown": 0.0}, {SECRET: 1.0}])
def test_no_error_ever_repeats_what_was_sent(name, field, value):
    try:
        build(name, **{field: value})
    except (m.MessageError, TypeError) as exc:
        assert SECRET not in str(exc)


def test_a_label_error_names_no_states():
    with pytest.raises(m.MessageError) as err:
        estimate({SECRET: 0.6, "unknown": 0.4}, "joy", "medium")
    assert SECRET not in str(err.value)


def test_a_checked_mapping_cannot_be_filled_again():
    est = build("StateEstimate")
    with pytest.raises(TypeError):
        est.probs.__init__({"stress": 99})
    assert est.probs["stress"] == 0.55


class Shifting(list):
    """Answers with good values the first time it is read and bad ones after."""

    reads = 0

    def __iter__(self):
        self.reads += 1
        return iter(["fine"] if self.reads == 1 else [7])


class ShiftingMap(dict):
    reads = 0

    def items(self):
        self.reads += 1
        return {"topic": "work"}.items() if self.reads == 1 else {"topic": 7}.items()


def test_what_is_stored_is_what_was_checked():
    assert build("SafetyVerdict", flags=Shifting()).flags == ("fine",)
    stored = build("Observation", context=ShiftingMap(topic="work")).context
    assert all(isinstance(v, str) for v in stored.values())


class Broken(dict):
    def keys(self):
        raise RuntimeError(SECRET)

    items = __iter__ = keys


def test_a_failing_container_is_reported_as_a_bad_message():
    with pytest.raises(m.MessageError) as err:
        build("Checkpoint", state=Broken(a=1))
    assert SECRET not in str(err.value)


def test_a_part_that_skips_the_checks_is_refused():
    class Loose(m.Cue):
        def __post_init__(self):
            pass

    with pytest.raises(m.MessageError, match=r"Observation\.cues"):
        build("Observation", cues=(Loose("x", "y", 99, "z", "q", "r"),))


def test_a_safety_notice_is_empty_or_says_something():
    with pytest.raises(m.MessageError, match=r"SafetyVerdict\.required_notice"):
        build("SafetyVerdict", required_notice="   ")


# ---------------------------------------------------------------- private content never reaches a log
PRIVATE = "my locker code is 4417 and I am scared of Mia"


def private_messages():
    """Every message, built with the private text in every free-text field it has."""
    cue = m.Cue("stress", PRIVATE, 0.8, "user_reported", "self", "affirmed")
    cause = m.CauseHypothesis(PRIVATE, "medium", ("t1",))
    item = m.RetrievedItem("m1", PRIVATE, "existing_memory", 0.5, {PRIVATE: 0.5})
    change = m.GraphChange("edge", "reinforce", "e1", PRIVATE)
    texts = {
        "UserTurn": {"text": PRIVATE}, "SafetyVerdict": {"flags": (PRIVATE,), "required_notice": PRIVATE},
        "Observation": {"text": PRIVATE, "context": {"topic": PRIVATE}, "cues": (cue,), "memories": (item,)},
        "StateEstimate": {"probs": {PRIVATE: 0.5, "stress": 0.2, "unknown": 0.3}, "label": PRIVATE, "note": "",
                          "confidence": "low", "band": "low", "state_source": "user_reported"},
        "CauseHypotheses": {"causes": (cause,)},
        "Impact": {"reasoning_risks": (PRIVATE,), "behaviour_risks": (PRIVATE,), "note": PRIVATE},
        "ResponsePlan": {"rules": (PRIVATE,)}, "RetrievalRequest": {"query": PRIVATE, "filters": {"q": PRIVATE}},
        "RetrievalResult": {"items": (item,)}, "MemoryWrite": {"text": PRIVATE, "key": PRIVATE},
        "PersonClaimUpdate": {"value": PRIVATE, "key": PRIVATE},
        "Recommendation": {"text": PRIVATE, "reasons": (PRIVATE,), "uncertainty": PRIVATE},
        "OutcomeRecord": {}, "LearningSignal": {}, "GraphUpdate": {"changes": (change,)},
        "ConsentCheck": {}, "ConsentResult": {}, "Checkpoint": {"state": {"note": PRIVATE}},
    }
    out = []
    for name in VALID:
        try:
            out.append(build(name, **texts[name]))
        except m.MessageError:  # a message whose rules do not allow this text (for example a label): use the plain one
            out.append(build(name))
    return out, [cue, cause, item, change]


def test_the_private_text_really_is_in_the_messages_being_checked():
    messages, _ = private_messages()
    held = [x for x in messages if PRIVATE in repr(dataclasses.asdict(x))]
    assert len(held) >= 12  # the canary is in most messages, so the log test below proves something


def test_no_message_or_part_prints_its_content_in_any_way_a_logger_would():
    messages, parts = private_messages()
    for item in (*messages, *parts):
        for shown in (repr(item), str(item), f"{item}", f"{item!r}", format(item),
                      repr([item]), repr({"x": item}), repr((item,))):
            assert "4417" not in shown and "Mia" not in shown and "locker" not in shown, type(item).__name__


def test_a_logged_message_says_which_message_it_was_and_nothing_private():
    msg = build("UserTurn", text=PRIVATE, id="u1")
    assert repr(msg) == "UserTurn(id='u1', source='M26')"
    assert repr(m.Cue("stress", PRIVATE, 0.5, "user_reported", "self", "affirmed")) == "Cue(<content hidden>)"


def test_a_logging_call_with_a_message_leaves_no_private_text_in_the_log(caplog):
    import logging
    messages, parts = private_messages()
    with caplog.at_level(logging.DEBUG):
        for item in (*messages, *parts):
            logging.getLogger("t").info("got %s", item)
            logging.getLogger("t").debug("got %r and %s", item, [item])
    assert caplog.records and "4417" not in caplog.text and "Mia" not in caplog.text


def test_the_content_of_a_frozen_mapping_is_not_printed_either():
    shown = repr(build("Checkpoint", state={"note": PRIVATE}).state)
    assert "4417" not in shown and "locker" not in shown


def test_errors_never_repeat_private_text_for_any_bad_field():
    for name, values in VALID.items():
        for field_name in values:
            with pytest.raises(m.MessageError) as err:
                build(name, **{field_name: object()})
            assert "object at" not in str(err.value)


def test_the_web_server_and_other_product_code_do_not_log_message_text():
    root = Path(__file__).resolve().parents[1] / "src"
    risky = re.compile(r"(logging\.|logger\.|print\()[^\n]*(\.text|\.query|\.state\b|\.value)")
    hits = [f"{p.relative_to(root)}:{i}" for p in root.rglob("*.py") for i, line in enumerate(p.read_text().splitlines(), 1)
            if risky.search(line)]
    assert hits == [], hits


# ---------------------------------------------------------------- the mixed-feelings reading is written in the spec
SPEC09 = Path(__file__).resolve().parents[1] / "docs" / "design" / "09_ALGORITHM_SPECS.md"


def mixed_estimate(probs, label, band, mixed):
    return build("StateEstimate", probs=probs, label=label, band=band, confidence=band, mixed=mixed,
                 state_source="ai_inferred")


def test_the_spec_states_the_agreed_mixed_reading_and_the_code_follows_each_example():
    text = SPEC09.read_text()
    assert "Agreed reading (T-S1-02)" in text and "low stays `low`" in text and "two leading **known** states" in text
    # the three examples written in the spec
    assert mixed_estimate({"stress": 0.45, "anxiety": 0.40, "unknown": 0.15}, "stress", "low", True).mixed  # medium, lowered
    assert not mixed_estimate({"stress": 0.55, "anxiety": 0.10, "unknown": 0.35}, "stress", "medium", False).mixed
    assert mixed_estimate({"stress": 0.38, "anxiety": 0.30, "unknown": 0.32}, "stress", "low", True).mixed
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):  # a wrong flag is rejected, not corrected
        mixed_estimate({"stress": 0.45, "anxiety": 0.40, "unknown": 0.15}, "stress", "medium", False)
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):
        mixed_estimate({"stress": 0.55, "anxiety": 0.10, "unknown": 0.35}, "stress", "medium", True)


def test_a_large_unknown_share_alone_never_makes_a_state_mixed():
    one_known = mixed_estimate({"stress": 0.30, "unknown": 0.70}, "stress", "low", False)
    assert not one_known.mixed


def test_the_spec_and_the_architecture_note_name_the_three_origins():
    for path in (SPEC09, DESIGN):
        text = path.read_text()
        assert all(f"`{origin}`" in text for origin in m.ORIGINS), path.name
        assert "`stored`" not in text, path.name


# ---------------------------------------------------------------- the four gaps the first review found
def test_a_later_plain_dataclass_subclass_still_hides_its_content():
    @dataclasses.dataclass(frozen=True, kw_only=True)
    class MyTurn(m.UserTurn):
        extra: str = PRIVATE

    @dataclasses.dataclass(frozen=True)
    class MyCue(m.Cue):
        more: str = PRIVATE

    turn = MyTurn(source="M26", timestamp=1, text=PRIVATE, modality="text", conv_id="c1", day=1)
    cue = MyCue("stress", PRIVATE, 0.5, "user_reported", "self", "affirmed")
    for shown in (repr(turn), str(turn), repr(cue), f"{cue}"):
        assert "4417" not in shown and "Mia" not in shown


@pytest.mark.parametrize("origin", ["existing_memory", "newly_retrieved"])
def test_a_blank_written_by_is_refused_on_origins_that_take_none(origin):
    for blank in (" ", "\t", "  \n"):
        with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
            m.RetrievedItem("m1", "x", origin, 0.5, {}, written_by=blank)
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        m.RetrievedItem("m1", "x", "newly_stored", 0.5, {}, written_by="   ")
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        m.RetrievedItem("m1", "x", "newly_stored", 0.5, {}, written_by=7)


@pytest.mark.parametrize(("probs", "label", "band", "mixed"), [
    ({"stress": 0.40, "unknown": 0.38, "anxiety": 0.22}, "stress", "medium", False),   # unknown is not one of the two
    ({"stress": 0.45, "unknown": 0.40, "anxiety": 0.15}, "stress", "medium", False),   # second known state under 0.2
    ({"stress": 0.50, "anxiety": 0.20, "unknown": 0.30}, "stress", "medium", False),   # gap 0.3
    ({"stress": 0.50, "anxiety": 0.40, "unknown": 0.10}, "stress", "medium", False),   # gap exactly 0.1 is not "less than"
    ({"stress": 0.45, "anxiety": 0.36, "unknown": 0.19}, "stress", "low", True),       # gap 0.09
    ({"stress": 0.25, "anxiety": 0.20, "unknown": 0.55}, "stress", "low", True),       # second exactly 0.2
    ({"stress": 0.25, "anxiety": 0.19, "unknown": 0.56}, "stress", "low", False),  # second just under 0.2
    ({"stress": 0.30, "unknown": 0.70}, "stress", "low", False),                   # one known state is never mixed
])
def test_the_mixed_rule_at_its_edges(probs, label, band, mixed):
    got = mixed_estimate(probs, label, band, mixed)
    assert got.mixed is mixed


def test_a_wrong_mixed_flag_is_refused_at_each_edge():
    edge = {"stress": 0.50, "anxiety": 0.40, "unknown": 0.10}  # gap exactly 0.1: not mixed
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):
        mixed_estimate(edge, "stress", "low", True)
    below = {"stress": 0.45, "unknown": 0.40, "anxiety": 0.15}  # second known state under 0.2: not mixed
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):
        mixed_estimate(below, "stress", "low", True)
    with pytest.raises(m.MessageError, match=r"StateEstimate\.mixed"):  # unknown must not count as second
        mixed_estimate({"stress": 0.45, "unknown": 0.40, "anxiety": 0.15}, "stress", "low", True)


class Exploding:
    """Fails on every way a container can be read, with private text in the failure."""

    def __iter__(self):
        raise RuntimeError(PRIVATE)

    __len__ = __getitem__ = keys = items = values = __iter__


@pytest.mark.parametrize(("name", "field_name"), [
    ("UserTurn", "text"), ("SafetyVerdict", "flags"), ("RetrievalRequest", "filters"), ("Checkpoint", "state"),
    ("Observation", "context"), ("StateEstimate", "probs"), ("UserTurn", "evidence"),
])
def test_a_container_that_fails_with_private_text_never_puts_it_in_the_error(name, field_name):
    class ListLike(list):
        def __iter__(self):
            raise RuntimeError(PRIVATE)

    class MapLike(dict):
        keys = items = values = __iter__ = lambda self: (_ for _ in ()).throw(RuntimeError(PRIVATE))

    for bad in (ListLike(["x"]), MapLike(a=1)):
        with pytest.raises(m.MessageError) as err:
            build(name, **{field_name: bad})
        assert "4417" not in str(err.value) and "Mia" not in str(err.value)
        link = err.value  # nothing chained behind the error may carry the text either
        while link is not None:
            assert "4417" not in repr(link) and "Mia" not in repr(link)
            link = link.__cause__ or (None if link.__suppress_context__ else link.__context__)


# ---------------------------------------------------------------- follow-ups from the first review
def memory_item(origin="existing_memory", written_by=""):
    return m.RetrievedItem("m1", "boss changed scope", origin, 0.5, {}, written_by=written_by)


def test_remembered_items_in_an_observation_say_where_they_came_from():  # was a list of plain strings
    items = (memory_item(), memory_item("newly_stored", "w1"), memory_item("newly_retrieved"))
    assert [i.origin for i in build("Observation", memories=items).memories] == list(m.ORIGINS)
    for plain in (("mem1",), "mem1", (None,)):
        with pytest.raises(m.MessageError, match=r"Observation\.memories"):
            build("Observation", memories=plain)


def write(op="add", id="w1", turn_id="t1", key="m1", text="boss changed scope"):
    return build("MemoryWrite", op=op, id=id, key=key, turn_id=turn_id, text="" if op == "delete" else text)


def this_turn():
    return build("UserTurn", id="t1")


def check(message, writes, turn=None):
    return m.check_newly_stored(message, writes, turn or this_turn())


def test_a_newly_stored_item_must_name_a_write_that_was_really_made():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    check(stored, [write(id="w1")])  # accepted
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        check(stored, [write(id="w2")])
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        check(stored, [])
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):  # a delete stores nothing
        check(stored, [write("delete", "w1")])
    with pytest.raises(m.MessageError, match="writes"):  # only real MemoryWrite messages count
        check(stored, ["w1"])


def test_the_check_covers_observations_and_ignores_items_that_were_not_newly_stored():
    seen = build("Observation", memories=(memory_item(), memory_item("newly_retrieved"), memory_item("newly_stored", "w1")))
    check(seen, [write(id="w1")])
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.written_by"):
        check(seen, [write(id="other")])
    check(build("RetrievalResult", items=(memory_item(),)), [])  # nothing newly stored: nothing to check
    with pytest.raises(m.MessageError, match="RetrievalResult or an Observation"):
        check(build("UserTurn"), [])


def test_decimal_noise_just_under_the_second_state_edge_still_counts_as_that_edge():
    second = 0.2 - 1e-15  # what arithmetic can give for a value meant to be exactly 0.2
    probs = {"stress": 0.25, "anxiety": second, "unknown": 1 - 0.25 - second}
    got = mixed_estimate(probs, "stress", "low", True)
    assert got.mixed
    clearly_under = {"stress": 0.25, "anxiety": 0.199, "unknown": 1 - 0.25 - 0.199}
    assert not mixed_estimate(clearly_under, "stress", "low", False).mixed


def test_the_spec_names_the_tolerance_and_the_decision_log_matches_the_new_observation_memories():
    spec = SPEC09.read_text()
    assert "tiny tolerance" in spec
    log = (Path(__file__).resolve().parents[1] / "docs" / "context" / "claude" / "DECISION_LOG.md").read_text()
    entry = log.split("### D-085")[1]
    assert "plain ids" not in entry and "check_newly_stored" in entry


def test_only_real_lists_of_exact_memory_writes_are_accepted_as_the_writes():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    good = write(id="w1")

    class MyWrite(m.MemoryWrite):  # a subclass could skip its own checks
        pass

    sneaky = MyWrite(**{f.name: getattr(good, f.name) for f in dataclasses.fields(good)})
    for bad in ([sneaky], (x for x in [good]), {good}, "w1", None):
        with pytest.raises(m.MessageError, match="writes"):
            check(stored, bad)
    check(stored, (good,))  # a tuple is fine too


def test_an_update_counts_as_a_write_just_like_an_add():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    check(stored, [write("update", "w1")])
    check(stored, [write("add", "w1")])


# ---------------------------------------------------------------- D-085 Option 1 and the three stricter write checks
@pytest.mark.parametrize(("probs", "band"), [
    ({"stress": 0.45, "anxiety": 0.40, "unknown": 0.15}, "low"),    # medium, lowered one level
    ({"stress": 0.38, "anxiety": 0.30, "unknown": 0.32}, "low"),    # low stays low, the mixed flag tells it was mixed
    ({"stress": 0.34, "anxiety": 0.30, "unknown": 0.36}, "low"),    # low stays low
    ({"stress": 0.50, "anxiety": 0.45, "unknown": 0.05}, "low"),    # medium, lowered
    ({"stress": 0.70, "anxiety": 0.10, "unknown": 0.20}, "high"),   # not mixed: unchanged
])
def test_a_mixed_state_never_drops_below_low_unless_it_was_unknown(probs, band):
    got = mixed_estimate(probs, "stress", band, probs["stress"] - probs["anxiety"] < 0.1 and probs["anxiety"] >= 0.2)
    assert got.band == got.confidence == band
    for wrong in ("unknown", "medium"):
        with pytest.raises(m.MessageError, match=r"StateEstimate\.band"):
            mixed_estimate(probs, "stress", wrong, got.mixed)


def test_a_state_with_no_probability_is_still_unknown_not_low():
    got = build("StateEstimate", probs={"stress": 0.0, "unknown": 1.0}, label="unknown", band="unknown",
                confidence="unknown", mixed=False, state_source="none", note="")
    assert got.band == "unknown"


def test_two_writes_with_the_same_id_are_refused():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    with pytest.raises(m.MessageError, match="duplicate"):
        check(stored, [write(id="w1"), write("update", "w1")])
    with pytest.raises(m.MessageError, match="duplicate"):
        check(stored, [write(id="w1"), write("delete", "w1")])
    check(stored, [write(id="w1"), write(id="w2", key="other")])  # different ids are fine


def test_a_stored_item_must_match_the_write_that_made_it():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    check(stored, [write(id="w1")])
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.text"):
        check(stored, [write(id="w1", text="a different memory")])
    with pytest.raises(m.MessageError, match=r"RetrievedItem\.item_id"):
        check(stored, [write(id="w1", key="another-key")])


def test_every_write_must_belong_to_the_current_turn():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    with pytest.raises(m.MessageError, match=r"MemoryWrite\.turn_id"):
        check(stored, [write(id="w1", turn_id="an-earlier-turn")])
    with pytest.raises(m.MessageError, match=r"MemoryWrite\.turn_id"):  # a stale write, even one nothing refers to
        check(stored, [write(id="w1"), write(id="w9", key="x", turn_id="an-earlier-turn")])
    with pytest.raises(m.MessageError, match="UserTurn"):
        m.check_newly_stored(stored, [write(id="w1")], "t1")
    with pytest.raises(m.MessageError, match="UserTurn"):
        m.check_newly_stored(stored, [write(id="w1")], build("SafetyVerdict", id="t1"))
    with pytest.raises(m.MessageError, match=r"MemoryWrite\.turn_id"):
        build("MemoryWrite", turn_id="  ")


def test_the_design_names_turn_id_and_the_three_rules():
    text = DESIGN.read_text()
    assert "`turn_id`" in text.split("## 2.3")[1].split("## 2.4")[0]
    spec = SPEC09.read_text().split("Provenance tags")[1][:1600]
    assert "duplicate" in spec and "turn_id" in spec and "text" in spec


def test_a_delete_write_for_another_turn_is_refused_too():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    with pytest.raises(m.MessageError, match=r"MemoryWrite\.turn_id"):
        check(stored, [write(id="w1"), write("delete", "w2", turn_id="an-earlier-turn")])


def test_text_must_match_exactly_not_after_trimming_or_changing_case():
    stored = build("RetrievalResult", items=(memory_item("newly_stored", "w1"),))
    for changed in ("boss changed scope ", " boss changed scope", "Boss changed scope"):
        with pytest.raises(m.MessageError, match=r"RetrievedItem\.text"):
            check(stored, [write(id="w1", text=changed)])
