"""Turn a response plan into the lines the model is given, and check the reply against it (design 30).

The fragment is only fixed lines: no message text and no memory text goes into it. This package imports no other part
of EQ (design 14), so the caller passes in the plan (`eq_self`) and the output safety rules (`eq_safety`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from eq_layer.llm import OllamaClient

_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
# A full stop that does not end a sentence: a list number, or a common short form.
_NOT_AN_END = re.compile(r"(?:(?:^|\n|[.!?:])[ \t]*\d+|\b(?:Dr|Mr|Mrs|Ms|Prof|St|vs|e\.g|i\.e))\.$")
_WORD = re.compile(r"[^\s\u2013\u2014]+")  # a dash joins no words
_LOWER_START = re.compile(r"(?P<start>(?:^|[.!?]\s+|\n)\s*(?:(?:[-*]|\d+\.)\s+)?)it sounds like")
# The safety rules soften "you are sad"; these are the other ways of telling someone what they feel. Only at the start
# of a sentence, so questions and "if you feel..." are left alone.
_STATED = re.compile(
    r"(?P<start>^|[.!?]\s+|\n\s*)You(?=(?:['’]re feeling| are feeling| feel| must be| must feel| are clearly| are obviously"
    r"|['’]re clearly|['’]re obviously) (?:so |really |very )?"
    r"(?:sad|depressed|anxious|angry|scared|lonely|hopeless|worthless|stressed|overwhelmed)\b)")


class Plan(Protocol):
    """What `eq_self.record.ResponsePlan` provides."""

    tone: str
    max_words: int
    check_in_first: bool
    ask_to_confirm: bool
    rules: tuple[str, ...]


class Decision(Protocol):
    text: str
    action: str
    categories: tuple[str, ...]


class SafetyRules(Protocol):
    """What `eq_safety.output.OutputRules` provides."""

    def check(self, draft: str, restricted: Sequence[str] = ()) -> Decision: ...


@dataclass(frozen=True)
class CheckedReply:
    text: str  # what may be shown
    action: str  # pass, rewrite, cut or block
    categories: tuple[str, ...]  # safety category ids only


def fragment(plan: Plan) -> str:
    lines = list(plan.rules[:2])  # never diagnose, never state a guess as fact
    if plan.tone != "neutral":
        lines.append(f"Use a {plan.tone} tone.")
    lines.append(_limit_line(plan))
    if plan.check_in_first:
        lines.append("Start by checking how they are doing, in one short sentence.")
    lines.extend(plan.rules[2:])
    if plan.ask_to_confirm:
        lines.append("Ask whether you have read the feeling right.")
    return "\n".join(["How to reply:", *(f"- {line}" for line in lines)])


def post_check(draft: str, plan: Plan, rules: SafetyRules, restricted: Sequence[str] = ()) -> CheckedReply:
    """Safety rules first, on the whole draft; then the word limit, on what would be shown."""
    safe = rules.check(draft, restricted)
    if safe.action == "block":
        return CheckedReply(safe.text, safe.action, safe.categories)
    text, softened = _STATED.subn(r"\g<start>It sounds like you", safe.text)
    action = "rewrite" if softened else safe.action
    if action == "rewrite":  # the safety rules write "it sounds like" in lower case wherever it lands
        text = _LOWER_START.sub(r"\g<start>It sounds like", text)
    categories = ("certainty_rewritten",) if softened else safe.categories
    if words(text) > plan.max_words:
        text, action = cut(text, plan.max_words), "cut"
    return CheckedReply(text, action, categories)


def reply(client: OllamaClient, messages: list[dict[str, str]], plan: Plan, rules: SafetyRules,
          system: str | None = None, restricted: Sequence[str] = ()) -> CheckedReply:
    """Ask the model; ask once more if the draft is too long; never show an unchecked draft."""
    prompt = "\n\n".join(part for part in (system, fragment(plan)) if part)
    draft = client.chat(messages, system=prompt).text.strip()
    if words(draft) > plan.max_words:
        again = [*messages, {"role": "assistant", "content": draft}, {"role": "user", "content": _limit_line(plan)}]
        draft = client.chat(again, system=prompt).text.strip()
    return post_check(draft, plan, rules, restricted)


def words(text: str) -> int:
    return len(_WORD.findall(text))


def cut(text: str, limit: int) -> str:
    """At the last full sentence inside the limit, keeping line breaks; at a whole word if there is none."""
    ends = [m.end() for m in _SENTENCE_END.finditer(text)
            if not _NOT_AN_END.search(text[:m.end()]) and words(text[:m.end()]) <= limit]
    if ends:
        return text[:ends[-1]]
    last = list(_WORD.finditer(text))[limit - 1]
    return text[:last.end()]


def _limit_line(plan: Plan) -> str:
    return f"Reply in at most {plan.max_words} words."
