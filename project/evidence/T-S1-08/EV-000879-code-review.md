# T-S1-08 re-review v6 (2026-12-08): PASS, 0 serious

ReDoS fix verified. With prefix and suffix bounded at {0,100}, redact() on 90,000 to 900,000 characters of "secret-", "token.", "password-", "a.secret", "api_key-", "pass-", "sid", "jwt." takes 0.01 to 0.5 s (linear; before: 26 to 34 s at 84 to 108 KB). Normal keys still redacted: `my_service_api_key=abc123`, `{'token': 'x'}`, `token=abc`; counts (`tokens=5`, `prompt_tokens=116`) survive; a 150-character prefix before `_token=abc123` is still hidden (the long-run patterns catch the prefix and the key pattern catches the value).
270+ tests: 274 egress/log tests pass with -W error; full suite 2694 passed, 16 xfailed; ruff clean.
Non-serious, unchanged: documented limits from rounds 3 to 5.
