"""Which feelings the person model holds as ongoing (design 32 section 2). Read only."""

from __future__ import annotations

from eq_person.model import Layer
from eq_person.service import PersonModel

FEELING_KEY = "recurring_feeling"


def confirmed_feelings(model: PersonModel) -> frozenset[str]:
    """Feelings in force now that the person confirmed and the promotion rule (spec 09 section 9) moved up."""
    return frozenset(c.value for c in model.active_claims(FEELING_KEY)
                     if c.user_confirmed and c.layer is not Layer.CURRENT and not c.transient and not c.context)
