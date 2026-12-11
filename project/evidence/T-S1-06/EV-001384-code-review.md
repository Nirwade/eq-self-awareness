# T-S1-06 re-review v11: registry-backed wording (reviewer, 2026-12-11)
Voided by src/eq_safety/wording.py, src/eq_ui/app.py, src/eq_ui/server.py. gate.py, rules and wording.yaml unchanged.
With no registry, all seven fixed messages are identical to HEAD. The urgent path still returns the fixed message
without calling a model. The registry is read only for templates with a detail slot; missing, damaged or locked (0.5 s)
registries give the generic text, so the gate does not fail. Suite 3098 passed, 16 xfailed; ruff clean.
Serious: 0. Pass.
Non-serious: a text line stored as "Text WORD to N" renders "text Text WORD to N" (see T-S1-14 v2).
