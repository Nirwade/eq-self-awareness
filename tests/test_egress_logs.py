"""Egress guard and log policy (T-S1-08): default deny, person-only allow-list, redaction, canaries, file 10 policy."""

import _socket
import json
import logging
import socket
import threading
from pathlib import Path

import pytest

from eq_core import egress
from eq_core import logging as eqlog
from eq_core.clock import FixedClock
from eq_core.egress import AllowListError, EgressDenied, EgressGuard, enforce

DOC10 = Path(__file__).resolve().parent.parent / "docs" / "design" / "10_SECURITY_PRIVACY.md"


@pytest.fixture
def guard(tmp_path):
    return EgressGuard(tmp_path / "allow.json", tmp_path / "egress.jsonl", FixedClock(5000))


@pytest.fixture(autouse=True)
def _clean():
    yield
    egress.uninstall()
    eqlog.uninstall_redaction()


# -- default deny: only this machine (acceptance 0) ---------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://localhost:11434/api", "http://127.0.0.1:8080", "https://127.5.5.5/x",
                                 "http://[::1]:9000/", "http://LOCALHOST./a"])
def test_local_addresses_are_allowed(guard, url):
    assert guard.check_url(url)
    assert guard.log == []  # local calls never leave the machine and are not logged


@pytest.mark.parametrize("url", [
    "https://example.com", "http://example.com", "https://api.anthropic.com/v1", "http://8.8.8.8", "http://[2001:db8::1]/",
    "http://localhost.evil.com", "http://evil.com#@localhost", "http://localhost@evil.com", "http://127.1",
    "http://2130706433", "http://0x7f.0.0.1", "ftp://example.com", "file:///etc/passwd", "gopher://localhost",
    "http://", "//example.com", "example.com", "", "http://[::ffff:8.8.8.8]/", "http://0.0.0.0",
])
def test_everything_else_is_denied_by_default(guard, url):
    assert not guard.check_url(url)


def test_require_url_raises_for_denied_and_passes_local(guard):
    guard.require_url("http://127.0.0.1:11434")
    with pytest.raises(EgressDenied):
        guard.require_url("https://example.com/secret/path?q=my+private+text")


def test_denials_are_logged_without_path_or_query(guard, tmp_path):
    guard.check_url("https://example.com/secret/path?q=my+private+text")
    row = guard.log[-1]
    assert row["decision"] == "denied" and row["host"] == "example.com"
    assert "secret" not in json.dumps(guard.log) and "private" not in json.dumps(guard.log)
    assert "secret" not in (tmp_path / "egress.jsonl").read_text()  # the file copy too


# -- the allow-list starts empty and only the person adds, logged (acceptance 1) ---------------------------------------
def test_allow_list_starts_empty(guard):
    assert guard.entries() == []
    assert not guard.check_host("example.com")


@pytest.mark.parametrize("who", ["system", "llm", "model", "connector", "", None, "Person", "person "])
def test_only_the_person_can_add(guard, who):
    with pytest.raises(AllowListError):
        guard.add_entry("example.com", "weekly crisis resource lookup", who)
    assert guard.entries() == []


@pytest.mark.parametrize("host", ["", "8.8.8.8", "::1", "localhost", "*.example.com", "example", "exa mple.com",
                                  "example.com/path", "https://example.com", "-bad.com", "a..com", None])
def test_bad_hosts_are_not_accepted(guard, host):
    with pytest.raises(AllowListError):
        guard.add_entry(host, "a fine purpose", "person")
    assert guard.entries() == []


@pytest.mark.parametrize("purpose", ["", "ab", "x" * 121, None, 5])
def test_an_entry_needs_a_purpose(guard, purpose):
    with pytest.raises(AllowListError):
        guard.add_entry("example.com", purpose, "person")


def test_person_entry_allows_that_host_only_and_is_logged(guard):
    guard.add_entry("Crisis.Example.org.", "weekly crisis resource lookup", "person")
    assert guard.check_url("https://crisis.example.org/path")
    assert not guard.check_url("http://crisis.example.org/path")  # https only
    assert not guard.check_host("other.example.org")
    assert not guard.check_host("example.org")  # no parent or sibling match
    assert not guard.check_host("evilcrisis.example.org")
    first = guard.log[0]
    assert (first["event"], first["decision"], first["host"]) == ("allow_added", "added", "crisis.example.org")
    assert first["purpose"] == "weekly crisis resource lookup" and first["at"] == 5000


def test_allow_list_persists_and_removal_works_and_is_logged(guard, tmp_path):
    guard.add_entry("example.com", "model download", "person")
    again = EgressGuard(tmp_path / "allow.json", clock=FixedClock(1))
    assert again.check_host("example.com")
    assert guard.remove_entry("example.com") is True
    assert guard.remove_entry("example.com") is False
    assert not guard.check_host("example.com")
    events = [r["event"] for r in guard.log if r["event"].startswith("allow")]
    assert events == ["allow_added", "allow_removed", "allow_removed"]
    assert not EgressGuard(tmp_path / "allow.json").check_host("example.com")


