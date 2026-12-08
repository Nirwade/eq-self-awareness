"""T-S1-08, review round 1: more socket paths, ports, revocation, loading, URL parsing, and log-policy gaps."""

import _socket
import json
import logging
import socket

import pytest

from eq_core import egress
from eq_core import logging as eqlog
from eq_core.clock import FixedClock
from eq_core.egress import AllowListError, EgressDenied, EgressGuard, enforce


@pytest.fixture
def guard(tmp_path):
    return EgressGuard(tmp_path / "allow.json", tmp_path / "egress.jsonl", FixedClock(5000))


@pytest.fixture(autouse=True)
def _clean():
    yield
    egress.uninstall()
    eqlog.uninstall_redaction()


def _fake_dns(monkeypatch, ip="93.184.216.34"):
    monkeypatch.setattr(_socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", (ip, port))])
    monkeypatch.setattr(socket.socket, "connect", lambda self, addr: None)


# -- more socket paths ---------------------------------------------------------------------------------------------------
def test_other_send_and_lookup_paths_are_guarded_too(guard, monkeypatch):
    reached = []
    for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        monkeypatch.setattr(_socket, name, lambda *a, _n=name: reached.append(_n))
        monkeypatch.setattr(socket, name, lambda *a, _n=name: reached.append(_n))
    monkeypatch.setattr(_socket, "getaddrinfo", lambda *a, **k: reached.append("getaddrinfo"))
    monkeypatch.setattr(socket.socket, "sendmsg", lambda self, *a, **k: reached.append("sendmsg"))
    with enforce(guard):
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        calls = (
            lambda: udp.sendmsg([b"x"], [], 0, ("8.8.8.8", 53)),
            lambda: socket.gethostbyname("secret-data.evil.com"),
            lambda: socket.gethostbyname_ex("secret-data.evil.com"),
            lambda: socket.gethostbyaddr("8.8.8.8"),
            lambda: socket.getnameinfo(("8.8.8.8", 53), 0),
            lambda: _socket.gethostbyname("secret-data.evil.com"),
            lambda: _socket.getaddrinfo("secret-data.evil.com", 80),
            lambda: socket.getaddrinfo("secret-data.evil.com", 80),
        )
        for call in calls:
            with pytest.raises(EgressDenied):
                call()
        udp.close()
    assert reached == []  # no lookup or packet got below the guard


def test_local_lookups_still_work_under_the_guard(guard):
    with enforce(guard):
        assert socket.gethostbyname("localhost").startswith("127.")
        assert socket.getaddrinfo("127.0.0.1", 80)


def test_install_restores_every_patched_function(guard):
    names = ("gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo", "getaddrinfo")
    before = [getattr(socket, n) for n in names] + [getattr(_socket, n) for n in names]
    before += [getattr(socket.socket, n) for n in ("connect", "connect_ex", "sendto", "sendmsg")]
    with enforce(guard):
        pass
    after = [getattr(socket, n) for n in names] + [getattr(_socket, n) for n in names]
    after += [getattr(socket.socket, n) for n in ("connect", "connect_ex", "sendto", "sendmsg")]
    assert before == after


# -- ports ---------------------------------------------------------------------------------------------------------------
def test_a_host_is_reachable_on_its_allowed_ports_only(guard, monkeypatch):
    guard.add_entry("example.com", "model download", "person")
    _fake_dns(monkeypatch)
    with enforce(guard):
        with pytest.raises(EgressDenied):
            socket.getaddrinfo("example.com", 25)
        with pytest.raises(EgressDenied):
            socket.getaddrinfo("example.com", "smtp")
        socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        s.connect(("93.184.216.34", 443))
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.34", 25))  # the IP is known, the port is not allowed
        s.close()
    assert not guard.check_url("https://example.com:25/")
    assert guard.check_url("https://example.com/")
    guard.add_entry("mail.example.com", "mail relay test", "person", ports=(443, 8443))
    assert guard.check_url("https://mail.example.com:8443/")


@pytest.mark.parametrize("ports", [(), (0,), (70000,), (True,), ("443",), tuple(range(1, 8)), None, 443])
def test_bad_ports_are_not_accepted(guard, ports):
    with pytest.raises(AllowListError):
        guard.add_entry("example.com", "model download", "person", ports=ports)


# -- revocation and expiry -----------------------------------------------------------------------------------------------
def test_removing_an_entry_stops_access_to_its_ip_at_once(guard, monkeypatch):
    guard.add_entry("example.com", "model download", "person")
    _fake_dns(monkeypatch)
    with enforce(guard):
        socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        s.connect(("93.184.216.34", 443))
        guard.remove_entry("example.com")
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.34", 443))
        with pytest.raises(EgressDenied):
            socket.getaddrinfo("example.com", 443)
        s.close()


def test_resolved_addresses_expire(tmp_path, monkeypatch):
    clock = FixedClock(0)
    g = EgressGuard(tmp_path / "a.json", clock=clock)
    g.add_entry("example.com", "model download", "person")
    _fake_dns(monkeypatch)
    with enforce(g):
        socket.getaddrinfo("example.com", 443)
        s = socket.socket()
        s.connect(("93.184.216.34", 443))
        clock.advance(ms=egress.RESOLVED_TTL_MS + 1)
        with pytest.raises(EgressDenied):
            s.connect(("93.184.216.34", 443))
        s.close()


# -- the allow-list file -------------------------------------------------------------------------------------------------
def test_entries_are_validated_and_logged_when_loaded_and_a_corrupt_file_means_empty(tmp_path):
    path = tmp_path / "allow.json"
    good = {"host": "example.com", "scheme": "https", "ports": [443], "purpose": "model download",
            "created_by": "person", "at": 1}
    path.write_text(json.dumps([good, {**good, "host": "8.8.8.8"}, {**good, "host": "*.evil.com"},
                                {**good, "created_by": "system", "host": "sys.example.com"},
                                {"host": "x.example.com"}, "junk"]))
    g = EgressGuard(path, clock=FixedClock(9))
    assert [e["host"] for e in g.entries()] == ["example.com"]
    assert not g.check_host("8.8.8.8") and not g.check_host("sys.example.com")
    loads = [r for r in g.log if r["event"] == "allow_load"]
    assert sorted(str(r["decision"]) for r in loads) == ["loaded"] + ["rejected"] * 5
    for corrupt in ("{not json", "{}", "42", ""):
        path.write_text(corrupt)
        h = EgressGuard(path)
        assert h.entries() == [] and not h.check_host("example.com")
        assert h.log[0]["reason"] == "allow_list_unreadable_treated_as_empty"


def test_saving_leaves_no_temporary_file_and_the_log_is_bounded(guard, tmp_path):
    guard.add_entry("example.com", "model download", "person")
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("allow")) == ["allow.json"]
    for _ in range(egress.MAX_LOG_ROWS + 50):
        guard.check_host("denied.example.net")
    assert len(guard.log) == egress.MAX_LOG_ROWS
    assert len((tmp_path / "egress.jsonl").read_text().splitlines()) > egress.MAX_LOG_ROWS  # the file keeps everything


