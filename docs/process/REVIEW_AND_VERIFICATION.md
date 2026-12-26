# Review and verification: the rule for every task

Set by Shashi on 2026-12-04. Applies to all current and future tasks. The task manager enforces it
(`project_runtime/manager.py`); this page explains it.

## The rules
1. **Independent review.** Every task (code, tests, docs, research) is reviewed by someone who did not do the work
   or write its tests: the `reviewer` agent or a registered human.
2. **Serious findings are fixed and reviewed again.** A review with open serious findings cannot pass. After a
   rejection, a pass is refused until the files that were rejected change; editing the file list is not a fix. A later
   change to those files, to the criteria or to the task's checks, or a reopen, voids the pass.
3. **Tested and verified.** At least one test run by the runner, every defined check passing on the current files
   (a result counts only for the exact check definition that produced it),
   and passing evidence for every acceptance criterion. An assignee's own statement never counts. A written
   confirmation of a criterion counts only for the files, wording and reopen count it was given for.
4. **UI and dashboard changes are looked at.** Work touching `project/page`, `project_runtime/dashboard.py` or
   `src/eq_ui` (or marked `ui`) needs an independent visual check that the change is visible and accurate.
5. **Final check after the final sync.** A finished UI task counts as a satisfied dependency (and opens a phase
   gate) only after the dashboard is synced and someone independent has looked at the published page. A later change
   to that task's files needs a new final check. Only the last final check counts, pass or fail: a rejection holds
   every finished UI task again. A new review or visual check of a task needs a new final check.
6. **Nothing early.** A task cannot complete while a dependency is open or reopened, and dependents cannot start
   until all of the above is done for what they depend on, and still holds: if a later change to a shared file voids
   an earlier task's evidence or review, its dependents are held again until it is re-checked and re-reviewed.
   Only reopening moves a task out of completed, and checks cannot be redefined on a finished task.
7. **Approvals cover only what was approved.** A task approval is tied to the criteria, the exact files and the
   reopen count. A change or a reopen needs a new approval: a finished task whose approved files changed stops
   counting until it is reopened and approved again.

## Which files a review covers (D-105, approved by Shashi, 2026-12-26)
Tests and reviews watch different things:
- **Tests** watch whatever the checks name, usually whole folders, and are re-run when anything there changes.
- A task's **review list** (`set-review-files <task> --file list.json --actor <name>`) names the code it changed, its
  own tests and the documents it produced. Files only, never folders. Code review, visual check and task approval are
  tied to the list and to the task's artifact files. A file only named by a check is not on it unless listed, so a
  shared test or design document another task edits does not reopen this one. The exception is a screen path
  (`project/page`, `project_runtime/dashboard.py`, `src/eq_ui`) named by a check: it is always covered. A listed file cannot be dropped while
  it exists. Whoever names the list cannot review the task. A changed list needs a new review.
- **The reviewer compares the list with what the task actually changed and fails the review if a file is missing.**
- A task with no list is reviewed as before, on everything its checks name, folders included.

**What this gives up:** if a later change breaks an older task without touching its listed files, only that task's
tests can catch it; nobody re-reviews the older task. The later change is still reviewed under its own task.

## Commands (`uv run python -m project_runtime ...`)
| Step | Command |
|---|---|
| Review | `code-review <task> --reviewer reviewer --ok yes|no --serious N --report <file>` |
| Visual check of a task's UI change | `visual-check <task> --reviewer reviewer --ok yes|no --report <file>` |
| Complete | `verify <task>` |
| After the dashboard sync | `dashboard-visual-check --reviewer reviewer --ok yes|no --snapshot project/dashboard.json --report <file>` |
| Is the dashboard fully verified? | `dashboard-status` (exit 0 only if yes) |

## Order for finishing a task
test -> review -> (fix -> review again) -> visual check if UI -> `verify` -> sync dashboard ->
`dashboard-visual-check` -> `refresh`. If the check or the refresh changed anything, sync and check once more,
until `dashboard-status` exits 0. Dashboard verification is not complete before that.

## Tasks finished before the rule
`project/policy.json` lists tasks that were already completed when the rule was adopted. They are shown as
"exempt", not as reviewed. Reopening one ends its exemption. An exempt task stops satisfying dependents if one of
its checks fails. Nothing may be added to that list later (a rule for people: the code does not enforce it).

## Limits (what the system cannot prove)
- A review or visual check is a written attestation. The system checks who recorded it and which files it was
  tied to, not how carefully it was done. "Serious" is the reviewer's judgement.
- Reviewer names are strings: an agent that ignores the rules could record a review under another name.
- A task's files are those its checks and artifacts name or have ever named. A file never named is not covered.
- A rejected visual check can be followed by a pass without a file change (what is shown may have changed).
- A reviewer's "not ok" on one criterion does not outvote a passing runner check; record it as a rejected code review.
- Any passing runner check counts as the test run, including a lint run or a script.
- UI work is detected by file path or the `ui` mark.
- A phase gate looks at the previous phase only, not at every phase before it.
- A former assignee can still confirm a criterion, and the assignee of a later-phase task can cancel an earlier
  task, which opens a phase gate.
- Adding an artifact to a finished task holds its dependents until it is reviewed again.
- Naming a file that changes constantly (for example `project/tasks.jsonl`) means the task never stays verified.
- A dashboard approval binds to the files as they are when an agent applies the inbox row.