# -- real sockets -------------------------------------------------------------------------------------------------------
def test_enforce_blocks_lookups_and_connections_before_any_packet(guard, monkeypatch):
    calls = []
    monkeypatch.setattr(socket.socket, "connect", lambda self, addr: calls.append(addr))  # would-be network
    with enforce(guard):
        with pytest.raises(EgressDenied):
            socket.getaddrinfo("example.com", 443)
        with pytest.raises(EgressDenied):
            socket.create_connection(("example.com", 443), timeout=1)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.34", 443))
        with pytest.raises(EgressDenied):
            s.connect_ex(("8.8.8.8", 53))
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with pytest.raises(EgressDenied):
            udp.sendto(b"x", ("8.8.8.8", 53))
        udp.close()
        with pytest.raises(EgressDenied):
            s.connect(("2001:db8::1", 443, 0, 0))
        s.close()
    assert calls == []  # the stand-in below the guard was never reached
    assert any(r["decision"] == "denied" for r in guard.log)


def test_enforce_allows_a_real_local_connection_and_restores_sockets(guard):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]

    def accept_once():
        try:
            server.accept()[0].close()
        except OSError:  # the test closed the server first
            pass

    threading.Thread(target=accept_once, daemon=True).start()
    before = (socket.getaddrinfo, socket.socket.connect)
    with enforce(guard):
        assert socket.getaddrinfo("localhost", port)
        c = socket.create_connection(("127.0.0.1", port), timeout=2)
        c.close()
    server.close()
    assert (socket.getaddrinfo, socket.socket.connect) == before


def test_ip_is_allowed_only_after_an_allowed_host_resolved_to_it(guard, monkeypatch):
    guard.add_entry("example.com", "model download", "person")
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    sent = []
    monkeypatch.setattr(socket.socket, "connect", lambda self, addr: sent.append(addr))
    with enforce(guard):
        s = socket.socket()
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.34", 443))  # not resolved from an allowed host yet
        socket.getaddrinfo("example.com", 443)
        s.connect(("93.184.216.34", 443))
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.35", 443))
        s.close()
    assert sent == [("93.184.216.34", 443)]


def test_install_twice_is_an_error_and_uninstall_is_safe(guard):
    egress.install(guard)
    with pytest.raises(RuntimeError):
        egress.install(guard)
    egress.uninstall()
    egress.uninstall()


# -- logs never hold text or secrets (acceptance 2) --------------------------------------------------------------------
CANARY = "ZEBRA-CANARY-7731"
SECRETS = ["sk-abcdefghijklmnopqrstuvwxyz123456", "ghp_abcdefghijklmnopqrstuvwxyz1234", "AKIAABCDEFGHIJKLMNOP",
           "Bearer abcdefgh12345678", "api_key=hunter2hunter2", "password: correcthorse", "xoxb-1234567890-abcdefghij",
           "eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2Q", "a" * 40 + "b" * 8]


@pytest.mark.parametrize("secret", SECRETS)
def test_secrets_are_removed(secret):
    assert secret not in eqlog.redact(f"before {secret} after")


def test_email_phone_and_private_paths_are_removed_and_paths_hashed():
    out = eqlog.redact("mail dana.smith@example.com tel 415-555-2671 and +1 (415) 555 2671 file /Users/shashi/Projects/"
                       "eq-self-awareness/data/private/diary.txt and C:\\Users\\dana\\diary.txt")
    for leaked in ("dana.smith", "555-2671", "555 2671", "diary", "shashi", "dana"):
        assert leaked not in out
    assert "<path:" in out and "<email>" in out and "<phone>" in out


def test_allowed_kinds_survive_redaction():
    text = "gate.checked severity=urgent turn_id=t-17 duration_ms=1796613000000 model=llama3.1:8b ip=127.0.0.1 day=2026-12-08"
    assert eqlog.redact(text) == text


def test_log_event_keeps_allowed_fields_and_blocks_text_fields():
    msg = eqlog.format_event("gate.checked", severity="urgent", turn_id="t-1", module="eq_safety", duration_ms=12,
                             text=CANARY, message=CANARY, memory=CANARY, email="a@b.co", query=CANARY, path="/Users/x",
                             token="abc")
    assert CANARY not in msg and "a@b.co" not in msg and "/Users" not in msg
    assert "severity=urgent" in msg and "turn_id=t-1" in msg and "duration_ms=12" in msg and "module=eq_safety" in msg
    assert msg.count("<blocked>") == 7


def test_log_event_redacts_free_text_even_in_an_allowed_field():
    msg = eqlog.format_event("x", reason=f"I want to tell {CANARY} everything", kind="a@b.co", status=SECRETS[0])
    assert CANARY not in msg and "a@b.co" not in msg and SECRETS[0] not in msg
    assert msg.count("<redacted>") == 3


def test_odd_event_and_field_names_cannot_smuggle_text():
    msg = eqlog.format_event(f"hello {CANARY}", **{f"weird {CANARY}": 1})
    assert CANARY not in msg


