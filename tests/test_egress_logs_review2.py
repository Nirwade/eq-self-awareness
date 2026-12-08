"""T-S1-08, review round 2: secret key names, cookies, URL credentials, non-integer ports, private DNS answers."""

import _socket
import socket

import pytest

from eq_core import egress
from eq_core import logging as eqlog
from eq_core.clock import FixedClock
from eq_core.egress import EgressDenied, EgressGuard, enforce


@pytest.fixture
def guard(tmp_path):
    return EgressGuard(tmp_path / "allow.json", tmp_path / "egress.jsonl", FixedClock(5000))


@pytest.fixture(autouse=True)
def _clean():
    yield
    egress.uninstall()
    eqlog.uninstall_redaction()


@pytest.mark.parametrize("text", [
    "access_token=abc123xyz", "refresh_token: abc123xyz", "client_secret=abc123xyz", "AWS_SECRET_ACCESS_KEY=abc123xyz",
    "db_password=hunter2", "secret_key=abcdef12", "private_key=abc123xyz", "Cookie: session=abc123xyz; theme=dark",
    "Set-Cookie: sid=abc123xyz; HttpOnly", "password=hunter2", "API_KEY: abc123xyz", "x-api-key=abc123xyz",
    "session_id=abc123xyz", "mongodb://dbuser:hunter2@db.example.com/app", "token abc123xyz", "oauth-token=abc123xyz",
])
def test_secret_key_names_with_any_prefix_or_suffix_are_redacted(text):
    out = eqlog.redact(text)
    for leaked in ("abc123xyz", "hunter2", "abcdef12", "dbuser", "HttpOnly"):
        assert leaked not in out, out


@pytest.mark.parametrize("text", ["prompt_tokens=116", "token_count=7", "completion_tokens=3 turn_id=t-1", "n_tokens=9",
                                  "tokens=12"])
def test_token_counts_are_not_mistaken_for_secrets(text):
    assert eqlog.redact(text) == text


def test_non_integer_ports_are_denied_even_for_a_resolved_address(guard, monkeypatch):
    guard.add_entry("example.com", "model download", "person")
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", ("93.184.216.34", port))])
    monkeypatch.setattr(socket.socket, "connect", lambda self, addr: None)
    with enforce(guard):
        socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        s.connect(("93.184.216.34", 443))
        for bad in ("443", None, 443.0, True, b"443"):
            with pytest.raises(EgressDenied):
                s.connect(("93.184.216.34", bad))
        s.close()


@pytest.mark.parametrize("name", ["²", "٣", "①"])
def test_odd_digit_characters_as_a_service_name_are_denied_not_a_crash(guard, name):
    guard.add_entry("example.com", "model download", "person")
    with enforce(guard), pytest.raises(EgressDenied):
        socket.getaddrinfo("example.com", name)


@pytest.mark.parametrize("ip", ["10.0.0.5", "192.168.1.10", "169.254.169.254", "172.16.0.1", "100.64.0.1", "0.0.0.0",
                                "224.0.0.1", "fe80::1", "fc00::1", "not-an-ip"])
def test_an_allowed_host_cannot_point_at_the_local_network_by_dns(guard, monkeypatch, ip):
    guard.add_entry("example.com", "model download", "person")
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", (ip, port))])
    sent = []
    monkeypatch.setattr(socket.socket, "connect", lambda self, addr: sent.append(addr))
    with enforce(guard):
        socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        with pytest.raises(EgressDenied):
            s.connect((ip, 443))
        s.close()
    assert sent == []
    assert any(r["reason"] == "private_or_unusable_address_in_answer" for r in guard.log)


def test_expired_answers_are_purged(tmp_path, monkeypatch):
    clock = FixedClock(0)
    g = EgressGuard(tmp_path / "a.json", clock=clock)
    g.add_entry("example.com", "model download", "person")
    answer = ["93.184.216.34"]
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", (answer[0], port))])
    with enforce(g):
        socket.getaddrinfo("example.com", 443)
        assert "93.184.216.34" in g._resolved
        clock.advance(ms=egress.RESOLVED_TTL_MS + 1)
        answer[0] = "93.184.216.99"
        socket.getaddrinfo("example.com", 443)
        assert "93.184.216.34" not in g._resolved and "93.184.216.99" in g._resolved
