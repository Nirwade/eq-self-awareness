# T-S1-08 re-review v4 (2026-12-08): PASS, 0 serious (non-serious items listed)

248 egress/log tests pass with -W error; full suite 2668 passed, 16 xfailed; ruff clean.
IPv6 refusals verified: 64:ff9b::/96 (also the public-looking 64:ff9b::808:808), ::/96, fec0::/10, ::ffff:10.0.0.1 are not remembered; 8.8.8.8, ::ffff:8.8.8.8 and a global IPv6 are.

## Redaction re-attack: now caught
YAML key: value (also quoted, lists, tab and newline after the separator), dict repr, json.dumps (also indent), f"{d=}", password='x' f-strings, URL query strings (?token=, &Token=, ?password=), single-encoded %3D/%22, headers dicts and tuple lists, Authorization/Cookie headers, env style (OPENAI_API_KEY=), nested dicts, escaped quotes, unterminated quotes, uppercase, nbsp separators, camelCase, user:pw@ in URLs; token counts survive only when the value is a number (`tokens=-5`, `tokens=[1,2,3]` are hidden).

## Real leaks left (all exotic or forms with no key; none is a common accident, so non-serious)
1. Double or triple percent-encoding: `token%253Dabc123` is decoded once to `token%3Dabc123` and stays. Fix: unquote in a bounded loop (3 rounds).
2. Form-encoded plus signs: `token+%3D+abc123` becomes `token+=+abc123`, unchanged. Fix: also treat `+` as space after decoding, or add `+` to the separator whitespace.
3. YAML block scalars and continuation lines: `secret: |\n  line1\n  line2` hides only the `|`; `token=abc\\\ncontinued` keeps the continuation.
4. CLI credentials: `curl -u dana:hunter2 https://h` is unchanged.
5. Lookalikes (Cyrillic o, fullwidth `ｔｏｋｅｎ`, fullwidth `＝`, zero-width space inside the key) are not matched. NFKC normalisation before matching would cover fullwidth; the rest is an attacker model, not an accident model.
6. Odd separators: `[token]=abc`, `token -> abc`, `token<TAB>abc` (no separator).
Documented limits (agree): prose ("my password is hunter2"), bare `key=abc` and `'key': '<short base64>'` (40+ character base64 and hex are caught by their own patterns), md5/uuid/short base64 values with no key, over-hiding of `secretary=`, `tokenizer=`, `password_hint=`.

## Robustness (non-serious, fix before wiring)
`_EMAIL` (`[\w.%+-]+@...`) is quadratic on a long run of local-part characters without an `@`: 40,000 chars of "a-" take 8.7 s and 90,000 chars of "a.b" take 14 s, on every log record in the process once install_redaction() is on. Cap the length scrubbed (for example truncate to 8,000 characters with a marker) or anchor the pattern (look for `@` first). Other patterns are linear.
Also redact() runs unquote() on the whole text, so `%20` in ordinary messages is altered in logs (harmless).
Doc: add items 1 to 6 to section 3 as known limits.