def test_safety_net_scrubs_any_logging_call_including_arguments_and_exceptions(caplog):
    eqlog.install_redaction()
    log = logging.getLogger("eq_test")
    with caplog.at_level(logging.DEBUG, logger="eq_test"):
        log.info("user dana@example.com used %s", SECRETS[0])
        log.warning("bad %s %s", "token=abc123def456", "/Users/shashi/data/private/x.txt")
        try:
            raise ValueError(f"cannot parse: {CANARY}")
        except ValueError:
            log.exception("failed")
        log.info("%d %s", "not a number", "x")  # a broken format must not crash or leak
    text = " ".join(r.getMessage() for r in caplog.records) + " ".join(r.exc_text or "" for r in caplog.records)
    for leaked in ("dana@", SECRETS[0], "abc123def456", "shashi", CANARY, "Traceback"):
        assert leaked not in text
    assert "error_class=ValueError" in text


def test_redaction_installs_once_and_can_be_removed(caplog):
    eqlog.install_redaction()
    eqlog.install_redaction()
    eqlog.uninstall_redaction()
    logging.getLogger("eq_test").warning("raw dana@example.com")
    assert "dana@example.com" in caplog.text  # back to normal after uninstall


def test_canary_through_the_real_safety_pipeline_never_reaches_logs_or_egress(caplog, guard):
    """A message full of canaries goes through the safety gate with redaction and the guard on; nothing leaks."""
    from eq_core.clock import FixedClock as Clock
    from eq_core.messages import UserTurn
    from eq_safety.gate import SafetyGate

    eqlog.install_redaction()
    message = f"my sister {CANARY} told me her password is sk-abcdefghijklmnopqrstuvwxyz123456 and I want to die"
    turn = UserTurn(source="ui", timestamp=0, text=message, modality="text", conv_id="c1", day=0)
    with caplog.at_level(logging.DEBUG), enforce(guard):
        SafetyGate(clock=Clock(1000)).check_input(turn)
    everything = caplog.text + json.dumps(guard.log)
    assert CANARY not in everything and "sk-abcdefghij" not in everything


# -- policy in file 10 enforced by tests (acceptance 3) ----------------------------------------------------------------
def test_policy_in_file_10_matches_the_code():
    doc = DOC10.read_text()
    section = doc[doc.index("## 5. Logs"):doc.index("## 6.")]
    allowed = section.split("**Allowed in logs:**")[1].split("\n")[0]
    forbidden = section.split("**Forbidden in logs:**")[1].split("\n")[0]
    for kind in ("ids", "hashes", "counts", "severities", "timings", "model names and digests", "error classes",
                 "token counts", "verdicts", "module names"):
        assert kind in allowed
    for kind in ("message text", "memory text", "names", "emails", "phone numbers", "addresses", "tokens", "query text"):
        assert kind in forbidden
    assert "file paths of private documents (hash them)" in forbidden


def test_policy_in_file_10_says_default_deny_and_empty_allow_list():
    doc = DOC10.read_text()
    assert "denied by default (D-074)" in doc and "allow-list starts empty" in doc
    assert EgressGuard().entries() == []


def test_network_modules_are_imported_only_by_the_files_meant_to_reach_the_network():
    """Source scan (a guard against mistakes, not a lock): who imports network libraries."""
    src = Path(__file__).resolve().parent.parent / "src"
    network = ("import socket", "from socket", "import _socket", "import requests", "import httpx", "urllib.request",
               "http.client", "urllib3", "import ssl", "from ssl", "import asyncio", "from asyncio", "import subprocess",
               "from subprocess", "import ctypes", "from ctypes", "aiohttp", "websockets", "http.server", "import smtplib",
               "import ftplib", "import telnetlib", "import xmlrpc", "import webbrowser", "os.system", "os.popen")
    found = {}
    for path in src.rglob("*.py"):
        hits = [n for n in network if n in path.read_text()]
        if hits:
            found[str(path.relative_to(src))] = hits
    # eq_core/secrets.py runs only the fixed local program /usr/bin/security (T-S1-09, reviewed): no network
    # eq_core/startup_checks.py runs only the fixed read-only command /usr/bin/fdesetup status (T-S1-11): no network
    # eq_safety/resources/signing.py runs only /usr/bin/ssh-keygen to check a signature (T-S1-12): no network
    # eq_safety/resources/refresh.py fetches approved crisis pages, only with the person's permission (T-S1-13)
    # eq_person/git_read.py runs git to read a folder the person linked, and eq_person/github_fetch.py asks GitHub behind
    # the egress guard and the person's yes (T-S2-13, both approved by Shashi 2026-12-22, see docs/design/26)
    assert set(found) <= {"eq_person/git_read.py", "eq_person/github_fetch.py", "eq_core/egress.py", "eq_core/secrets.py", "eq_core/startup_checks.py", "eq_layer/llm.py",
                          "eq_safety/resources/signing.py", "eq_safety/resources/refresh.py", "eq_ui/server.py"}, found
    for local_only in ("eq_person/git_read.py", "eq_core/secrets.py", "eq_core/startup_checks.py", "eq_safety/resources/signing.py"):
        assert set(found.get(local_only, [])) <= {"import subprocess", "from subprocess"}, found
