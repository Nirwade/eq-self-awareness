"""T-S1-11: the startup FileVault check reads one status, warns, and never changes a system setting (D-073)."""

from __future__ import annotations

import json
import re
import subprocess
import threading
import urllib.request
from pathlib import Path

import pytest

from eq_core import diagnostics, startup_checks
from eq_core.startup_checks import (
    COMMAND,
    ENCRYPTING,
    OFF,
    ON,
    UNKNOWN,
    filevault_state,
    filevault_warning,
    parse_status,
    startup_warnings,
)
from eq_ui import server

ROOT = Path(__file__).resolve().parents[1]

STUBBED = {
    "on": ("FileVault is On.\n", ON),
    "off": ("FileVault is Off.\n", OFF),
    "off, enabled after restart": ("FileVault is Off, but will be enabled after the next restart.\n", OFF),
    "deferred": ("FileVault is Off.\nDeferred enablement appears to be active for user 'someone'.\n", OFF),
    "deferred while on text": ("FileVault is On.\nDeferred enablement appears to be active for user 'x'.\n", OFF),
    "encrypting": ("FileVault is On.\nEncryption in progress: Percent completed = 41\n", ENCRYPTING),
    "decrypting": ("FileVault is On.\nDecryption in progress: Percent completed = 12\n", OFF),
    "decrypting from off": ("FileVault is Off.\nDecryption in progress: Percent completed = 80\n", OFF),
    "empty": ("", UNKNOWN),
    "blank": ("\n\n  \n", UNKNOWN),
    "new wording": ("FileVault status: enabled\n", UNKNOWN),
    "on with an unknown extra line": ("FileVault is On.\nSomething new happened.\n", UNKNOWN),
    "mentions on inside a sentence": ("Error: FileVault is On. could not be confirmed\n", UNKNOWN),
}


# ---------- criterion 0: reads (read-only) the status ----------

@pytest.mark.parametrize("name", list(STUBBED))
def test_the_state_is_read_from_stubbed_command_output(name):
    output, expected = STUBBED[name]
    assert parse_status(output) == expected
    assert filevault_state(run=lambda: output, platform="darwin") == expected


@pytest.mark.parametrize("junk", [None, b"FileVault is On.", 5, ["FileVault is On."]])
def test_output_that_is_not_text_is_unknown(junk):
    assert parse_status(junk) == UNKNOWN


@pytest.mark.parametrize(
    "error",
    [OSError("missing"), FileNotFoundError(), PermissionError(), subprocess.TimeoutExpired(COMMAND, 10), ValueError(),
     UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")],
)
def test_a_failing_command_is_unknown_and_never_raises(error):
    def run():
        raise error

    assert filevault_state(run=run, platform="darwin") == UNKNOWN


def test_on_another_system_it_is_unknown_and_nothing_is_run():
    def run():
        raise AssertionError("must not run")

    assert filevault_state(run=run, platform="linux") == UNKNOWN


def test_the_real_runner_uses_only_the_read_only_status_command(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="FileVault is On.\n", stderr="")

    monkeypatch.setattr(startup_checks.subprocess, "run", fake_run)
    assert filevault_state(platform="darwin") == ON
    ((argv, kwargs),) = calls
    assert argv == ["/usr/bin/fdesetup", "status"]
    assert not kwargs.get("shell") and kwargs["timeout"] == 10 and kwargs.get("input") is None


def test_a_non_zero_exit_is_unknown_even_if_the_text_says_on(monkeypatch):
    monkeypatch.setattr(startup_checks.subprocess, "run",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout="FileVault is On.\n", stderr="x"))
    assert filevault_state(platform="darwin") == UNKNOWN


# ---------- criterion 1: warns when it is off, in the interface and in eq-diag summary ----------

def test_only_a_confirmed_on_gives_no_warning():
    assert filevault_warning(ON) is None
    for state in (OFF, ENCRYPTING, UNKNOWN, "something else"):
        assert filevault_warning(state)
    assert "FileVault is off" in filevault_warning(OFF) and "System Settings" in filevault_warning(OFF)
    assert "not finished" in filevault_warning(ENCRYPTING)
    assert "Could not check" in filevault_warning(UNKNOWN)


def test_startup_warnings_is_a_list_that_is_empty_when_on():
    assert startup_warnings(run=lambda: "FileVault is On.\n", platform="darwin") == []
    (warning,) = startup_warnings(run=lambda: "FileVault is Off.\n", platform="darwin")
    assert "FileVault is off" in warning


def _serve(warnings):
    httpd = server.serve(object(), port=0, warnings=warnings)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.read().decode()


def test_the_interface_is_given_the_warning():
    warning = filevault_warning(OFF)
    httpd, base = _serve([warning])
    try:
        assert json.loads(_get(base + "/api/startup")) == {"warnings": [warning]}
    finally:
        httpd.shutdown()


