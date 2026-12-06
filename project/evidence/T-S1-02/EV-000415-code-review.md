# T-S1-02 independent review v6
pytest 1574 passed, 8 xfailed; ruff clean. Source and docs unchanged since v5 (only tests/test_messages.py gained two tests). New tests read and judged: the writes-validation test checks a subclassed MemoryWrite (which would pass if the type check were isinstance), a generator, a set, a string and None are refused with an error naming "writes", and a tuple is accepted; the update test accepts both update and add.
Mutation (9 mutants on check_newly_stored): all caught: isinstance for exact type, list/tuple restriction removed, update excluded, add excluded, list only (tuple refused), set allowed, other message types accepted, error text changed, delete counted as a write.
Remaining non-serious (unchanged, documented): duplicate ids; no comparison of write content with the item; trusts the caller's writes for "this turn".
Effect on others: T-S1-01 (src other than messages.py unchanged, test-only change to T-S1-02's file) and T-A-006 (docs byte-identical to v5) are not affected by this change.
## Verdict: PASS
Serious findings: none.
