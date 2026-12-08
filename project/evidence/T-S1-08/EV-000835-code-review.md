# T-S1-08 re-review v3 (2026-12-08): REJECTED, 1 serious finding (S5, same class as S4)

183 egress/log tests pass with -W error, full suite 2603 passed, ruff clean. S4 spellings are fixed (access_token, refresh_token, client_secret, AWS_SECRET_ACCESS_KEY, db_password, secret_key, private_key, camelCase accessToken/apiKey/clientSecret/sessionToken, X-Auth-Token, x-amz-security-token, Cookie/Set-Cookie, URL user:password@, token counts survive). The non-serious items (isascii port, integer port required, purge, comment) are fixed.

## Private-IP rule (attacked)
Refused correctly: ::ffff:10.0.0.1, ::ffff:169.254.169.254, ::ffff:127.0.0.1, ::ffff:192.168.1.1, 6to4 2002:0a00:0001:: and 2002:a9fe:a9fe::, 64:ff9b:1::/48, CGNAT 100.64/10 (both ends), 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::, ULA fc00/fd00, fe80, ::, ::1, 0.0.0.0, multicast, 255.255.255.255, 192.0.0.1, 198.18/15, 240/4, Teredo, 169.254.169.254, fd00:ec2::254, bad strings.
Still remembered (non-serious): NAT64 `64:ff9b::a00:1` and `64:ff9b::a9fe:a9fe` (these map to 10.0.0.1 and 169.254.169.254 on a NAT64 network), IPv4-compatible `::10.0.0.1`, deprecated site-local `fec0::1`. Python's is_global says True for them. Reject 64:ff9b::/96, ::/96 and fec0::/10 explicitly (or reject any IPv6 whose embedded IPv4 is not global).

## Open serious
S5. Secrets still leak in quoted or encoded forms and through the token-count exemption:
 - JSON and dict-repr forms are not redacted at all: `{"token":"x"}`, `{"token": "x", "user": 1}`, `{'password': 'hunter2'}`, `"access_token":"abc"` (the closing quote between key and colon defeats the pattern). A logged OAuth response body or a logged dict is the most likely accident.
 - Percent-encoded separators: `token%3Dabc`, `password%3Dhunter2`, `access%5ftoken%3Dabc` are logged unchanged (`access%5Ftoken=abc` only loses the value).
 - Quoted multi-word values leak the rest: `secret: 'two words'` -> `<secret> words'`, `password="two words"` -> `<secret> words"`; `token => abc` -> `<secret> abc`.
 - The count exemption works by name, not by value: `secret_tokens=abc`, `my_tokens=abc123secret`, `refresh_tokens=...`, `auth_tokens=...` pass through because `*_tokens` is exempt. Exempt only when the value is a number.
 - Keys not matched: `passphrase=`, `pwd=`, `pass=`, `ssh_key=`, `encryption_key=`, `master_key=`, `signing_key=`, `jwt=`, `sid=`, `signature=`, `passw0rd=`, `api.key=`. Add at least passphrase, pwd, *_key for ssh/encryption/master/signing/auth, jwt, signature.
 Fix: allow an optional quote after the key (`["']?\s*[=:]\s*["']?`), redact a whole quoted value, decode `%3D`/`%3A`/`%22` before matching (or match them as separators), make the `_tokens` exemption depend on a numeric value, extend the key list, and add tests for these forms (current tests have none with JSON, quotes or encoding).

## Doc
Section 3 is honest about its limits; add that redaction is key-name based and cannot see a bare secret value with no key (apart from the key-shaped patterns).
