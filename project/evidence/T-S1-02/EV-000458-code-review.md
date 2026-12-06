# T-S1-02 independent review v8
pytest 1591 passed, 8 xfailed; ruff clean. Source unchanged since v7 (only two tests added). New tests read: delete write for another turn refused (match MemoryWrite.turn_id); text must match exactly (trailing/leading space and case variants refused).
Mutation (9 mutants on the check): caught: turn_id check limited to non-delete, limited to add, text strip/lstrip/rstrip/lower. Survived (non-serious test gaps, same pattern for other fields): key compared case-insensitively, key compared after strip, turn id compared after strip. Suggest the same one-line exact-match test for key and turn_id.
Everything else from v7 stands (probes, docs consistent).
## Verdict: PASS
Serious findings: none.
