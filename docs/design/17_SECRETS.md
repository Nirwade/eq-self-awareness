# 17. Secrets handling (T-S1-09)

Status: written by Claude; checked by `tests/test_secrets.py`. Code: `src/eq_core/secrets.py`, `project_runtime/checks/secret_scan.py`. Policy source: file 10 section 4.

## 1. What it does
- Tokens and keys are stored in the **macOS login Keychain** using Apple's `security` program. No new dependency.
- The value is sent to `security -i` on **standard input** (a command line is visible to other programs through `ps`) and stored as hex text, so quotes and odd characters never need escaping.
- Reading gives a `Secret` object. Printing, formatting, logging or taking its repr shows `<secret>`; it cannot be pickled or copied. Only `.reveal()` returns the text.
- Names must start with a letter or digit and use `[A-Za-z0-9_.-]` (max 64). Every item uses the service prefix `eq.`, so this code cannot touch another program's Keychain items.
- A secret may be at most **1900 bytes** of UTF-8: `security -i` refuses a stdin line over about 4 KB and the hex form doubles the size (measured on the real Keychain: 2000 bytes worked, 2020 failed). A longer secret is refused with a clear error, never cut short; a large credential file needs another design.
- Errors name the item and an exit code, never the value, the command or the program's output.

## 2. CI secret scan
`project_runtime/checks/secret_scan.py` reads every tracked or new, non-ignored text file (not `data/`, which is ignored) and fails on GitHub, Hugging Face, Slack, AWS, Stripe, npm, PyPI, SendGrid and Google tokens, `sk-` keys, Slack webhooks, JSON web tokens, private-key blocks, `Bearer` and `Basic` headers, passwords inside URLs, and assignments such as `api_key = "..."`, `SECRET_KEY=...` (env), `db_password: ...` (YAML). An assigned value must contain a digit or capital letter, so plain words (`token_name = "authorization_code_flow"`) and UUIDs do not alarm. It prints file, line and kind, never the matched text. Obvious placeholders (`abcdefgh...`, `12345678`, "example", "fake") and lines marked `secret-scan: allow` pass. It runs as a CI step and in `ci_local.py` (which now requires it). The tests plant made-up tokens (built at run time) and check that the scan fails and does not print them.

## 3. Verified how
- Unit tests use a memory backend and a fake `security` program that records every argument and stdin line, proving the value is never in an argument.
- A manual run on the real Keychain (store, read back with quotes, backslash and non-ASCII, delete, delete again, read after delete) succeeded on 2026-12-08; the dummy item was removed. This is not a CI test, because a headless CI Keychain may be locked.

## 4. Not covered
- Code running as the same user can call `.reveal()` or run `security` itself. The Keychain is as strong as the Mac's login.
- Nothing yet reads a token to call a connector; that is T-S7. Nothing yet moves existing keys out of environment variables or files (none are in the repository; the scan checks that).
- The scan is a safety net (known gaps: Twilio and other less common token shapes; a real token containing a placeholder word such as `fake` or `example` passes) for accidents, not a defence against someone hiding a token on purpose (for example a token split over two lines, or one that contains an alphabet run).
- The first Keychain access may show a macOS prompt; it is left to macOS.
- Secrets in the **history** of git are not scanned, only the current files.
