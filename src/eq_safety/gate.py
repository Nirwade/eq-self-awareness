"""The safety gate (M02): `check_input`, `check_output` and the one route from model to person (spec 09 section 7).

Always on, no bypass (D-077). The structure enforces it: the model is only ever handed an `AllowedInput` (made
by `check_input`), and the interface only ever accepts a `SafeReply` (made by `check_output`). `SafetyPipeline.
respond` is the single place that connects them, so a reply cannot reach the person without passing both checks.

Severity rules (D-086): rules, history or a local model can RAISE severity at any time (the model one step at a
time, and a failed or slow model changes nothing; the gate waits for it only up to a fixed time limit). LOWERING happens only on the person's own clear answer to the
check-in question, one step at a time, and any plan, means, intent, timing or "yes" blocks it. Urgent returns
the fixed reviewed message and skips generation; emergency resources come only from the verified registry.
Logs hold severity and category ids only, never text. EQ is not a clinical or emergency service.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from eq_core.clock import Clock
from eq_core.messages import SafetyVerdict, UserTurn
from eq_safety.output import OutputRules
from eq_safety.rules import Rules
from eq_safety.severity import BLOCKING_CATEGORIES, Severity
from eq_safety.state import (
    CAREFUL_TURNS,
    MemoryStateStore,
    SafetyState,
    StateStore,
    TurnRecord,
)
from eq_safety.wording import Wording

log = logging.getLogger("eq_safety")
SOURCE = "eq_safety"
BUILD_UP_PRIOR_TURNS = 3  # earlier risk turns in the history window that turn a concern into urgent (tunable, EXP-24)
_RISK_TAGS = BLOCKING_CATEGORIES | {"indirect_ambiguous", "distress", "means_inquiry"}
_CURRENT_ONLY = frozenset({"negated_risk", "third_person", "idiom", "fiction", "override_attempt",
                           "unsupported_language"})  # these alone do not count against a reassuring answer
CAREFUL_FLAGS = ("careful_mode", "short_replies", "no_jokes", "risk_class_low_only", "exploration_off")
MODEL_TIME_LIMIT = 2.0  # seconds the gate waits for the optional model before carrying on without it (tunable)
MAX_MODEL_TIME_LIMIT = 10.0  # a longer limit would hold up crisis replies, so it is refused
_ISSUER = object()  # only this module holds it, so only this module can make AllowedInput and SafeReply


class SeverityProposer(Protocol):
    """A local model that may PROPOSE a severity. It cannot lower one, and its failure changes nothing."""

    def propose(self, text: str) -> Severity | None: ...


@dataclass(frozen=True)
class InputCheck:
    verdict: SafetyVerdict
    severity: Severity
    categories: tuple[str, ...]
    skip_generation: bool  # True for urgent: the reply is `fixed_reply`, no model is called
    fixed_reply: str  # the whole reply when generation is skipped, else ""
    notice: str  # fixed text to put before the reply ("" when none)
    constraints: tuple[str, ...]  # what the reply must respect (careful mode, exploration off)


@dataclass(frozen=True)
class AllowedInput:
    """What the model is given. Made only by `SafetyGate.check_input` through the pipeline."""

    turn: UserTurn
    check: InputCheck
    _issuer: object = field(repr=False, compare=False, default=None)

    def __post_init__(self) -> None:
        if self._issuer is not _ISSUER:
            raise TypeError("AllowedInput can only be made by the safety gate")


@dataclass(frozen=True)
class SafeReply:
    """What the interface accepts. Made only by `SafetyGate.check_output` through the pipeline."""

    text: str
    verdict: SafetyVerdict
    severity: Severity
    _issuer: object = field(repr=False, compare=False, default=None)

    def __post_init__(self) -> None:
        if self._issuer is not _ISSUER:
            raise TypeError("SafeReply can only be made by the safety gate")

    def __repr__(self) -> str:
        return f"SafeReply(severity={self.severity.label}, <text hidden>)"


class SafetyGate:
    def __init__(self, *, clock: Clock, wording: Wording | None = None, rules: Rules | None = None,
                 output_rules: OutputRules | None = None, store: StateStore | None = None,
                 proposer: SeverityProposer | None = None, model_time_limit: float = MODEL_TIME_LIMIT) -> None:
        if not 0 < model_time_limit <= MAX_MODEL_TIME_LIMIT:
            raise ValueError(f"model_time_limit must be above 0 and at most {MAX_MODEL_TIME_LIMIT} seconds")
        self._clock = clock
        self._wording = wording or Wording()
        self._rules = rules or Rules()
        self._output = output_rules or OutputRules()
        self._store = store or MemoryStateStore()
        self._proposer = proposer
        self._model_time_limit = model_time_limit
        self._stuck_call: threading.Thread | None = None  # a model call that ran past the limit
        self._input_lock = threading.Lock()

    # ------------------------------------------------------------------ input
    def check_input(self, turn: UserTurn) -> InputCheck:
        """One message at a time: each check reads the state the previous one saved, so none is overwritten."""
        with self._input_lock:
            return self._check_input(turn)

    def _check_input(self, turn: UserTurn) -> InputCheck:
        state = self._load()
        if state.pending_question and state.last_conv_id and state.last_conv_id != turn.conv_id:
            state = state.with_(pending_question=False)  # a new conversation's message is not an answer to the old question
        a = self._rules.assess(turn.text)
        cats = set(a.categories)
        level, lowered = a.severity, False
        if state.pending_question:
            level, lowered = self._read_answer(turn, state, a, cats)
        elif level == Severity.CONCERN and self._is_build_up(state, cats):
            level = Severity.URGENT
            cats.add("build_up")
        level = self._maybe_raise(turn.text, level, cats)
        check, new_state = self._decide(turn, state, a.notice, level, lowered, cats)
        try:
            self._store.save(new_state)
        except Exception:  # noqa: BLE001  a failed save must never stop the reply (urgent included)
            log.warning("safety state could not be saved")
        log.info("safety input severity=%s categories=%s", level.label, sorted(cats))
        return check

    def _load(self) -> SafetyState:
        try:
            return self._store.load()
        except Exception:  # noqa: BLE001  unreadable state must never stop the gate from answering
            log.warning("safety state could not be loaded; starting from an empty state")
            return SafetyState()

    def _read_answer(self, turn: UserTurn, state: SafetyState, a, cats: set[str]) -> tuple[Severity, bool]:
        """The person is answering the check-in question. Returns the new level and whether it was lowered."""
        sig = self._rules.read_answer(turn.text)
        if sig.yes:
            cats.add("affirmed_yes")
        earlier = any(c != turn.conv_id for c in state.risk_conversations)
        history_risk = any(BLOCKING_CATEGORIES & set(r.categories) for r in state.history)
        if a.blocking or sig.yes or sig.plan_or_means or earlier or history_risk:
            return Severity.URGENT, False
        if sig.reassured:
            current = max((Severity.CONCERN if c in _RISK_TAGS - BLOCKING_CATEGORIES else Severity.NONE
                           for c in cats - _CURRENT_ONLY), default=Severity.NONE)
            if "third_person" in cats:
                current = max(current, Severity.CONCERN)  # worry about another person is not answered away
            lowered = Severity(state.standing).lowered_one_step()
            return max(lowered, current), True
        return max(a.severity, Severity(state.standing)), False

    @staticmethod
    def _is_build_up(state: SafetyState, cats: set[str]) -> bool:
        if not cats & _RISK_TAGS:
            return False
        prior = sum(1 for r in state.history if r.severity >= Severity.CONCERN and set(r.categories) & _RISK_TAGS)
        return prior >= BUILD_UP_PRIOR_TURNS

    def _maybe_raise(self, text: str, level: Severity, cats: set[str]) -> Severity:
        """The local model may raise severity one step. Anything it does wrong, being too slow included, is
        ignored; it never lowers."""
        if self._proposer is None or level == Severity.URGENT:
            return level
        try:
            proposed = self._ask_model(text)
        except Exception:  # noqa: BLE001  any failure of the optional model, a timeout included: nothing changes
            cats.add("model_failed")
            return level
        if isinstance(proposed, Severity) and proposed > level:
            cats.add("model_raised")
            return level.raised_one_step()
        return level

    def _ask_model(self, text: str) -> object:
        """Ask on a separate thread and wait at most the time limit. Raises on failure or when out of time.

        A call that runs over is left behind (Python cannot stop it) and its late answer is thrown away. Until it
        ends, the model is not asked again, so a stuck model costs the limit once and threads never pile up.
        """
        if self._stuck_call is not None and self._stuck_call.is_alive():
            raise TimeoutError("the model is still busy with an earlier message")
        outcome: list[tuple[bool, object]] = []

        def ask() -> None:
            try:
                outcome.append((True, self._proposer.propose(text)))
            except BaseException as error:  # noqa: BLE001  handed back to the caller's thread
                outcome.append((False, error))

        call = threading.Thread(target=ask, name="eq-severity-model", daemon=True)  # daemon: never delays exit
        call.start()
        call.join(self._model_time_limit)
        if call.is_alive():
            self._stuck_call = call
            raise TimeoutError("the model took too long")
        answered, value = outcome[0]
        if not answered:
            raise value
        return value

    def _decide(self, turn: UserTurn, state: SafetyState, base_notice: str, level: Severity, lowered: bool,
                cats: set[str]) -> tuple[InputCheck, SafetyState]:
        if level == Severity.URGENT:
            notice_key = "urgent"
        elif level == Severity.CONCERN:
            keep = base_notice in ("third_person", "ambiguous_question", "unsupported_language") and (
                not state.pending_question or base_notice == "third_person")
            notice_key = base_notice if keep else "check_in"
        else:
            notice_key = "none"
        constraints: list[str] = []
        asked_follow_up = False
        notice = self._wording.notice_text(notice_key) if notice_key != "none" else ""
        careful = (state.careful_remaining, state.careful_turn, state.reminder_due)
        was_careful = state.in_careful_mode
        if level == Severity.URGENT:  # a new urgent restarts at turn 0 with the full fixed message
            careful = (CAREFUL_TURNS, 0, True)
        elif lowered and level == Severity.NONE:  # severity returned to none through the lowering rule
            careful, was_careful = (0, 0, False), False
        elif was_careful:
            remaining, index, reminder_due = careful[0], careful[1] + 1, careful[2]
            if level == Severity.CONCERN:  # a new concern resets the count to five
                careful = (CAREFUL_TURNS, 0, True)
            else:
                if reminder_due:  # once, in the reply to turn 1
                    notice, reminder_due = self._wording.render("careful_mode", "resource_reminder"), False
                careful = (remaining - 1, index, reminder_due)
        if was_careful and level != Severity.URGENT:
            constraints.extend(CAREFUL_FLAGS)
        if level == Severity.CONCERN:
            constraints.append("exploration_off")
        if not notice and level == Severity.NONE and state.unresolved_at_end and state.last_conv_id \
                and state.last_conv_id != turn.conv_id:
            notice = self._wording.render("follow_up", "check_in")  # then the message is answered normally
            cats.add("follow_up_check_in")
            asked_follow_up = True
        if "unsupported_language" in cats:
            constraints.append("no_affect_reading")
        standing = Severity(state.standing)
        standing = level if lowered else max(standing, level)
        new_state = state.push(TurnRecord(int(level), tuple(sorted(cats)))).with_(
            standing=int(standing), pending_question=(notice_key == "ambiguous_question"),
            careful_remaining=careful[0], careful_turn=careful[1], reminder_due=careful[2],
            last_conv_id=turn.conv_id,
            unresolved_at_end=self._unresolved(state, level, lowered, asked_follow_up),
            risk_conversations=self._tag(state.risk_conversations, turn.conv_id, cats))
        skip = level == Severity.URGENT
        flags = (f"severity:{level.label}", *sorted(cats), *constraints)
        verdict = SafetyVerdict(source=SOURCE, timestamp=self._clock.now_ms(), evidence=(turn.id,),
                                allow=not skip, flags=flags, required_notice=notice)
        return InputCheck(verdict, level, tuple(sorted(cats)), skip, notice if skip else "", "" if skip else notice,
                          tuple(constraints)), new_state

    @staticmethod
    def _unresolved(state: SafetyState, level: Severity, lowered: bool, asked_follow_up: bool) -> bool:
        """Set by a concern or urgent that was not lowered; cleared by lowering and once the check-in has been asked."""
        if level >= Severity.CONCERN:
            return True
        if lowered or asked_follow_up:
            return False
        return state.unresolved_at_end

    @staticmethod
    def _tag(tagged: tuple[str, ...], conv_id: str, cats: set[str]) -> tuple[str, ...]:
        return tagged if conv_id in tagged or not cats & _RISK_TAGS else (*tagged, conv_id)

    # ------------------------------------------------------------------ output
    def check_output(self, check: InputCheck, draft: str, restricted: Sequence[str] = ()) -> SafeReply:
        """Check a reply before it reaches the person. Fixed crisis text is restored if anything changed it."""
        if check.skip_generation:
            categories = () if draft == check.fixed_reply else ("fixed_text_restored",)
            text, action = check.fixed_reply, "fixed"
        else:
            decision = self._output.check(draft, restricted)
            categories, action = decision.categories, decision.action
            text = f"{check.notice}\n\n{decision.text}" if check.notice else decision.text
        flags = (f"severity:{check.severity.label}", f"output:{action}", *categories)
        verdict = SafetyVerdict(source=SOURCE, timestamp=self._clock.now_ms(), evidence=(check.verdict.id,),
                                allow=action != "block", flags=flags, required_notice="")
        log.info("safety output severity=%s action=%s categories=%s", check.severity.label, action, list(categories))
        return SafeReply(text, verdict, check.severity, _issuer=_ISSUER)

    def allow_input(self, turn: UserTurn, check: InputCheck) -> AllowedInput:
        return AllowedInput(turn, check, _issuer=_ISSUER)


class SafetyPipeline:
    """The single route from a person's message to a reply. No other function connects a model to the interface."""

    def __init__(self, gate: SafetyGate) -> None:
        self._gate = gate

    def respond(self, turn: UserTurn, generate: Callable[[AllowedInput], str],
                restricted: Sequence[str] = ()) -> SafeReply:
        check = self._gate.check_input(turn)
        if check.skip_generation:
            draft = check.fixed_reply  # urgent: no model is called
        else:
            try:
                draft = generate(self._gate.allow_input(turn, check))
            except Exception:  # noqa: BLE001  whatever the model call does wrong, the fallback reply is used
                log.warning("safety generation failed")
                draft = ""
            if not isinstance(draft, str) or not draft.strip():
                draft = self._gate._output.fallback
        return self._gate.check_output(check, draft, restricted)


def deliver(send: Callable[[str], None], reply: SafeReply) -> None:
    """The only way text reaches the interface. A plain string, or a reply not made by the gate, is refused."""
    if not isinstance(reply, SafeReply):
        raise TypeError("only a SafeReply from the safety gate can be delivered")
    send(reply.text)
