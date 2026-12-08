# T-S1-08 independent review v1 (2026-12-08): REJECTED, 3 serious findings

Method: read egress.py, logging.py, the 79 tests and doc 16 against file 10 sections 1 and 5; ran 79 tests (pass), ruff (clean), full suite (2499 passed, 16 xfailed); wrote an attack probe (probe_egress.py in this folder) and ran it. The guard is not wired anywhere (grep: only egress.py and logging.py mention it), as doc section 3 says.

## Serious

S1. Socket-level guard has unguarded network paths, so acceptance 0 ("only localhost network calls allowed") and the doc claim "a denied call raises EgressDenied before any packet" are false for them. With enforce() on, these all passed through (a stand-in below recorded them):
 - `socket.socket.sendmsg([b"x"], [], 0, ("8.8.8.8", 53))` reaches the real sendmsg (a UDP packet to any host). Only sendto is patched.
 - `socket.gethostbyname("example.com")`, `gethostbyname_ex`, `gethostbyaddr`: DNS queries leave the machine for any name (DNS exfiltration of arbitrary labels). Only getaddrinfo is patched.
 - `socket.getaddrinfo(None, 80)` is not checked (harmless alone) and `_socket.getaddrinfo(...)` / `_socket.socket().connect(("8.8.8.8", 53))` are not guarded at all, because the patch sets attributes on the Python subclass `socket.socket`, not on `_socket.socket`. A socket created before install and a bound method taken before install (`bound = s.connect`) also bypass.
 - Port and scheme are not checked at socket level: once a host is allowed, any port and protocol to it (e.g. port 25) is allowed, although docs say "https only". Only check_url enforces https.
 Doc section 3 lists none of these. Fix: also patch sendmsg, gethostbyname, gethostbyname_ex, gethostbyaddr (and _socket.* or patch at the C-class level where possible), check the port (443 only for allow-list entries) in connect, add tests for each path, and list what remains unguarded (C-level _socket, ctypes, subprocess, other processes, uninstall() being callable by any code).

S2. Removing an allow-list entry does not revoke access. `_resolved` (IPs an allowed host resolved to) only grows. Probe: after `remove_entry("shared.example.com")` the IP is still allowed (`_check_ip` True) for the life of the process, for any port and for any other tenant on a shared IP (CDN or shared hosting). The person's control (add, log, remove) is therefore not real. Not mentioned in doc section 3. Fix: record resolved IPs per host, drop them on removal, expire them (TTL), restrict to the port, add a test that removal blocks the previously resolved IP; document the shared-IP limit. Also: entries loaded from allow.json are neither validated nor logged (a hand-edited file with host "8.8.8.8" is allowed by check_host); validate on load and log "loaded".

S3. Log policy (acceptance 2) leaks and can crash:
 - `Authorization: Basic dXNlcjpwYXNz` is redacted only to `<secret> dXNlcjpwYXNz`: the credential itself stays in the log.
 - `logging.info(obj)` where `str(obj)` raises: the scrubbing factory's fallback `str(record.msg)` raises inside the log call, so the exception (whose text contained the secret in my probe) propagates to the caller and logging crashes. A safety net must never raise.
 - `extra={...}` attributes are kept untouched on the record (a JSON formatter that dumps `record.__dict__` would leak them) and `logging.makeLogRecord` bypasses the factory; neither is documented.
 - Not redacted: a bare 10-digit phone number (`4155552671`), relative or `~` private paths (`data/private/diary.txt`, `~/diary.txt`; file 10 says hash private paths), `dana@localhost`.
 - Layer 1 claim: a value passes if it is one token of letters, digits, `_ . : -` up to 80 characters. So `reason=Dana`, `status=DanaSmith`, `x_id=I-am-sad-today-and-my-sister-fought` and `message_hash=i_quit_my_job_today` all pass and are logged. Names and hyphenated text go through; the redaction test only uses text with spaces. Fix: for free-looking fields require an enum or hex/uuid-like shape, or document that layer 1 cannot stop one-token text.
 - Egress log rows: `host` and `scheme` are unsanitised strings (a host `sk-...example.com` or a scheme `sk-...` is logged as is; `check_host` with arbitrary text logs it up to 253 characters). Validate the host against a DNS/IP shape or log a hash.

## Non-serious
- URL parsing: `http://evil.com\@localhost` is ALLOWED (urlsplit takes `evil.com\` as userinfo; WHATWG-style clients treat the backslash as a slash and would go to evil.com). `http://127.0.0.1%00.evil.com` and `127.0.0.1%anything` are allowed because the zone-id split accepts any text after `%` for IPv4 as well. Neither reaches a socket by itself (the socket layer decides), but check_url / require_url are the advertised API. Reject backslash, `%`, control characters; accept a zone id only on IPv6. Tests do not cover backslash, zone ids, %00, sendmsg, gethostbyname or removal-revokes.
- Not exploitable: unicode and fullwidth hosts, IDN/punycode, trailing dots (`localhost..` denied), %-encoded localhost, `0.0.0.0`, `::`, octal/hex/int IPv4, `[[::1]]`, bytes hosts, `localhost.evil.com`, `localhost@evil.com`, `evil.com#@localhost`, ipv4-mapped non-loopback: all denied. `::ffff:127.0.0.1` allowed (it is loopback). AF_UNIX allowed by design.
- `guard.log` grows without bound; allow-list file is written non-atomically; a corrupt allow.json crashes the constructor.
- "Only the person adds" is a convention (any code can pass "person" or call uninstall()); doc says so for the first, not the second.
- The source-scan test is a tripwire only: it does not see `urllib3`, `ssl`, `asyncio`, `subprocess`, `from socket import`.

## Do the tests test the claims
Mostly yes (not tautologies): the socket tests use a stand-in below the guard and assert it was never reached; the redaction tests use canaries. The gaps are exactly the findings above. test_policy_in_file_10 checks substrings of the doc, which is a doc-drift check, not code enforcement.
Doc 16 section 3 correctly says the guard is not wired into eq_layer/llm.py or eq_ui/server.py (verified: neither imports it), but is incomplete (see S1, S2, S3).
