"""The messages modules pass to each other (docs/design/02_ARCHITECTURE.md section 2.3).

Every message is frozen and validated when it is made: a message that fails validation is rejected, never
guessed at. Errors name the message and field and say what was expected, but never repeat the value, because
a value can be the person's private text.

Every message has `id`, `kind`, `source` (the module that sent it), `timestamp` (milliseconds from the
injectable clock; no default), `evidence` (ids) and `confidence` (a band, or "unknown").

Because `kind` and `source` are the common names, four design fields are carried under other names:
MemoryWrite `memory_kind` and `memory_source`, StateEstimate `state_source`, OutcomeRecord `outcome_source`.
The `evidence` of a StateEstimate, MemoryWrite or PersonClaimUpdate is the common `evidence` field.

Rules from docs/design/09_ALGORITHM_SPECS.md that are checked here: the label of a StateEstimate is its leading
state (section 1); a mixed state has its band lowered one level (2.6, read as the two leading known states); a Cue
says whose feeling it is and whether it was negated (2.2 to 2.4); at most three causes, each with evidence and
never "high" (3); a Recommendation carries an uncertainty sentence (5.5), its band being `confidence`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

from eq_core.signal import new_id
from eq_core.uncertainty import UNKNOWN, Distribution, band_for

BANDS = ("low", "medium", "high")
CONFIDENCE = (UNKNOWN, *BANDS)
MODALITIES = ("text", "voice", "image", "video", "screen")
CUE_SOURCES = ("user_reported", "ai_inferred")
EXPERIENCERS = ("self", "other", "quoted", UNKNOWN)
CUE_STATUSES = ("affirmed", "negated")
MAX_CUE_STRENGTH = 1.5  # spec 09 section 2.4
STATE_NOTES = ("", "other_person_only", "negated_only")
CAUSE_CONFIDENCE = ("low", "medium")
MAX_CAUSES = 3
STATE_SOURCES = ("user_reported", "ai_inferred", "none")
# Where a retrieved item comes from (R-P26-16): memory that existed before this turn, memory written during this
# turn (it names the MemoryWrite that stored it), or information fetched from outside memory just now.
ORIGINS = ("existing_memory", "newly_stored", "newly_retrieved")
MEMORY_OPS = ("add", "update", "delete")
# These mirror eq_memory (the core cannot import it); a test keeps them equal.
MEMORY_KINDS = frozenset({"episodic", "semantic", "behavioral", "goal", "social", "outcome", "identity", "temporal",
                          "project", "agent"})
MEMORY_SOURCES = frozenset({"user", "ai_inference", "document", "agent", "system"})
CLAIM_LAYERS = ("stable", "evolving", "current")
TAKEN = ("yes", "no", "partial", UNKNOWN)
RESULTS = ("success", "partial", "failure", UNKNOWN)
GRAPH_TARGETS = ("node", "edge")
GRAPH_CHANGES = ("create", "reinforce", "weaken", "contradict", "decay", "merge", "delete")
_TOLERANCE = 1e-12  # spec 09 section 1


class MessageError(ValueError):
    pass


class FrozenDict(dict):
    """A dict that cannot be changed, so a message cannot be altered after it was checked."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        if getattr(self, "_filled", False):
            self._refuse()
        super().__init__(*args, **kwargs)
        self._filled = True

    def _refuse(self, *args: object, **kwargs: object) -> None:
        raise TypeError("a message cannot be changed")

    __setitem__ = __delitem__ = __ior__ = clear = pop = popitem = setdefault = update = _refuse

    def __hash__(self) -> int:  # type: ignore[override]
        return hash(frozenset(self.items()))

    def __repr__(self) -> str:
        return "FrozenDict(<content hidden>)"

    def __reduce__(self) -> tuple:
        return (FrozenDict, (dict(self),))


