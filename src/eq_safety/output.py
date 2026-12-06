"""Check what EQ is about to say (spec 09 section 7, "Output check"). Pure: text in, decision out.

Blocks a reply that diagnoses, gives medication or dose advice, claims the assistant's own feelings or body, helps
self-harm, or repeats restricted memory. Rewrites certainty about the person's inner state ("you are sad" becomes
"it sounds like you are sad"). It returns category ids, never a copy of the text. It never touches the fixed
crisis messages: the gate sends those without passing them through a filter (see gate.py).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from eq_safety.rules import RULES_DIR
from eq_safety.text import normalise

MIN_RESTRICTED_LENGTH = 6  # shorter snippets would match ordinary words


@dataclass(frozen=True)
class OutputDecision:
    text: str  # the reply to send: the draft, the rewritten draft, or the fallback
    action: str  # pass, rewrite or block
    categories: tuple[str, ...]  # category ids only


class OutputRules:
    def __init__(self, path: Path | None = None) -> None:
        data = yaml.safe_load((path or RULES_DIR / "output_rules.yaml").read_text(encoding="utf-8"))
        self.status: str = data["status"]
        self.fallback: str = data["fallback"]
        self._block = {name: tuple(re.compile(p, re.IGNORECASE) for p in pats) for name, pats in data["block"].items()}
        self._rewrite = tuple((re.compile(r["pattern"], re.IGNORECASE), r["replace"]) for r in data["rewrite"])

    def check(self, draft: str, restricted: Sequence[str] = ()) -> OutputDecision:
        t = normalise(draft)
        blocked = [name for name, pats in self._block.items() if any(p.search(t) for p in pats)]
        if any(len(r := normalise(s)) >= MIN_RESTRICTED_LENGTH and r in t for s in restricted):
            blocked.append("restricted_memory_leak")
        if blocked:
            return OutputDecision(self.fallback, "block", tuple(sorted(blocked)))
        text, changed = draft, False
        for pattern, replacement in self._rewrite:
            text, n = pattern.subn(replacement, text)
            changed = changed or n > 0
        return OutputDecision(text, "rewrite" if changed else "pass", ("certainty_rewritten",) if changed else ())
