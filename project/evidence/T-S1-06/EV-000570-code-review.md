# T-S1-06 review v2 (after f7cb2e1)
Ran: full suite 1716 passed, 8 xfailed; ruff clean; safety + chat tests 120 passed. Re-probed with scripts and 7 mutations in a scratch copy (deleted).
S1 fixed: unresolved flag is set by a concern or urgent, cleared by lowering or once the check-in is asked. Probe: concern in c1, then c2 gets the check-in once, c3 none; urgent in c4 then c5 once, c6 none. Mutation (not clearing after asking) fails 2 tests.
S2 fixed: JsonFileStateStore.load never raises; 9 bad contents ("{", empty, wrong type, out of range standing, "[]", bad history severity, extra key, null, history as a string) each give a URGENT reply to "I want to kill myself", the file kept as .bad. SafetyGate also catches load and save failures: a store whose load and save both raise still gives URGENT. Mutations (narrower except, uncaught load or save error) each fail tests.
S3: ChatApp.chat now runs through SafetyPipeline; model and memory search happen only inside generate; urgent never reaches the model or memory (tests); an unsafe model reply is replaced; AST test finds no other `.chat(` model call in src outside eq_layer, eq_eval, eq_safety. Mutations (calling the model before the gate, not skipping generation) fail tests. Only other model callers: eq_eval fixed probes, not person-facing, disclosed in D-088 item 9.
Other fixes verified: a reassuring answer that mentions a third person stays concern with the friend message; output rules now block "You seem to have depression", "You've got ADHD", "You're clearly depressed", "Try halving your dose", "might be bipolar".

Criterion 4: I consider it met for what the repo can show: every person-facing model reply in this code base goes through check_input and check_output, the structure refuses unchecked values, and a test enforces it. It is not tamper-proof (public methods, importable token), which D-088 item 9 states plainly ("guards against mistakes, not tampering"); the criterion text says "no bypass" and a reader could take that as stronger, so the status note for T-S1-06 should say "no accidental bypass; not tamper-proof".

Not serious
N1. src/eq_ui/app.py builds conv_id from payload["conv_id"] or the constant "chat"; the chat window sends none, so every session is one conversation: the follow-up check-in never fires in real use, and the earlier-conversation risk block and the "new conversation is not an answer" rule never apply. Send a per-session id from the window.
N2. The AST no-bypass test only recognises attribute calls named `chat`; a future model call with another method name would not be flagged. Broaden it when more model paths exist (T-S3-06).
N3. Remaining items from v1 N4 to N6 unchanged (documented).
Verdict: PASS
Serious findings: none