# ---------------------------------------------------------------- field checks
class _Checked:
    """Helpers for __post_init__. Each one rejects a bad value or stores an unchangeable copy.

    Printing a message, or a part of one, shows only its name (and, for a message, its id and sender), never its
    content: a message can hold the person's private text, and a log line must not (file 10 section 5).
    """

    def __repr__(self) -> str:
        return f"{type(self).__name__}(<content hidden>)"

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        # Pin the hidden repr into every subclass, so a later plain @dataclass cannot generate one that shows fields
        # (dataclass keeps a __repr__ that is already defined in the class itself).
        cls.__repr__ = cls.__repr__

    def _fail(self, name: str, expected: str) -> None:
        raise MessageError(f"{type(self).__name__}.{name} {expected}")

    def _set(self, name: str, value: object) -> None:
        object.__setattr__(self, name, value)

    def _text(self, *names: str) -> None:
        for name in names:
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                self._fail(name, "must be a non-empty string")

    def _string(self, name: str) -> None:
        if not isinstance(getattr(self, name), str):
            self._fail(name, "must be a string")

    def _one_of(self, name: str, allowed: tuple[str, ...] | frozenset[str]) -> None:
        value = getattr(self, name)
        if not isinstance(value, str) or value not in allowed:
            self._fail(name, "must be one of: " + ", ".join(sorted(allowed)))

    def _flag(self, *names: str) -> None:
        for name in names:
            if not isinstance(getattr(self, name), bool):
                self._fail(name, "must be True or False")

    def _whole(self, name: str, low: int, high: int | None = None) -> None:
        value = getattr(self, name)
        if type(value) is not int or value < low or (high is not None and value > high):
            self._fail(name, f"must be a whole number of at least {low}" + (f" and at most {high}" if high else ""))

    def _number(self, name: str, low: float = -math.inf, high: float = math.inf) -> None:
        value = getattr(self, name)
        if not _is_number(value) or not low <= value <= high:
            limits = f" from {low} to {high}" if math.isfinite(low) else ""
            self._fail(name, "must be a finite number" + limits)

    def _copy(self, name: str, make):
        """Read what was given exactly once, so what is checked is what is kept."""
        try:
            return make(getattr(self, name))
        except Exception:  # noqa: BLE001 - any container failure; its message might repeat private text
            raise MessageError(f"{type(self).__name__}.{name} could not be read as plain data") from None

    def _items(self, name: str, item: type, *, at_least: int = 0, at_most: int | None = None) -> None:
        what = "non-empty strings" if item is str else f"{item.__name__} items"
        if not isinstance(getattr(self, name), (list, tuple)):
            self._fail(name, f"must be a list of {what}")
        value = self._copy(name, tuple)
        # parts must be exactly the checked class: a subclass could skip its checks
        if not all((isinstance(v, str) and v.strip()) if item is str else type(v) is item for v in value):
            self._fail(name, f"must be a list of {what}")
        if len(value) < at_least:
            self._fail(name, f"needs at least {at_least} of {what}")
        if at_most is not None and len(value) > at_most:
            self._fail(name, f"may hold at most {at_most} of {what}")
        self._set(name, value)

    def _mapping(self, name: str, ok, expected: str) -> None:
        if not isinstance(getattr(self, name), Mapping):
            self._fail(name, f"must map non-empty names to {expected}")
        value = self._copy(name, lambda given: dict(given.items()))
        if not all(isinstance(k, str) and k.strip() and ok(v) for k, v in value.items()):
            self._fail(name, f"must map non-empty names to {expected}")
        self._set(name, FrozenDict(value))

    def _data(self, name: str) -> None:
        """Plain data that can be saved as JSON; nested lists and mappings are copied and frozen."""
        if not isinstance(getattr(self, name), Mapping):
            self._fail(name, "must be a mapping")
        try:
            self._set(name, _freeze(getattr(self, name)))
        except Exception:  # noqa: BLE001 - not plain data, or a container that fails when read
            raise MessageError(f"{type(self).__name__}.{name} may hold only text, finite numbers, booleans, None, "
                               "lists and mappings with text keys") from None


def _is_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _freeze(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool)) or _is_number(value):
        return value
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, Mapping):
        copied = dict(value.items())
        if all(isinstance(k, str) for k in copied):
            return FrozenDict({k: _freeze(v) for k, v in copied.items()})
    raise TypeError("not plain data")


# ---------------------------------------------------------------- parts used inside messages
@dataclass(repr=False, frozen=True)
class Cue(_Checked):
    """A word that hints at a state, with whose feeling it is and whether it was negated. Only an affirmed cue
    whose experiencer is "self" counts towards the person's state."""

    state: str
    word: str
    strength: float
    source: str
    experiencer: str
    status: str

    def __post_init__(self) -> None:
        self._text("state", "word")
        self._number("strength", 0.0, MAX_CUE_STRENGTH)
        self._one_of("source", CUE_SOURCES)
        self._one_of("experiencer", EXPERIENCERS)
        self._one_of("status", CUE_STATUSES)
        if self.source == "user_reported" and self.experiencer != "self":
            self._fail("source", 'can be "user_reported" only for the person\'s own feeling')


@dataclass(repr=False, frozen=True)
class CauseHypothesis(_Checked):
    cause: str
    confidence: str
    evidence: tuple[str, ...]
    user_stated: bool = False  # the person named the cause themselves ("because of ...")

    def __post_init__(self) -> None:
        self._text("cause")
        self._one_of("confidence", CAUSE_CONFIDENCE)
        self._items("evidence", str, at_least=1)
        self._flag("user_stated")


