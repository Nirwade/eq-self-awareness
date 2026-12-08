"""T-S1-08, review round 3: secrets in JSON, dict, quoted, encoded and arrow forms; value-based token-count rule; NAT64."""

import _socket
import socket

import pytest

from eq_core import egress
from eq_core import logging as eqlog
from eq_core.clock import FixedClock
from eq_core.egress import EgressDenied, EgressGuard, enforce


@pytest.fixture(autouse=True)
def _clean():
    yield
    egress.uninstall()
    eqlog.uninstall_redaction()


@pytest.mark.parametrize("text", [
    '{"token":"abc123xyz"}', "{'password': 'hunter2'}", '"access_token":"abc123xyz"', '{"a": 1, "client_secret": "abc123xyz"}',
    "token%3Dabc123xyz", "password%3Dhunter2", "access%5ftoken%3Dabc123xyz", "%22password%22%3A%22hunter2%22",
    "secret: 'two words abc123xyz'", 'password="two words hunter2"', 'password="unterminated hunter2 words',
    "token => abc123xyz", "token=>abc123xyz", "secret_tokens=abc123xyz", "my_tokens=abc123secret", "refresh_tokens: abc123xyz",
    "auth_tokens=abc123xyz", "passphrase=abc123xyz", "pwd=abc123xyz", "pass=abc123xyz", "ssh_key=abc123xyz",
    "encryption_key=abc123xyz", "master_key=abc123xyz", "signing_key=abc123xyz", "jwt=abc123xyz", "sid=abc123xyz",
    "signature=abc123xyz", "passw0rd=abc123xyz", "api.key=abc123xyz", "accessToken=abc123xyz", "apiKey: abc123xyz",
    "clientSecret=abc123xyz", "X-Auth-Token: abc123xyz", "x-amz-security-token=abc123xyz", "SECRET_KEY='abc123xyz'",
    'json {"user": "dana", "password": "hunter2 and more", "ok": true}',
])
def test_secrets_in_every_common_form_are_redacted(text):
    out = eqlog.redact(text)
    for leaked in ("abc123xyz", "hunter2", "words", "more", "secret", "two", "unterminated"):
        assert leaked not in out.replace("<secret>", ""), out


@pytest.mark.parametrize("text", [
    "prompt_tokens=116", "token_count=7", '{"prompt_tokens": 116, "completion_tokens": 3}', "n_tokens=9", "tokens=12",
    "total_tokens: 1.5", 'tokens="12"',
])
def test_token_counts_are_kept_only_when_the_value_is_a_number(text):
    assert eqlog.redact(text) == text


@pytest.mark.parametrize("text", ["tokens=abc123secret", "prompt_tokens=abc", "token_count=seven", 'tokens="abc123xyz"'])
def test_a_token_name_with_a_non_number_value_is_a_secret(text):
    assert "<secret>" in eqlog.redact(text)


@pytest.mark.parametrize("text", [
    "the password is long and the token was fine", "bypass=true", "compass=north", "turn_id=t-1 severity=urgent",
    "passed=3 failed=0", "keyword=hello", "model=llama3.1:8b duration_ms=12",
])
def test_ordinary_text_is_not_mangled(text):
    assert eqlog.redact(text) == text


@pytest.mark.parametrize("text", ["secretary=Dana", "tokenizer=bpe"])
def test_a_key_that_merely_contains_a_secret_word_is_redacted_by_design(text):
    """Documented limit: redaction is key-name based, so it errs on the side of hiding (docs/design/16 section 3)."""
    assert "<secret>" in eqlog.redact(text)


@pytest.mark.parametrize("ip", ["64:ff9b::a00:1", "64:ff9b::a9fe:a9fe", "::10.0.0.1", "::a00:1", "fec0::1", "::ffff:10.0.0.1",
                                "2002:a00:1::", "64:ff9b:1::1"])
def test_ipv6_ranges_that_can_reach_private_space_are_never_remembered(tmp_path, monkeypatch, ip):
    g = EgressGuard(tmp_path / "a.json", clock=FixedClock(1))
    g.add_entry("example.com", "model download", "person")
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(10, 1, 6, "", (ip, port, 0, 0))])
    with enforce(g):
        socket.getaddrinfo("example.com", 443)
        assert ip not in g._resolved
        s = socket.socket()
        with pytest.raises(EgressDenied):
            s.connect((ip, 443, 0, 0))
        s.close()


def test_a_public_ipv6_answer_is_still_remembered(tmp_path, monkeypatch):
    g = EgressGuard(tmp_path / "a.json", clock=FixedClock(1))
    g.add_entry("example.com", "model download", "person")
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(10, 1, 6, "", ("2606:2800:220:1::1", port, 0, 0))])
    with enforce(g):
        socket.getaddrinfo("example.com", 443)
        assert "2606:2800:220:1::1" in g._resolved
