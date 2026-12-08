"""Secrets handling (T-S1-09, file 10 section 4): tokens live in the macOS Keychain, never in files, git or logs.

Rules (tested):
1. Storage is the macOS login Keychain, reached with Apple's own `security` program. No new dependency.
2. The secret never appears in a command line (`ps` shows those). It is sent to `security -i` on standard input, and
   it is stored as hex text, so no quoting or escaping is ever needed.
3. A secret read back is a `Secret`: printing it, formatting it, logging it or putting it in a repr shows `<secret>`.
   Only `.reveal()` gives the text, so a careless log line cannot leak it.
4. Names start with a letter or digit and use only `[A-Za-z0-9_.-]`, so a name cannot smuggle in options or quotes. Every Keychain item uses the
   service prefix `eq.`, so this code can never read or delete another program's item.
5. Errors never contain the secret, the command, or the program's output. They name only the item and the problem.
6. Only the person's own login can read an item. A Keychain prompt on first use is normal and is left to macOS.
Not covered: code running as the same user in this process can call `.reveal()` or run `security` itself; the Keychain
is as strong as the Mac's login. Scanning the repository for planted secrets is `project_runtime/checks/secret_scan.py`.
"""

from __future__ import annotations

import re
import subprocess
from typing import Protocol

SERVICE_PREFIX = "eq."
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MAX_SECRET_BYTES = 1900  # `security -i` refuses a stdin line over about 4 KB; hex doubles the size (2000 bytes worked, 2020 failed)
_NOT_FOUND = 44  # the exit code `security` uses for "no such item"
TIMEOUT_SECONDS = 15


class SecretError(Exception):
    """A secret could not be stored, read or deleted. The message never holds the secret."""


class SecretNotFound(SecretError):
    pass


class Secret:
    """A secret value that refuses to be printed. Call `.reveal()` at the one place that needs the text."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret(<secret>)"

    def __str__(self) -> str:
        return "<secret>"

    def __format__(self, spec: str) -> str:
        return "<secret>"

    def __bool__(self) -> bool:
        return bool(self._value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and self._value == other._value

    def __hash__(self) -> int:
        return hash("eq-secret")

    def __reduce__(self) -> tuple[type, tuple[str]]:
        raise TypeError("a Secret cannot be pickled or copied to disk")


class Backend(Protocol):
    def put(self, service: str, account: str, hex_value: str) -> None: ...
    def get(self, service: str, account: str) -> str | None: ...
    def delete(self, service: str, account: str) -> bool: ...


def _check_name(kind: str, value: object) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        raise SecretError(f"bad {kind}: start with a letter or digit, then up to 63 letters, digits, dot, dash or underscore")
    return value


class KeychainBackend:
    """The macOS login Keychain, through `security`. The secret goes in on stdin as hex, never on the command line."""

    def __init__(self, program: str = "/usr/bin/security") -> None:
        self._program = program

    def _run(self, args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                [self._program, *args], input=stdin, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise SecretError(f"the Keychain program could not be run ({type(exc).__name__})") from None

    def put(self, service: str, account: str, hex_value: str) -> None:
        command = f"add-generic-password -U -s {service} -a {account} -w {hex_value}\n"
        done = self._run(["-i"], stdin=command)
        if done.returncode != 0:
            raise SecretError(f"the Keychain refused to store {service}/{account} (code {done.returncode})")

    def get(self, service: str, account: str) -> str | None:
        done = self._run(["find-generic-password", "-s", service, "-a", account, "-w"])
        if done.returncode == _NOT_FOUND:
            return None
        if done.returncode != 0:
            raise SecretError(f"the Keychain could not read {service}/{account} (code {done.returncode})")
        return done.stdout.strip()

    def delete(self, service: str, account: str) -> bool:
        done = self._run(["-i"], stdin=f"delete-generic-password -s {service} -a {account}\n")
        if done.returncode == _NOT_FOUND:
            return False
        # `security -i` reports a missing item on its own output, with exit code 0, so look at the text for that
        if "could not be found" in done.stderr or "could not be found" in done.stdout:
            return False
        if done.returncode != 0:
            raise SecretError(f"the Keychain could not delete {service}/{account} (code {done.returncode})")
        return True


class SecretStore:
    """Named secrets for this program. `name` is the item, `account` separates users or connectors."""

    def __init__(self, backend: Backend | None = None, account: str = "eq") -> None:
        self._backend = backend if backend is not None else KeychainBackend()
        self._account = _check_name("account", account)

    def _service(self, name: str) -> str:
        return SERVICE_PREFIX + _check_name("name", name)

    def set(self, name: str, value: str) -> None:
        if not isinstance(value, str) or not value or "\x00" in value or len(value.encode("utf-8")) > MAX_SECRET_BYTES:
            raise SecretError(f"a secret must be text of 1 to {MAX_SECRET_BYTES} bytes")
        self._backend.put(self._service(name), self._account, value.encode("utf-8").hex())

    def get(self, name: str) -> Secret:
        service = self._service(name)
        stored = self._backend.get(service, self._account)
        if stored is None:
            raise SecretNotFound(f"no secret named {name}")
        try:
            return Secret(bytes.fromhex(stored).decode("utf-8"))
        except ValueError:
            raise SecretError(f"the item {name} is not one this program stored") from None

    def delete(self, name: str) -> bool:
        return self._backend.delete(self._service(name), self._account)

    def exists(self, name: str) -> bool:
        return self._backend.get(self._service(name), self._account) is not None
