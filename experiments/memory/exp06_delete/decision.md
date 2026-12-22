# EXP-06 decision

**Rule (file 06, file 11):** any residual hit fails; fix before anything else ships.

1. First run (`result-v1.json`): **fail**. Removed conversation text stayed in backups.
2. Fix applied, rerun (`result-v4.json`): **pass**, 96 of 96 cases, no residual hit.
   Repeated for ongoing activities (`result-v5.json`, decides now): **pass**, 126 of 126. Deletion may stay as built.
3. Still open for the person to decide later: whether deleting a memory should also erase the turn it came from.
4. Repeat this experiment whenever a new place that holds text is added (graph, summaries, training manifest).
