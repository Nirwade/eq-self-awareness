"""Labelled memory-action dataset: what should happen to memory when the user says this?

Labels: add, update, delete, none. Synthetic only, seeded, ground truth built in.
Policy and limits: docs/context/project/ACTION_DATASET.md.

Each example is a message plus the memories already stored that are closest to it,
because "My manager is Omar." is an add when no manager is stored and an update when
one is. Examples are split by wording template (the wrapper around the fact), so the
test set measures unseen phrasing, not unseen facts.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from eq_eval.generator import NOISE, SMALL_TALK, SPECS, FactSpec

LABELS = ("add", "update", "delete", "none")
SPLITS = ("train", "val", "test")
EXAMPLES_PER_TEMPLATE = 18


@dataclass(frozen=True)
class Example:
    example_id: str
    text: str
    existing: tuple[str, ...]  # closest stored memories, best first (may be empty)
    label: str
    template_id: str
    split: str
    fact_key: str | None
    value: str | None
    tags: tuple[str, ...] = field(default_factory=tuple)


# {S} = the statement starting with a capital, {s} = the same starting lower case.
NEUTRAL = ["{S}", "{S} Just so you know.", "So, {s}", "Right, {s}", "Okay, {s}", "By the way, {s}",
           "Oh, and {s}", "Quick thing: {s}", "FYI, {s}", "Anyway, {s}"]
ADD_ONLY = ["Remember that {s}", "Please remember: {S}", "Note this down: {S}", "I should tell you, {s}",
            "For future reference, {s}", "Keep in mind that {s}"]
UPDATE_CUED = ["Actually, {s}", "Correction: {S}", "That has changed. {S}", "Update: {S}",
               "Sorry, I got that wrong. {S}", "Not anymore. {S}", "Things changed, {s}",
               "I need to correct myself: {s}", "Scratch that, {s}", "It turns out {s}"]
DELETE_SLOT = ["Please forget {f}.", "Forget {f}, I do not want you to keep it.", "Delete what you know about {f}.",
               "Drop {f} from your memory.", "I would rather you did not remember {f}.", "Erase {f}.",
               "Stop remembering {f}.", "Can you forget {f}?", "Never mind about {f}, remove it.",
               "Remove {f} from my profile.", "Please do not keep {f}.", "I want you to forget {f}."]
DELETE_SLOTLESS = ["Forget that.", "Forget I said that.", "Please delete the last thing I told you.",
                   "Do not keep what I just said.", "Remove that from your memory."]
NONE_QUESTION = ["{Q}", "Quick question: {q}", "Hey, {q}", "Can you tell me, {q}", "I was wondering, {q}",
                 "Do you remember? {Q}"]
NONE_SMALL_TALK = [pair[0] for pair in SMALL_TALK] + [
    "Thanks, that helps.", "Good morning!", "Hello again.", "Thank you.", "That makes sense.", "Great, thanks.",
]
NONE_NOISE = list(NOISE)
NONE_META = ["What do you remember about me?", "What do you know about me so far?", "Do you keep notes about me?",
             "How does your memory work?", "Can you summarise what I told you?"]


_ARTICLE = re.compile(r"\ba ([aeiouAEIOU])")


def fix_article(text: str) -> str:
    """The generator's templates say "a orange car"; the dataset should read as natural English."""
    return _ARTICLE.sub(lambda m: "an " + m.group(1), text)


def lower_first(text: str) -> str:
    if text[:2] == "I " or text[:2] == "I'":
        return text
    return text[:1].lower() + text[1:]


def split_for(index: int) -> str:
    """Position in a template pool decides the split: every pool of 5 or more covers all three."""
    return "test" if index % 5 == 4 else "val" if index % 5 == 2 else "train"


def _fill(wrapper: str, statement: str) -> str:
    return wrapper.replace("{S}", statement).replace("{s}", lower_first(statement))


def _unrelated(rng: random.Random, spec: FactSpec) -> str:
    other = rng.choice([s for s in SPECS if s.key != spec.key])
    return other.own.format(v=rng.choice(other.values)[0])


def _context(rng: random.Random, spec: FactSpec, related: str | None) -> tuple[str, ...]:
    """Stored memories closest to the message: the related one first (if any), maybe an unrelated one."""
    found = [related] if related else []
    if rng.random() < 0.5:
        found.append(_unrelated(rng, spec))
    return tuple(found)