def test_the_interface_gets_an_empty_list_when_all_is_well():
    httpd, base = _serve(None)
    try:
        assert json.loads(_get(base + "/api/startup")) == {"warnings": []}
    finally:
        httpd.shutdown()


def test_the_page_has_a_hidden_alert_banner_filled_from_the_startup_check_as_text():
    page = server.PAGE.read_text()
    assert re.search(r'<div id="startwarn" role="alert" hidden></div>', page)
    assert "/api/startup" in page and "$('startwarn').textContent=" in page  # textContent, never innerHTML
    assert "$('startwarn').innerHTML" not in page
    assert "#startwarn[hidden]{display:none}" in page


def test_eq_chat_checks_at_start_prints_the_warning_and_passes_it_to_the_window(monkeypatch, capsys, tmp_path):
    warning = filevault_warning(OFF)
    seen = {}

    class Stop:
        def serve_forever(self):
            raise KeyboardInterrupt

    def fake_serve(app, port, warnings):
        seen["warnings"] = warnings
        return Stop()

    monkeypatch.setattr(server, "startup_warnings", lambda: [warning])
    monkeypatch.setattr(server, "ChatApp", lambda data_dir, country=None: object())
    monkeypatch.setattr(server, "serve", fake_serve)
    assert server.main(["--data-dir", str(tmp_path)]) == 0
    assert seen["warnings"] == [warning] and f"WARNING: {warning}" in capsys.readouterr().out


@pytest.mark.parametrize("state", [OFF, ENCRYPTING, UNKNOWN])
def test_eq_diag_summary_warns_even_before_anything_is_recorded(monkeypatch, capsys, tmp_path, state):
    monkeypatch.setattr(startup_checks, "filevault_state", lambda: state)
    assert diagnostics.main(["--db", str(tmp_path / "none" / "d.db"), "summary"]) == 0
    out = capsys.readouterr().out
    assert f"WARNING: {filevault_warning(state)}" in out and "no diagnostics recorded yet" in out


def test_eq_diag_summary_warns_above_the_summary_of_a_real_store(monkeypatch, capsys, tmp_path):
    path = tmp_path / "x.noindex" / "d.db"
    diagnostics.Diagnostics(path).close()
    monkeypatch.setattr(startup_checks, "filevault_state", lambda: OFF)
    assert diagnostics.main(["--db", str(path), "summary"]) == 0
    out = capsys.readouterr().out
    assert out.index("WARNING: FileVault is off") < out.index("Failures by module")


def test_eq_diag_summary_says_on_when_it_is_on(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(startup_checks, "filevault_state", lambda: ON)
    assert diagnostics.main(["--db", str(tmp_path / "d.db"), "summary"]) == 0
    out = capsys.readouterr().out
    assert "FileVault: on" in out and "WARNING" not in out


def test_other_eq_diag_commands_do_not_mix_the_warning_into_their_output(monkeypatch, capsys, tmp_path):
    path = tmp_path / "x.noindex" / "d.db"
    diagnostics.Diagnostics(path).close()

    def never():
        raise AssertionError("only summary checks FileVault")

    monkeypatch.setattr(startup_checks, "filevault_state", never)
    assert diagnostics.main(["--db", str(path), "export"]) == 0
    assert "WARNING" not in capsys.readouterr().out


# ---------- criterion 2: never changes any system setting ----------

def test_the_command_is_fixed_and_read_only():
    assert COMMAND == ("/usr/bin/fdesetup", "status")


def test_the_module_cannot_change_a_setting():
    source = Path(startup_checks.__file__).read_text()
    code = source.split('"""', 2)[2]  # everything after the module docstring
    assert code.count("subprocess.run(") == 1
    for forbidden in ("sudo", "fdesetup enable", "fdesetup disable", '"enable"', '"disable"', "changerecovery",
                      "authrestart", "defaults write", "pmset", "spctl", "csrutil", "diskutil", "osascript", "shell=True",
                      "os.system", "Popen", "open(", "write_text", "chmod"):
        assert forbidden not in code, forbidden


def test_running_every_entry_point_only_ever_runs_the_status_command(monkeypatch, tmp_path, capsys):
    ran = []

    def spy(argv, **kwargs):
        ran.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, stdout="FileVault is Off.\n", stderr="")

    monkeypatch.setattr(startup_checks.subprocess, "run", spy)
    monkeypatch.setattr(startup_checks.sys, "platform", "darwin")
    startup_warnings()
    diagnostics.main(["--db", str(tmp_path / "d.db"), "summary"])
    assert ran == [["/usr/bin/fdesetup", "status"]] * 2


# ---------- criterion 3: tested with stubbed command output (all of the above); policy matches ----------

def test_the_policy_says_warn_and_never_change():
    doc = (ROOT / "docs" / "design" / "10_SECURITY_PRIVACY.md").read_text()
    assert "checks FileVault at startup and warns if it is off" in doc
    register = (ROOT / "docs" / "design" / "07_REQUIREMENTS_REGISTER.md").read_text()
    assert "never changes system settings" in register
