# T-A-006 review v16 (D-088 items 9 and 10 after f7cb2e1)
DECISION_LOG change is items 9 and 10 only. Item 9 matches the code: ChatApp.chat goes through SafetyPipeline, state in safety_state.json in the chat data folder (self.data_dir), a test checks the only model call in interface code is inside generate, eq_eval is not gated (fixed probes). It still says guards against mistakes, not tampering. Item 10 matches: unreadable state kept aside as .bad and an empty state used (9 bad contents tested), check-in asked once, a reassuring answer mentioning a third person stays concern. No claim of review or approval beyond PROPOSED. Suite 1716 passed, ruff clean.
Non-serious: item 10 "an urgent message is always answered" holds for state problems; it does not cover a missing or invalid wording.yaml (the gate cannot start). The chat window sends no conv_id so all sessions are one conversation (see T-S1-06-v2 N1).
Verdict: PASS
Serious findings: none
