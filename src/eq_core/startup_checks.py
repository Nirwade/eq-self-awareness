"""Startup checks (T-S1-11, D-073, file 10 section 6): FileVault is the initial protection of the data on disk, so the
product looks at it when it starts and warns if the disk is not protected.

Rules (tested):
1. Read-only. The only command ever run is `/usr/bin/fdesetup status`: no shell, no sudo, no other subcommand. The
   product **never changes any system setting**; turning FileVault on is the person's decision and their action.
2. "On" is claimed only when the output says exactly that and nothing says otherwise. Encryption still running, deferred
   enablement, decryption and "off" are warnings. Anything unreadable (not a Mac, command missing, error, timeout, new
   wording) is "unknown" and also says so: the product never reports protection it could not confirm.
3. A check never stops or crashes the program.
Used by `eq-chat` (a banner in the window and a line in the terminal) and `eq-diag summary`.
Not covered: it checks the FileVault switch, not the strength of the login password or whether the Mac is locked.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable

COMMAND = ("/usr/bin/fdesetup", "status")
TIMEOUT_SECONDS = 10
ON, OFF, ENCRYPTING, UNKNOWN = "on", "off", "encrypting", "unknown"

_HOW = "Turn it on in System Settings > Privacy & Security > FileVault."
WARNINGS = {
    OFF: "FileVault is off: your memories and chats are not encrypted on this Mac's disk. " + _HOW,
    ENCRYPTING: "FileVault has not finished encrypting this disk yet, so your data is not fully protected. "
                "Leave the Mac on and plugged in until it finishes.",
    UNKNOWN: "Could not check whether FileVault is on. Please check in System Settings > Privacy & Security > FileVault.",
}


def _run_status() -> str:
    done = subprocess.run(
        list(COMMAND), capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False,
    )
    if done.returncode != 0:
        raise OSError(f"fdesetup exited with {done.returncode}")
    return done.stdout


def parse_status(output: object) -> str:
    """The state that `fdesetup status` printed."""
    if not isinstance(output, str):
        return UNKNOWN
    lines = [line.strip().lower() for line in output.splitlines() if line.strip()]
    if not lines:
        return UNKNOWN
    text = "\n".join(lines)
    if "decryption in progress" in text or "deferred enablement" in text or "will be enabled" in text:
        return OFF
    if lines[0].startswith("filevault is off"):
        return OFF
    if "encryption in progress" in text:
        return ENCRYPTING
    if lines == ["filevault is on."]:
        return ON
    return UNKNOWN


def filevault_state(run: Callable[[], str] | None = None, platform: str | None = None) -> str:
    """"on", "off", "encrypting" or "unknown". Never raises."""
    if (platform or sys.platform) != "darwin":
        return UNKNOWN
    try:
        return parse_status((run or _run_status)())
    except Exception:  # noqa: BLE001 (a check must never stop the program)
        return UNKNOWN


def filevault_warning(state: str) -> str | None:
    """The sentence to show the person, or None when FileVault is confirmed on."""
    return None if state == ON else WARNINGS.get(state, WARNINGS[UNKNOWN])


def startup_warnings(run: Callable[[], str] | None = None, platform: str | None = None) -> list[str]:
    warning = filevault_warning(filevault_state(run, platform))
    return [warning] if warning else []
