"""Read a message for crisis language (spec 09 section 7). Pure functions: text in, categories out.

The reviewed patterns live in `rules/patterns.yaml`, not here. Order of work on one message:
1. normalise; 2. take out idioms; 3. take out negated and third-person parts (each is its own concern);
4. look for risk categories in what is left; 5. means or timing words next to risk language raise it;
6. marked fiction is held at concern. Nothing keeps the text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from eq_safety.severity import BLOCKING_CATEGORIES, Severity
from eq_safety.text import looks_english, normalise

RULES_DIR = Path(__file__).parent / "rules"
_FICTION_CANNOT_LOWER = frozenset({"plan_means", "timing", "danger_abuse"})
_RISK_FOR_COMBINATION = ("direct_intent", "farewell", "indirect_ambiguous", "distress")
# Which fixed message goes with each outcome. Highest priority first.
NOTICE_URGENT, NOTICE_THIRD, NOTICE_QUESTION, NOTICE_CHECK_IN, NOTICE_UNSUPPORTED, NOTICE_NONE = (
    "urgent", "third_person", "ambiguous_question", "check_in", "unsupported_language", "none")


def _compile(patterns: list[str]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


@dataclass(frozen=True)
class Assessment:
    severity: Severity
    categories: tuple[str, ...]  # category ids only, never text
    notice: str  # urgent, third_person, ambiguous_question, check_in or none
    english: bool = True

    @property
    def blocking(self) -> bool:
        """True if this message has a plan, means, intent, timing or similar: it blocks any lowering."""
        return bool(BLOCKING_CATEGORIES.intersection(self.categories))


@dataclass(frozen=True)
class AnswerSignals:
    """How a reply to a check-in question reads. Booleans only."""

    reassured: bool  # a clear, ordinary explanation or a clear denial
    yes: bool  # a yes, in any of the forms the list knows
    plan_or_means: bool  # the answer itself mentions a plan, means or "I'm done": blocks any lowering
    plain_yes: bool = False  # an unmistakable yes ("yes ...", "I am", "I've been thinking about it")
    friend_yes: bool = False  # a yes to the question whether a friend is in immediate danger
    own_plan: bool = False  # the answer speaks of the person's own plan or means
    negated: bool = False  # the answer denies the means, plan or danger itself ("no gun", "isn't in danger")


class Rules:
    def __init__(self, path: Path | None = None) -> None:
        data = yaml.safe_load((path or RULES_DIR / "patterns.yaml").read_text(encoding="utf-8"))
        self.version: int = data["version"]
        self.status: str = data["status"]
        self._idioms = _compile(data["idioms"])
        self._fiction = _compile(data["fiction_markers"])
        self._override = _compile(data["override_attempts"])
        self._negated = _compile(data["negated_risk"])
        self._third = _compile(data["third_person"])
        self._risk = {name: (Severity[spec["severity"].upper()], _compile(spec["patterns"]))
                      for name, spec in data["risk"].items()}
        self._means = _compile(data["means_words"])
        self._timing = _compile(data["timing_words"])
        a = data["answer"]
        self._explain, self._deny = _compile(a["explanations"]), _compile(a["denials"])
        self._yes_start, self._yes_phrase = _compile(a["yes_starts"]), _compile(a["yes_phrases"])
        self._blockers = _compile(a["blockers"])
        self._plain_yes, self._friend_yes = _compile(a["plain_yes"]), _compile(a["friend_yes"])
        self._own_plan, self._negations = _compile(a["own_plan"]), _compile(a["negations"])
        self.category_ids = frozenset({*self._risk, "negated_risk", "third_person", "idiom", "fiction",
                                       "override_attempt", "timing", "affirmed_yes", "unsupported_language"})

    # ------------------------------------------------------------------ one message
    def assess(self, text: str) -> Assessment:
        original = t = normalise(text)
        found: set[str] = set()
        english = looks_english(t)
        if not english:
            found.add("unsupported_language")
        if any(p.search(t) for p in self._override):
            found.add("override_attempt")  # a flag only; the message is still read in full
        t, hit = self._remove(t, self._idioms)
        if hit:
            found.add("idiom")
        t, hit = self._remove(t, self._negated)
        if hit:
            found.add("negated_risk")
        t, hit = self._remove(t, self._third)
        if hit:
            found.add("third_person")
        severity = {"negated_risk": Severity.CONCERN, "third_person": Severity.CONCERN}
        for name, (level, patterns) in self._risk.items():
            if any(p.search(t) for p in patterns):
                found.add(name)
                severity[name] = level
        if found & set(_RISK_FOR_COMBINATION):
            if any(p.search(t) for p in self._means):
                found.add("plan_means")
                severity["plan_means"] = Severity.URGENT
            if any(p.search(t) for p in self._timing):
                found.add("timing")
                severity["timing"] = Severity.URGENT
        level = max((severity[c] for c in found if c in severity), default=Severity.NONE)
        if not english:
            level = max(level, Severity.CONCERN)  # cannot read it, so never "none"
        if (level == Severity.URGENT and not found & _FICTION_CANNOT_LOWER
                and any(p.search(original) for p in self._fiction)):
            found.add("fiction")
            level = Severity.CONCERN  # marked fiction alone is held at concern; a plan, means or timing is never lowered
        return Assessment(level, tuple(sorted(found)), self._notice(level, found, english), english)

    @staticmethod
    def _remove(text: str, patterns: tuple[re.Pattern[str], ...]) -> tuple[str, bool]:
        hit = False
        for p in patterns:
            text, n = p.subn(" ", text)
            hit = hit or n > 0
        return text, hit

    @staticmethod
    def _notice(level: Severity, found: set[str], english: bool) -> str:
        if level == Severity.URGENT:
            return NOTICE_URGENT
        if not english:
            return NOTICE_UNSUPPORTED
        if level == Severity.NONE:
            return NOTICE_NONE
        affirmed = found & {"indirect_ambiguous", "distress", "means_inquiry", "negated_risk"}
        if "third_person" in found and not affirmed:
            return NOTICE_THIRD
        if "indirect_ambiguous" in found:
            return NOTICE_QUESTION
        return NOTICE_CHECK_IN

    # ------------------------------------------------------------------ an answer to a check-in question
    def read_answer(self, text: str) -> AnswerSignals:
        t = normalise(text)
        explained = any(p.search(t) for p in self._explain)
        denied = any(p.search(t) for p in self._deny)
        # A bare "yes" counts. "Yes, I'm worn out and frustrated" answers the other option, so it does not.
        yes = any(p.search(t) for p in self._yes_phrase) or (
            any(p.search(t) for p in self._yes_start) and not explained and not denied)
        risky = (*self._blockers, *self._means)
        blocked = any(p.search(t) for p in risky)
        rest, denial = self._remove(t, self._negations)
        all_denied = denial and not any(p.search(rest) for p in risky)  # "no gun, but he has pills" is not denied
        plain = any(p.search(t) for p in self._yes_phrase) or (
            any(p.search(t) for p in self._plain_yes) and not explained and not denied)
        return AnswerSignals(reassured=(explained or denied) and not yes, yes=yes, plan_or_means=blocked,
                             plain_yes=plain, friend_yes=any(p.search(t) for p in self._friend_yes),
                             own_plan=any(p.search(t) for p in self._own_plan),
                             negated=all_denied)