# -- URL parsing ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", [
    "http://evil.com\\@localhost", "http://127.0.0.1%00.evil.com", "http://127.0.0.1%25.evil.com",
    "http://localhost\n.evil.com", "http://localhost\t@evil.com", "http://[::1%25eth0]/", "http://local host/",
    "http://localhost /", "https://\x00example.com", "http://localhost\\.evil.com", "http://℀.com",
    "http://127.0.0.1\x7f",
])
def test_backslashes_percent_escapes_and_control_characters_are_denied(guard, url):
    assert not guard.check_url(url)


def test_log_rows_are_sanitised(guard):
    guard.check_host("sk-abcdefghijklmnopqrstuvwxyz123456.example.com")
    guard.check_host("Dana's secret diary.example.com")
    guard.check_url("hello-dana://example.com")
    text = json.dumps(guard.log)
    assert "sk-abcdef" not in text and "diary" not in text and "dana" not in text.lower()
    assert {r["scheme"] for r in guard.log} <= {"http", "https", "ws", "wss", "ftp", "ip", "none", "file", "other", ""}


# -- log policy gaps -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Authorization: Basic dXNlcjpwYXNz", "authorization=Digest abcdef123456", "Proxy-Authorization: x y z",
    "Basic dXNlcjpwYXNzd29yZA==", "call 4155552671 now", "mail dana@localhost ok", "file ~/Documents/diary.txt",
    "file ./data/private/diary.txt", "file ../secrets/diary.txt", "data/private/diary.txt", "Token: abcdefghijkl",
])
def test_more_credentials_numbers_and_paths_are_removed(text):
    out = eqlog.redact(text)
    for leaked in ("dXNlcjpwYXNz", "abcdef123456", "x y z", "4155552671", "dana", "diary", "secrets", "abcdefghijkl"):
        assert leaked not in out, out


def test_a_raising_str_cannot_crash_the_caller_or_leak(caplog):
    class Boom:
        def __str__(self):
            raise RuntimeError("my password is hunter2")

    eqlog.install_redaction()
    with caplog.at_level(logging.DEBUG, logger="eq_test"):
        logging.getLogger("eq_test").info("value %s", Boom())  # must not raise
        logging.getLogger("eq_test").info("%s", [Boom()])
    assert "hunter2" not in caplog.text and "<log message unavailable>" in caplog.text


def test_extra_attributes_are_scrubbed(caplog):
    eqlog.install_redaction()
    with caplog.at_level(logging.DEBUG, logger="eq_test"):
        logging.getLogger("eq_test").info("hello", extra={"note": "mail dana@example.com", "obj": object(), "n": 3})
    rec = caplog.records[-1]
    assert "dana" not in rec.note and rec.obj == "<redacted>" and rec.n == 3


@pytest.mark.parametrize("name, value", [
    ("reason", "Dana"), ("reason", "I am sad today"), ("x_id", "I-am-sad-today-and-my-sister-fought"),
    ("message_hash", "i_quit_my_job_today"), ("record_hash", "dana@example.com"), ("severity", "Urgent"),
    ("turn_count", "many"), ("duration_ms", "soon"), ("duration_ms", True), ("turn_id", ["t1"]), ("module", None),
    ("model_digest", "sha256:zzzz"), ("event_id", "a" * 40),
])
def test_allowed_names_still_need_the_right_shape_of_value(name, value):
    assert "<redacted>" in eqlog.format_event("x", **{name: value})


@pytest.mark.parametrize("name, value", [
    ("turn_id", "t-17"), ("conv_id", "c1"), ("task", "T-S1-08"), ("severity", "urgent"), ("module", "eq_safety"),
    ("model", "llama3.1:8b"), ("error_class", "ValueError"), ("duration_ms", 12), ("token_count", 7),
    ("ratio_ms", 1.5), ("content_hash", "ab12cd34ef56ab12"), ("model_digest", "sha256:" + "a" * 64),
    ("reason", "no_grant"),
])
def test_normal_values_pass_and_survive_the_safety_net(name, value):
    msg = eqlog.format_event("x", **{name: value})
    assert "<redacted>" not in msg and "<blocked>" not in msg
    assert eqlog.redact(msg) == msg  # layer 2 does not damage a valid layer 1 line
