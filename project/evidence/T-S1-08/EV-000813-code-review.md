# T-S1-08 re-review v2 (2026-12-08): REJECTED, 1 serious finding (small fix)

Ran probe_egress2.py (scratch stand-ins below the guard, fake clock), 147 tests (pass), ruff clean, full suite pass.

## Earlier findings: fixed and verified
S1 socket paths: sendmsg (positional address, with ancdata, plain subclass, subclass that overrides sendmsg) denied; gethostbyname, gethostbyname_ex, gethostbyaddr, getnameinfo, _socket.getaddrinfo, _socket.gethostbyname denied for unknown hosts; getfqdn, asyncio loop.getaddrinfo/open_connection/sock_connect and ssl connect denied; ports enforced at lookup and connect (80, 25 and other ports denied; service names resolved; unknown names denied). Remaining bypasses (C _socket.socket, pre-install method refs, ctypes, subprocess, uninstall) are now listed in doc section 3.
S2 revocation: removing an entry blocks its resolved IP at once; a re-added entry does not resurrect old resolutions; 5-minute TTL works; per-host resolution means removing one host does not drop another host's IP; hand-edited allow.json rows (IP host, wildcard, creator not person, 6 ports, bool/zero ports, garbage rows, corrupt file, non-list JSON) are dropped and logged or treated as empty; egress log hosts and schemes are sanitised; purpose is redacted.
S3: Authorization/Basic/Bearer/Digest header values, bare phone numbers, relative and private-folder paths, name@localhost are redacted; a raising __str__, bad format and bad args log "<log message unavailable>" and never raise; extra={} attributes are scrubbed through Logger.makeRecord (strings redacted, lists, dicts and objects replaced); LoggerAdapter extras too. Layer-1 shape checks work. Doc honestly says makeLogRecord and direct LogRecord() bypass, and that one lower-case word in a category field passes.

## Open serious
S4. Secret redaction misses the most common underscore-prefixed key names (acceptance 2: logs never hold secrets). The pattern `\b(?:api[_-]?key|token|secret|password|passwd)\b\s*[=:]\s*\S+` needs a word boundary before the word, and "_" is a word character, so these are logged unchanged:
 `access_token=abc123`, `refresh_token: abc123`, `client_secret=abc123`, `AWS_SECRET_ACCESS_KEY=abc123`, `db_password=hunter2`, `secret_key=abcdef12`, `private_key=abc`, `Cookie: session=abcdef0123456789`, `Set-Cookie: sid=abc123`, `password is hunter2`.
(`x-auth-token: abcdef` is caught.) Fix: match the key as a suffix of a name (`[A-Za-z0-9_-]*(?:token|secret|password|passwd|api[_-]?key|private[_-]?key|session|sid)[A-Za-z0-9_-]*\s*[=:]\s*\S+`), add `Cookie:`/`Set-Cookie:` to the header pattern, and add tests with these spellings (the current secret tests use only api_key=, password:, token=-style forms).

## Non-serious
- `_port_of("²")` (superscript digit: isdigit True, int() fails) raises ValueError out of the getaddrinfo wrapper instead of EgressDenied; use `text.isascii() and text.isdigit()`. Fails closed, no leak.
- connect/sendto with a non-int port (str "80", None) to an allowed resolved IP passes the guard (port treated as unknown). Real sockets raise TypeError for those, so no bypass, but it is fail-open by construction: deny when the port is not an int.
- An allowed host's answer is remembered even if it is a private, link-local or metadata address (10.x, 192.168.x, 169.254.169.254): DNS rebinding to the LAN is possible once the person allowed a host. Not in doc section 3. Refuse to remember non-global addresses or document it.
- `_resolved` never purges expired IPs; a comment in is_local_host says "::1%lo0 is not an address" but Python 3.12 accepts zone ids and connect to `::1%lo0` is allowed (correct, comment wrong).
- Cookie and URL credentials: `mongodb://user:pass@host` becomes `user:<email>/db` (password hidden by the email pattern, user name left).
