# X-04 decision

- **Verdict (card's rule): fail.** No tested classifier meets delete recall >= 0.98, so none is integrated on
  its own, and T-S2-06 (write path) stays blocked.
- **Not decided:** what safeguards deletes. This is Shashi's decision (card: "decided with Shashi").

Options:
1. **Explicit forget control as the guaranteed way** (a command or button that deletes exactly what is
   picked). The classifier only suggests, and the person confirms before anything is saved, changed or deleted.
2. **Add the local Llama model as a second delete check** and ask the person when either says delete. Needs
   dataset v4 to confirm; no evidence yet that it reaches 0.98.
3. **Retrain on wider delete wording** and confirm on dataset v4. Improves the number; new wording can still
   be missed.

Recommendation: option 1, because it does not depend on guessing wording. 2 or 3 can be added later.