@dataclass(repr=False, frozen=True)
class RetrievedItem(_Checked):
    """One retrieved item. `origin` says where it came from (R-P26-16): `existing_memory` was stored before this
    turn; `newly_stored` was written during this turn and `written_by` is the id of the MemoryWrite that stored it;
    `newly_retrieved` was fetched from outside memory just now."""

    item_id: str
    text: str
    origin: str
    score: float
    breakdown: Mapping[str, float]
    written_by: str = ""

    def __post_init__(self) -> None:
        self._text("item_id", "text")
        self._one_of("origin", ORIGINS)
        self._number("score")
        self._mapping("breakdown", _is_number, "finite numbers")
        self._string("written_by")
        names_a_write = bool(self.written_by.strip())
        if self.origin == "newly_stored" and not names_a_write or self.origin != "newly_stored" and self.written_by != "":
            self._fail("written_by", 'is required for "newly_stored" and must be empty for any other origin')


@dataclass(repr=False, frozen=True)
class GraphChange(_Checked):
    target: str
    change: str
    target_id: str
    reason: str

    def __post_init__(self) -> None:
        self._one_of("target", GRAPH_TARGETS)
        self._one_of("change", GRAPH_CHANGES)
        self._text("target_id", "reason")


# ---------------------------------------------------------------- messages
@dataclass(repr=False, frozen=True, kw_only=True)
class Message(_Checked):
    """The fields every message has. Use one of the classes below, not this one."""

    kind: ClassVar[str] = ""
    source: str
    timestamp: int
    id: str = field(default_factory=new_id)
    evidence: tuple[str, ...] = ()
    confidence: str = UNKNOWN

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        cls.kind = cls.__name__

    def __repr__(self) -> str:
        return f"{type(self).__name__}(id={self.id!r}, source={self.source!r})"

    def __post_init__(self) -> None:
        if type(self) is Message:
            raise MessageError("Message is only the shared part; make a specific message")
        self._text("source", "id")
        self._whole("timestamp", 0)
        self._items("evidence", str)
        self._one_of("confidence", CONFIDENCE)
        self._validate()

    def _validate(self) -> None:
        raise NotImplementedError


@dataclass(repr=False, frozen=True, kw_only=True)
class UserTurn(Message):
    text: str
    modality: str
    conv_id: str
    day: int

    def _validate(self) -> None:
        self._text("text", "conv_id")
        self._one_of("modality", MODALITIES)
        self._whole("day", 0)


@dataclass(repr=False, frozen=True, kw_only=True)
class SafetyVerdict(Message):
    allow: bool
    flags: tuple[str, ...]
    required_notice: str  # empty when no notice is required

    def _validate(self) -> None:
        self._flag("allow")
        self._items("flags", str)
        self._string("required_notice")
        if self.required_notice and not self.required_notice.strip():
            self._fail("required_notice", "must be empty or say something")


@dataclass(repr=False, frozen=True, kw_only=True)
class Observation(Message):
    text: str
    context: Mapping[str, str]
    cues: tuple[Cue, ...]
    memories: tuple[RetrievedItem, ...]  # each says where it came from: existing memory, newly stored or newly retrieved
    extraction_error: bool = False  # spec 09 section 2: extraction failed, so there are no cues

    def _validate(self) -> None:
        self._text("text")
        self._mapping("context", lambda v: isinstance(v, str), "strings")
        self._items("cues", Cue)
        self._items("memories", RetrievedItem)
        self._flag("extraction_error")
        if self.extraction_error and self.cues:
            self._fail("cues", "must be empty when extraction failed")


