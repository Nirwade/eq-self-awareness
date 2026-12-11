# T-S1-14 re-review v4: wording approval (reviewer, 2026-12-11): PASS, 0 serious
Change: resource_notes.yaml header and status to approved_for_personal_use (four phrases unchanged), AP-00008 added,
doc 22 updated, tests pin the notes file hash and the generic text, checks now cover criteria 0, 1, 3.
Verified: file sha256 equals the value in AP-00008 and in the test (68e7a490...). The pinned generic text matches what
Wording() renders; the two messages not pinned (ambiguous question, follow-up) have no slots and come straight from
wording.yaml, which is unchanged. The approval is relayed in AP-00008; I did not see the chat.
Suite 3105 passed, 16 xfailed; ruff clean.
Non-serious: in doc 22 the paragraph about the chat window showing unreviewed seed entries now sits under "Text when
there is no entry"; it belongs under "Extra words". Criterion 2 stays open until T-S1-13.
