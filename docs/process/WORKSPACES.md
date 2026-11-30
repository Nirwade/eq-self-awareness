# Workspaces: where things go (main versus debugging)

Source: the EQ plan, "Separate Chat Workspaces". Approved by Shashi: pending (task T-S0-12).

## Main workspace
Step-by-step implementation, decisions and progress.
- Decisions: `docs/context/claude/DECISION_LOG.md` (numbered D-nnn, with who decided and the status).
- Progress: the task records in `project/` and the shared dashboard. Nothing about progress is written by hand elsewhere.
- Design changes: the design pack in `docs/design/`, with a revision note.
- Each work session ends with a summary file (template below) in `docs/process/summaries/`.

## Debugging workspace
Errors, doubts and troubleshooting, kept out of the implementation notes.
- Notes go in `docs/process/debug/<date>_<topic>.md` (created when needed), never in the decision log.
- A debugging note records: the symptom, what was tried, what the evidence showed, and the result. If the outcome changes a design or a decision, the main workspace gets one line that links to the note.
- Local technical diagnostics (failures, versions, timings, no personal content) are read with `eq-diag` once built (design file 10, section 9); they are not copied into notes with private content.
- A failing check is also a task event: use the task manager (`fail`, `block`, `note`) so the dashboard shows it.

## Session summary template
Copy to `docs/process/summaries/<date>_<topic>.md` at the end of a session.

```
# Session summary: <date>, <topic>
## Decisions made (with decision-log ids)
## Progress (task ids and their status, from the dashboard, not from memory)
## Evidence added (evidence ids or file paths)
## Open questions and what is waiting for a human
## Next actions (task ids)
```
