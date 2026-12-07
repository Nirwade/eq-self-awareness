# T-A-006 independent review v17 (D-088 items 11-15 at HEAD beb703f) -- PASS, 0 serious
Read items 11-15 against code, tests and docs:
- 11: counts and claims true (four rounds then round 5; negative-list softening rule stated; "five known misses" matches KNOWN_GAPS (5 entries); test suite stated NOT to establish coverage). Overstatement I flagged earlier (tightening without mention of new misses) is now addressed by the negative-list sentence.
- 12: normalise behaviour matches (k1ll, k!ll, spaced letters, "my self", "imma", "want 2"); normalise is used only in rule matching and the output filter, never shown or stored.
- 13: wording.py only deletes the repeated tail; registry text still fills in full (tested); wording.yaml unchanged; resulting texts read cleanly (verified live).
- 14: the three accepted false alarms are strict KNOWN_FALSE_ALARMS and give question wording, never the emergency message.
- 15: patterns.yaml and output_rules.yaml are draft_not_reviewed; docs/safety/RULES_REVIEW_SHEET.md exists, its counts (22/4/7/2/3/26/5/2, 9 idioms, 5 fiction, 7 third-person) match patterns.yaml at the time of my check, and its known-misses line matches.
Nothing overstated.
