"""A draft summary of several memories, by the local model. The person reads and edits it before anything is saved
(design 29, D-118)."""

from __future__ import annotations

import re
from collections.abc import Sequence

SYSTEM = (
    "You tidy a person's own notes into one note. Keep every fact and add nothing: no place, time, cause, feeling, "
    "plan or link between facts that the notes do not state. Write in the first person, in plain short sentences. "
    "Keep every name. Reply with the note only."
)
# One worked example: with the instruction alone the model linked unrelated notes and made things up.
EXAMPLE = [
    {"role": "user", "content": "Notes:\n- My aunt Rosa bakes bread.\n- I moved in April.\n"
                                "- My aunt Rosa sells the bread."},
    {"role": "assistant", "content": "My aunt Rosa bakes bread and sells it. I moved in April."},
]
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")
_WORD = re.compile(r"[^\W\d_]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def draft(client, texts: Sequence[str]) -> str:
    notes = "\n".join(f"- {t}" for t in texts)
    return client.chat([*EXAMPLE, {"role": "user", "content": f"Notes:\n{notes}"}], system=SYSTEM).text.strip()


def unsupported(draft_text: str, texts: Sequence[str]) -> list[str]:
    """Numbers, and capitalised words that do not start a sentence, that are in none of the notes. A warning only: it
    cannot tell whether the rest is true."""
    joined = " ".join(texts)
    numbers, words = set(_NUMBER.findall(joined)), {w.lower() for w in _WORD.findall(joined)}
    found = dict.fromkeys(n for n in _NUMBER.findall(draft_text) if n not in numbers)
    for sentence in _SENTENCE.split(draft_text):
        for word in _WORD.findall(sentence)[1:]:
            if len(word) > 1 and word[0].isupper() and word.lower() not in words:
                found[word] = None
    return list(found)