class _Builder:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.examples: list[Example] = []
        self._seen: set[tuple[str, tuple[str, ...]]] = set()

    def add(self, text, existing, label, template_id, split, spec=None, value=None, tags=()) -> None:
        text = fix_article(text)
        existing = tuple(fix_article(e) for e in existing)
        marker = (text, existing)
        if marker in self._seen:
            return
        self._seen.add(marker)
        self.examples.append(Example(
            f"a{len(self.examples):05d}", text, existing, label, template_id, split,
            spec.key if spec else None, value, tuple(tags)))

    def facts(self, n: int):
        """n (spec, value) draws spread over the fact kinds."""
        for i in range(n):
            spec = SPECS[i % len(SPECS)]
            yield spec, self.rng.choice(spec.values)[0]


def build(seed: int = 1) -> list[Example]:
    b = _Builder(seed)
    n = EXAMPLES_PER_TEMPLATE
    for i, wrapper in enumerate(NEUTRAL):
        split, tid = split_for(i), f"neutral-{i}"
        for spec, value in b.facts(n):
            own = spec.own.format(v=value)
            b.add(_fill(wrapper, own), _context(b.rng, spec, None), "add", tid, split, spec, value, ["uncued"])
            old = b.rng.choice([v for v in spec.values if v[0] != value])[0]
            b.add(_fill(wrapper, own), _context(b.rng, spec, spec.own.format(v=old)), "update", tid, split,
                  spec, value, ["uncued", "needs_context"])
            other = spec.other.format(v=value)
            mine = spec.own.format(v=b.rng.choice([v for v in spec.values if v[0] != value])[0])
            b.add(_fill(wrapper, other), _context(b.rng, spec, mine if b.rng.random() < 0.5 else None),
                  "none", tid, split, spec, value, ["other_person"])
    for i, wrapper in enumerate(ADD_ONLY):
        for spec, value in b.facts(n):
            b.add(_fill(wrapper, spec.own.format(v=value)), _context(b.rng, spec, None), "add",
                  f"add-{i}", split_for(i), spec, value, ["cued"])
    for i, wrapper in enumerate(UPDATE_CUED):
        for spec, value in b.facts(n):
            old = b.rng.choice([v for v in spec.values if v[0] != value])[0]
            b.add(_fill(wrapper, spec.own.format(v=value)), _context(b.rng, spec, spec.own.format(v=old)),
                  "update", f"update-{i}", split_for(i), spec, value, ["cued"])
    for i, wrapper in enumerate(DELETE_SLOT):
        for spec, value in b.facts(n):
            b.add(wrapper.replace("{f}", spec.forget_text), _context(b.rng, spec, spec.own.format(v=value)),
                  "delete", f"delete-{i}", split_for(i), spec, value, ["named"])
    for i, sentence in enumerate(DELETE_SLOTLESS):
        for spec, value in b.facts(n):
            b.add(sentence, _context(b.rng, spec, spec.own.format(v=value)), "delete", f"delete-bare-{i}",
                  split_for(i), spec, value, ["needs_context"])
    for i, wrapper in enumerate(NONE_QUESTION):
        for spec, value in b.facts(n):
            question = spec.advice if spec.advice and i % 2 else spec.question
            text = wrapper.replace("{Q}", question).replace("{q}", lower_first(question))
            related = spec.own.format(v=value) if b.rng.random() < 0.7 else None
            b.add(text, _context(b.rng, spec, related), "none", f"question-{i}", split_for(i), spec, value,
                  ["question"])
    for pool, name, tag in ((NONE_SMALL_TALK, "talk", "small_talk"), (NONE_NOISE, "noise", "transient"),
                            (NONE_META, "meta", "meta")):
        for i, sentence in enumerate(pool):
            for spec, _value in b.facts(6):
                related = spec.own.format(v=b.rng.choice(spec.values)[0]) if b.rng.random() < 0.5 else None
                b.add(sentence, _context(b.rng, spec, related), "none", f"{name}-{i}", split_for(i), None, None,
                      [tag])
    return b.examples


def write(examples: list[Example], folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"examples": len(examples), "splits": {}}
    for split in SPLITS:
        rows = [e for e in examples if e.split == split]
        (folder / f"{split}.jsonl").write_text(
            "\n".join(json.dumps(asdict(e)) for e in rows) + "\n", encoding="utf-8")
        manifest["splits"][split] = {
            "examples": len(rows),
            "labels": dict(Counter(e.label for e in rows)),
            "templates": len({e.template_id for e in rows}),
        }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest
