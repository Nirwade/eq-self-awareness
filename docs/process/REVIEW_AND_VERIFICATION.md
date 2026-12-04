# Review and verification: the rule for every task

Set by Shashi on 2026-12-04. Applies to all current and future tasks. The task manager enforces it
(`project_runtime/manager.py`); this page explains it.

## The rules
1. **Independent review.** Every task (code, tests, docs, research) is reviewed by someone who did not do the work
   or write its tests: the `reviewer` agent or a registered human.
2. **Serious findings are fixed and reviewed again.** A review with open serious findings cannot pass. After a
   rejection, a pass is refused until the reviewed files change. Any later change to those files voids the pass.
3. **Tested and verified.** At least one fresh passing test run by the runner, and passing evidence for every
   acceptance criterion. An assignee's own statement never counts.
4. **UI and dashboard changes are looked at.** Work touching `project/page`, `project_runtime/dashboard.py` or
   `src/eq_ui` (or marked `ui`) needs an independent visual check that the change is visible and accurate.
5. **Final check after the final sync.** A finished UI task counts as a satisfied dependency (and opens a phase
   gate) only after the dashboard is synced and someone independent has looked at the published page.
6. **Nothing early.** A task cannot complete while a dependency is open or reopened, and dependents cannot start
   until all of the above is done for what they depend on.
7. **Approvals cover only what was approved.** A task approval is tied to the criteria, the exact files and the
   reopen count. A change or a reopen needs a new approval.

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
"exempt", not as reviewed. Reopening one ends its exemption. Nothing may be added to that list later.

## Limits (what the system cannot prove)
- A review or visual check is a written attestation. The system checks who recorded it and which files it was
  tied to, not how carefully it was done. "Serious" is the reviewer's judgement.
- Reviewer names are strings: an agent that ignores the rules could record a review under another name.
- A task's files are those named by its checks and artifacts. A file named in neither is not covered.
- UI work is detected by file path or the `ui` mark.
- A dashboard approval binds to the files as they are when an agent applies the inbox row.