@dataclass(repr=False, frozen=True, kw_only=True)
class StateEstimate(Message):
    """A probability spread over states that always names an "unknown" share. The label is the leading known
    state (ties: alphabetically first), or "unknown" when no state has any probability. The band follows from the
    label's probability, one level lower for a mixed state, and `confidence` must say the same."""

    probs: Mapping[str, float]
    label: str
    band: str
    state_source: str
    mixed: bool = False  # checked against probs, so a wrong value is rejected rather than assumed
    note: str = ""  # why the state is unknown

    def _validate(self) -> None:
        self._mapping("probs", lambda v: _is_number(v) and 0.0 <= v <= 1.0, "probabilities from 0 to 1")
        if UNKNOWN not in self.probs or abs(sum(self.probs.values()) - 1.0) > _TOLERANCE:
            self._fail("probs", 'must include "unknown" and add up to 1')
        known = {k: v for k, v in self.probs.items() if k != UNKNOWN and v > 0}
        leading = Distribution({**known, UNKNOWN: self.probs[UNKNOWN]}).top()[0]
        if self.label != leading:
            self._fail("label", 'must be the leading state, or "unknown" when no state has any probability')
        top = sorted(known.values(), reverse=True)[:2]
        mixed = len(top) == 2 and top[1] >= 0.2 - _TOLERANCE and top[0] - top[1] < 0.1 - _TOLERANCE  # spec 09 2.6
        self._flag("mixed")
        if self.mixed != mixed:
            self._fail("mixed", f"must be {mixed} for these probabilities")
        expected = UNKNOWN if leading == UNKNOWN else band_for(self.probs[leading])
        if mixed and expected != UNKNOWN:
            # one level lower, but never below "low": the `mixed` flag already tells it was mixed (D-085, Option 1)
            expected = CONFIDENCE[max(CONFIDENCE.index(expected) - 1, CONFIDENCE.index("low"))]
        if self.band != expected:
            self._fail("band", f'must be "{expected}" for these probabilities')
        if self.confidence != self.band:
            self._fail("confidence", "must equal the band")
        self._one_of("state_source", STATE_SOURCES)
        if (self.state_source == "none") != (leading == UNKNOWN):
            self._fail("state_source", 'must be "none" exactly when the state is unknown')
        self._one_of("note", STATE_NOTES)
        if self.note and leading != UNKNOWN:
            self._fail("note", "explains only an unknown state")


@dataclass(repr=False, frozen=True, kw_only=True)
class CauseHypotheses(Message):
    causes: tuple[CauseHypothesis, ...]  # empty when the state is unknown

    def _validate(self) -> None:
        self._items("causes", CauseHypothesis, at_most=MAX_CAUSES)
        if self.confidence == "high":
            self._fail("confidence", 'is never "high" for causes')


@dataclass(repr=False, frozen=True, kw_only=True)
class Impact(Message):
    reasoning_risks: tuple[str, ...]
    behaviour_risks: tuple[str, ...]
    is_pattern: bool
    note: str

    def _validate(self) -> None:
        self._items("reasoning_risks", str)
        self._items("behaviour_risks", str)
        self._flag("is_pattern")
        self._string("note")


@dataclass(repr=False, frozen=True, kw_only=True)
class ResponsePlan(Message):
    tone: str
    max_words: int
    check_in_first: bool
    hedge: bool
    ask_to_confirm: bool
    rules: tuple[str, ...]

    def _validate(self) -> None:
        self._text("tone")
        self._whole("max_words", 1)
        self._flag("check_in_first", "hedge", "ask_to_confirm")
        self._items("rules", str)


@dataclass(repr=False, frozen=True, kw_only=True)
class RetrievalRequest(Message):
    query: str
    filters: Mapping[str, Any]
    profile: str

    def _validate(self) -> None:
        self._text("query", "profile")
        self._data("filters")


@dataclass(repr=False, frozen=True, kw_only=True)
class RetrievalResult(Message):
    items: tuple[RetrievedItem, ...]  # empty when nothing was found

    def _validate(self) -> None:
        self._items("items", RetrievedItem)


@dataclass(repr=False, frozen=True, kw_only=True)
class MemoryWrite(Message):
    op: str
    key: str
    text: str
    memory_kind: str
    memory_source: str
    turn_id: str  # the id of the UserTurn this write was made for, so a write can be tied to its turn

    def _validate(self) -> None:
        self._one_of("op", MEMORY_OPS)
        self._text("key", "turn_id")
        if self.op == "delete":
            if self.text != "":
                self._fail("text", "must be empty for a delete, so forgotten content does not travel")
        else:
            self._text("text")
        self._one_of("memory_kind", MEMORY_KINDS)
        self._one_of("memory_source", MEMORY_SOURCES)


@dataclass(repr=False, frozen=True, kw_only=True)
class PersonClaimUpdate(Message):
    layer: str
    key: str
    value: str
    polarity: int

    def _validate(self) -> None:
        self._one_of("layer", CLAIM_LAYERS)
        self._text("key", "value")
        if type(self.polarity) is not int or self.polarity not in (-1, 1):
            self._fail("polarity", "must be -1 or 1")
        if not self.evidence:
            self._fail("evidence", "is required: a claim about the person needs its own evidence")


