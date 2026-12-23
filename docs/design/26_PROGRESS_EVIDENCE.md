# Project progress evidence (T-S2-13)

## What it is
When the person says an activity is finished, the system looks for evidence in a project folder they linked to it. Two states stay apart: `completion_claimed` (the person said so) and `completed`. Code: `src/eq_person/progress.py` (rules), `evidence.py` (judging), `git_read.py`, `github_fetch.py`, `progress_repo.py` (SQL), migration `0011_project_evidence.sql`.

## Shashi's decisions (2026-12-22)
- Sources: the local folder **and** GitHub.
- Evidence alone may set `completed` only when every item of the person's own done-list passes. Otherwise the gap is shown and the person is asked.

## Shashi's approval (2026-12-22)
Asked in the session and answered "Approve both": (1) GitHub is an allowed connector type, **read-only**: only the repository name and commit id are sent, only after the person adds `api.github.com` to the egress allow-list (D-074), grants `connect:github`, and says yes for that check; (2) `src/eq_person/git_read.py` (runs git, read-only) and `src/eq_person/github_fetch.py` (one GitHub GET) are added to the list of files allowed to start programs or use the network in `tests/test_egress_logs.py`. This adds to the connector types of D-080; file 10 itself is unchanged.

## Rules (each has a test in `tests/test_progress.py`)
1. **Only the person links a folder** and writes the done-list. A message can never name a folder.
2. **Permission per folder:** consent scope `project:<hash of the folder path>`. Without it nothing in the folder is read.
3. **Done-list items:** `checklist` (a Markdown file, every box ticked), `tests` (a saved JUnit XML report with no failures), `deployment` (a JSON file `{"commit": sha, "status": "success"}`), `ci` (GitHub check runs of the latest commit), `github_deployment` (newest deployment of the latest commit in each environment). Files must be inside the folder; links leading out are refused.
4. **`verified`** needs a claim, at least one item, every item passing, and no uncommitted change to tracked files. Anything missing, unreadable or unclear is a gap, never a pass, including a `.git` that cannot be read (worktrees and submodules therefore always ask). The database also refuses a check older than the claim.
5. **`confirmed`** needs the person, the latest question, and nothing said about the activity since it was asked. The database refuses `completed` without a claim and one of these two.
6. **Time:** a saved result must be newer than the latest commit; anything dated more than 5 minutes ahead proves nothing.
7. **Nothing from the project is run.** Git is only asked to read, with hooks, fsmonitor, signature checking and external diff off. Tests are never executed.
8. **GitHub** needs `api.github.com` on the egress allow-list (only the person adds it, D-074), the scope `connect:github` and the person's yes for that one check. Only the repository name and commit id are sent, to `api.github.com`, without following redirects. An optional token is read from `EQ_GITHUB_TOKEN` and is never stored or logged.
9. **Stored:** the folder path, repository name, done-list, and each check's codes and counts. No file contents or commit messages. Forgetting the activity blanks the link, in the live file and the backups.
10. A completed activity reopens only when the person names work still to do.

## Limits
- A report file is only compared by date with the latest commit; a report written by hand, or commit dates that were set back, would be believed. The person's own done-list is trusted.
- Untracked new files are not seen. A file that was only touched counts as changed (the person is then asked).
- Folders where `.git` is a file (worktrees, submodules) have no git evidence, so they are never verified, only confirmed by the person.
- Link the top folder of a repository: a subfolder has no `.git`, so uncommitted changes there are not checked.
- A hard-linked file is refused. A damaged repository can make a check wait up to 20 seconds per git command.
- Unlinking removes the path from the live file only; older backups keep it until the activity is forgotten.
- Skipped tests are not counted as failures; a report needs at least one test that ran.
- Nothing in the app calls this yet. There is no screen to link a folder or grant permission.
- GitHub was tested with a stand-in, not the real service.
