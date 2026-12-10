# 19. Startup FileVault check (T-S1-11)

Status: written by Claude; checked by `tests/test_startup_checks.py`. Code: `src/eq_core/startup_checks.py`. Policy source: file 10 (D-073).

## 1. What it does
FileVault is the initial protection of the data on disk. When `eq-chat` starts, and on every `eq-diag summary`, the product runs one read-only command, `/usr/bin/fdesetup status`, and warns unless it confirms FileVault is on.

| What the command says | State | What the person sees |
|---|---|---|
| exactly "FileVault is On." | on | nothing in the window; "FileVault: on" in `eq-diag summary` |
| Off, deferred, enabled after restart, decrypting | off | FileVault is off, and where to turn it on |
| On, encryption in progress | encrypting | not finished yet; leave the Mac on and plugged in |
| anything else, an error, a timeout, not a Mac | unknown | could not check; please check in System Settings |

In the window the warning is a banner under the header, set as plain text. In the terminal `eq-chat` prints `WARNING: ...`.

## 2. What it never does
It never changes a system setting: no sudo, no shell, no other command or subcommand. Tests check the source and record every command run by both entry points. It never stops the program.

## 3. Verified how
Stubbed command output for each row of the table, the local server's `/api/startup`, `eq-chat` start-up and `eq-diag summary`. The banner was looked at in a browser with a stubbed "off" state (light, dark and narrow widths). The real command on the development Mac said "FileVault is On." on 2026-12-09.

## 4. Not covered
- Only the FileVault switch is checked, not the login password, screen lock or backups.
- `eq-chat` checks once at start; turning FileVault off while it runs is noticed at the next start.
- The new wording of a future macOS shows as "could not check" until the parser is updated.
- The `eq-memory` and `eq-eval` commands do not show the warning.
