# T-S1-08 re-review v5 (2026-12-08): PASS, 0 serious (one robustness item to fix before wiring)

270 egress/log tests pass with -W error; full suite 2690 passed, 16 xfailed; ruff clean.

## Round-4 items verified fixed
Double and triple percent-encoding (`token%253Dabc123`, `token%25253Dabc123`), `token+%3D+abc123`, fullwidth key and fullwidth `=`, `[token]=abc`, `token -> abc`, `curl -u / --user / -u=` credentials, `%3D5` counts, bounded email regex (200k-char runs of "a-", "a.b", "a@" now 0.14 s). Five-times-encoded input is only decoded three times (`token%2525253Dabc123` stays as `token%3Dabc123`): a documented-limit class, not an accident.
Remaining, accepted as documented limits: `mysql -uroot -phunter2`, `wget --http-password=hunter2` keeps `--http-user=dana`, prose, keyless values, YAML block scalars, tab-only separators.

## New finding (non-serious, but fix before the guard is wired): ReDoS in `_SECRET_KEY`
`[\w.-]*KEYWORD[\w.-]*` is quadratic on a long unbroken run of key characters that contains many keywords. Measured through `redact()`:
 - `"secret-" * 3000` (21 KB) 1.7 s; 7,000 repeats (42 KB) 6.7 s; 14,000 repeats (84 KB) 26.6 s
 - `"token." * 12000` (72 KB) 21.5 s; `"password-" * 12000` (108 KB) 33.6 s
Every log record in the process goes through this once install_redaction() is on, so a large slug-like string that happens to contain keywords would stall the log call. Realistic trigger is rare (a long run of letters, dots and hyphens with no space and many occurrences of secret, token or password), hence non-serious, but the new speed test does not cover it (it only tried "a-", "a.b", "a@" shapes). Fix: bound the prefix and suffix (`[\w.-]{0,60}KEYWORD[\w.-]{0,60}`) or use an atomic or possessive form, and/or cap the text length that is scrubbed (for example 8,000 characters then a marker). Add a speed test with `"secret-" * 30000`.