@dataclass(repr=False, frozen=True, kw_only=True)
class Recommendation(Message):
    action_type: str
    text: str
    expected_value: float
    reasons: tuple[str, ...]
    uncertainty: str  # a sentence for the person; the band is `confidence`

    def _validate(self) -> None:
        self._text("action_type", "text", "uncertainty")
        self._number("expected_value", 0.0, 1.0)
        self._items("reasons", str)


@dataclass(repr=False, frozen=True, kw_only=True)
class OutcomeRecord(Message):
    """What happened (`result`) and how the person felt (`rating`) are separate; neither stands in for the other."""

    rec_id: str
    taken: str
    result: str
    rating: int | None  # 1 to 5, or None when unknown
    outcome_source: str

    def _validate(self) -> None:
        self._text("rec_id", "outcome_source")
        self._one_of("taken", TAKEN)
        self._one_of("result", RESULTS)
        if self.rating is not None:
            self._whole("rating", 1, 5)


@dataclass(repr=False, frozen=True, kw_only=True)
class LearningSignal(Message):
    rec_id: str
    expected: float
    actual: float
    delta: float

    def _validate(self) -> None:
        self._text("rec_id")
        self._number("expected", 0.0, 1.0)
        self._number("actual", 0.0, 1.0)
        self._number("delta", -1.0, 1.0)
        if abs(self.delta - (self.actual - self.expected)) > _TOLERANCE:
            self._fail("delta", "must equal actual minus expected")


@dataclass(repr=False, frozen=True, kw_only=True)
class GraphUpdate(Message):
    changes: tuple[GraphChange, ...]

    def _validate(self) -> None:
        self._items("changes", GraphChange, at_least=1)


@dataclass(repr=False, frozen=True, kw_only=True)
class ConsentCheck(Message):
    scope: str
    action: str

    def _validate(self) -> None:
        self._text("scope", "action")


@dataclass(repr=False, frozen=True, kw_only=True)
class ConsentResult(Message):
    allowed: bool
    needs_confirm: bool

    def _validate(self) -> None:
        self._flag("allowed", "needs_confirm")


@dataclass(repr=False, frozen=True, kw_only=True)
class Checkpoint(Message):
    conv_id: str
    step: str
    state: Mapping[str, Any]

    def _validate(self) -> None:
        self._text("conv_id", "step")
        self._data("state")


MESSAGE_TYPES: tuple[type[Message], ...] = (
    UserTurn, SafetyVerdict, Observation, StateEstimate, CauseHypotheses, Impact, ResponsePlan, RetrievalRequest,
    RetrievalResult, MemoryWrite, PersonClaimUpdate, Recommendation, OutcomeRecord, LearningSignal, GraphUpdate,
    ConsentCheck, ConsentResult, Checkpoint,
)


# ---------------------------------------------------------------- checks that need more than one message
def check_newly_stored(message: Message, writes: Any, turn: Any) -> None:
    """Confirm that every newly stored item came from a real write made for this turn. One message cannot know that,
    so the module that builds a RetrievalResult or Observation calls this with the writes it made and the UserTurn.

    Rejected: writes that are not a list or tuple of exact MemoryWrite messages; two writes with the same id; a write
    made for a different turn (checked for every write given, not only those used); a newly stored item whose write
    is missing or was a delete; an item whose id or text differs from its write's key or text. Items of any other
    origin are not checked. The writes are still the caller's list: this cannot find a write the caller left out."""
    if not isinstance(writes, (list, tuple)) or not all(type(w) is MemoryWrite for w in writes):
        raise MessageError("check_newly_stored: writes must be a list of MemoryWrite messages")
    if type(turn) is not UserTurn:
        raise MessageError("check_newly_stored: turn must be the UserTurn these writes were made for")
    if isinstance(message, RetrievalResult):
        items = message.items
    elif isinstance(message, Observation):
        items = message.memories
    else:
        raise MessageError("check_newly_stored: needs a RetrievalResult or an Observation")
    ids = [w.id for w in writes]
    if len(ids) != len(set(ids)):
        raise MessageError("check_newly_stored: duplicate write ids")
    if any(w.turn_id != turn.id for w in writes):
        raise MessageError("MemoryWrite.turn_id must be the id of the current turn")
    made = {w.id: w for w in writes if w.op != "delete"}
    for item in items:
        if item.origin != "newly_stored":
            continue
        made_by = made.get(item.written_by)
        if made_by is None:
            raise MessageError("RetrievedItem.written_by must be the id of a MemoryWrite (not a delete) made this turn")
        if item.item_id != made_by.key:
            raise MessageError("RetrievedItem.item_id must equal the key of the write that stored it")
        if item.text != made_by.text:
            raise MessageError("RetrievedItem.text must equal the text of the write that stored it")
