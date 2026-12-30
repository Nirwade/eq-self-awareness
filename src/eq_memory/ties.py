"""Which memories say the same fact, so that deleting one does not leave it behind in another (design 29).

A tie is `(kind, kept_id, other_id)`: a merge (kept memory, copy) or a summary (summary, one original). An undone merge
or summary is not a tie. No store and no words here, only ids.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

Tie = tuple[str, str, str]


def _grow(ties: Sequence[Tie], found: set[str], *, down: bool) -> set[str]:
    """`down` follows a summary to its originals. Without it, an original takes the summary made from it."""
    changed = True
    while changed:
        before = len(found)
        for kind, kept, other in ties:
            if kind == "merged" and (kept in found or other in found):
                found |= {kept, other}
            elif kind == "summary" and down and kept in found:
                found.add(other)
            elif kind == "summary" and not down and other in found:
                found.add(kept)
        changed = len(found) != before
    return found


def asked_for(ties: Sequence[Tie], ids: Iterable[str]) -> set[str]:
    """What the person means when they pick `ids`: them, their copies, and the originals of a summary among them."""
    return _grow(ties, set(ids), down=True)


def built_from(ties: Sequence[Tie], ids: Iterable[str]) -> set[str]:
    """`ids` plus the copies and the summaries that cannot stay once they go. A summary's other originals stay."""
    return _grow(ties, set(ids), down=False)


def goes_with(ties: Sequence[Tie], ids: Iterable[str]) -> set[str]:
    """Everything deleted when `ids` are deleted."""
    return built_from(ties, asked_for(ties, ids))
