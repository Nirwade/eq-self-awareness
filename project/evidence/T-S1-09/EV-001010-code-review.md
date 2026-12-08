# T-S1-09 re-review v2 (2026-12-08): PASS, 0 serious, 3 non-serious

72 secret tests pass (-W error), full suite 2766 passed + 16 xfailed, ruff clean, repo scan clean.

## Round-1 items verified
1. Size limit: MAX_SECRET_BYTES = 1900 checked on UTF-8 bytes before any command. Real Keychain (dummy item, deleted afterwards, verified gone): 1900 ASCII, 1899 bytes of 3-byte characters and 950 two-byte characters round-trip; 1901 refused with "a secret must be text of 1 to 1900 bytes".
2. New patterns catch: Hugging Face, Stripe sk_/rk_live_, npm, PyPI, SendGrid, ya29., Slack webhook, URL password (8+ chars), Basic auth, unquoted env/export/YAML/ini lines (API_KEY=, SECRET_KEY=, export X_PAT=, `password: ...`, indented `db_password:`, CRLF lines), quoted JSON/TOML.
3. False alarms reduced: UUID, word, path, URL and `PASSWORD_MIN_LENGTH=12` assignments are no longer flagged.
4. Placeholder filter documented.

## Non-serious
1. ReDoS in the scanner, pattern "secret assigned in text" (`\b[\w.-]*(?:keyword)[\w.-]*...`; the pattern already existed in v1 and I did not time it then): cubic on a long unbroken run of [\w.-] characters with many keyword occurrences. 100 occurrences in 1.8 KB take 0.4 s, 200 in 2.6 KB take 2.3 s, 500 in 3.5 KB take 9.6 s, 3000 in 21 KB do not finish in minutes. Rare in real files (needs 100+ of secret/token/password/credential inside one hyphen/dot/underscore run, no spaces), but one such line in a committed file hangs CI. Fix as in logging.py: bound the prefix and suffix (`[\w.-]{0,100}`), and skip lines over, say, 20,000 characters or scan them in chunks; add a speed test with "secret-" * 30000.
2. Still missed: unquoted line with a trailing comment (`API_KEY=<32 chars>  # prod`, the new pattern requires the value to end the line), lowercase-and-letters-only values (`api_key=` + 30 lowercase letters, by design of the digit-or-capital rule), URL passwords shorter than 8, placeholder-containing real tokens (documented).
3. Remaining false alarms: values assigned to secret-like names that contain a digit or capital: `token: Refresh_Token_Rotation_Enabled_Flag`, `secretKeyName: MySecretKeyNameForTheService`, `api_key: YOUR_API_KEY_GOES_HERE_PLEASE`, `sha256_token: <64 hex>`, `token = "<40-hex sha>"`. The allow comment is the escape.
