"""Egress guard (T-S1-08, D-074, file 10 section 1): the network is denied by default; only this machine is reachable.

Rules (tested):
1. Default deny. Only `localhost`, loopback addresses (127.0.0.0/8, ::1) and local Unix sockets are allowed. Odd spellings
   (127.1, 2130706433, 0x7f.0.0.1, backslashes, % escapes, control characters) are denied, not interpreted.
2. The allow-list starts empty. An entry is created only by the person (`created_by="person"`), names a DNS host (no IP
   addresses, no wildcards), allows https and named ports only (default 443), has a stated purpose, and is logged.
   Entries read back from the file are validated and logged again; a bad entry is dropped, a corrupt file means "empty".
3. Every decision about a non-local host, and every entry added, removed or rejected, is logged. A log row holds the host,
   scheme, port, decision and reason, never a path, query, body or header, and every field is sanitised.
4. `enforce()` makes this real for Python's sockets in this process: DNS lookups (getaddrinfo, gethostbyname,
   gethostbyname_ex, gethostbyaddr, getnameinfo, in `socket` and `_socket`), connect, connect_ex, sendto and sendmsg raise
   `EgressDenied` before any packet. An IP is allowed only for the port of an allowed host that resolved to it in the last
   5 minutes; removing the entry stops that at once.
Not covered (see docs/design/16_EGRESS_AND_LOGS.md): the C `_socket.socket` type cannot be patched, so a method reference
taken before `install`, ctypes, subprocess and other programs bypass it, `uninstall()` can be called by any code in the
process, and two sites sharing one IP cannot be told apart at the socket layer.
"""

from __future__ import annotations

import _socket
import ipaddress
import json
import os
import re
import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from .clock import Clock, SystemClock
from .logging import redact

LOCAL_NAMES = frozenset({"localhost"})
# IPv6 ranges that can reach private IPv4 space (NAT64, IPv4-compatible) or are deprecated site-local: never remembered.
_NOT_PUBLIC_V6 = tuple(ipaddress.ip_network(n) for n in ("64:ff9b::/96", "::/96", "fec0::/10"))
RESOLVED_TTL_MS = 300_000
MAX_LOG_ROWS = 5000
_DNS_NAME = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_LOG_HOST = re.compile(r"[a-z0-9.:-]{1,253}")
_LOG_SCHEMES = frozenset({"http", "https", "ws", "wss", "ftp", "ip", "none", "file", "other"})
_BAD_CHARS = re.compile(r"[\\%\x00-\x20\x7f]")


class EgressDenied(PermissionError):
    """A network call to somewhere that is not allowed."""


class AllowListError(ValueError):
    """A bad allow-list entry or a bad creator."""


def normalise_host(host: object) -> str:
    """Lower-case host without brackets or a trailing dot. Anything odd becomes '' (which is never allowed)."""
    if isinstance(host, bytes):
        try:
            host = host.decode("ascii")
        except UnicodeDecodeError:
            return ""
    if not isinstance(host, str) or _BAD_CHARS.search(host):
        return ""
    h = host.lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    return h.rstrip(".") if h and not h.endswith("..") else ""


def is_local_host(host: str) -> bool:
    if host in LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback  # strict forms only: "127.1" is not an address
    except ValueError:
        return False


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _port_of(port: object) -> int | None:
    if isinstance(port, bool):
        return None
    if isinstance(port, int):
        return port
    if isinstance(port, str | bytes):
        text = port.decode("ascii", "ignore") if isinstance(port, bytes) else port
        if text.isascii() and text.isdigit():
            return int(text)
        try:
            return socket.getservbyname(text)
        except OSError:
            return -1  # an unknown service name never matches an allowed port
    return None


class EgressGuard:
    def __init__(self, allowlist_path: str | Path | None = None, log_path: str | Path | None = None,
                 clock: Clock | None = None) -> None:
        self._clock: Clock = clock or SystemClock()
        self._allow_path = Path(allowlist_path) if allowlist_path else None
        self._log_path = Path(log_path) if log_path else None
        self.log: list[dict[str, object]] = []  # newest MAX_LOG_ROWS rows; the file copy is complete
        self._entries: dict[str, dict[str, object]] = {}
        self._resolved: dict[str, dict[str, int]] = {}  # ip -> {allowed host -> time the answer expires}
        if self._allow_path and self._allow_path.exists():
            self._load()

    # -- the allow-list (starts empty; only the person adds) ------------------------------------------------------------
    def entries(self) -> list[dict[str, object]]:
        return [dict(e) for e in self._entries.values()]

    def add_entry(self, host: str, purpose: str, created_by: str, ports: tuple[int, ...] = (443,)) -> None:
        entry = self._validated(host, purpose, created_by, ports)
        entry["at"] = self._clock.now_ms()
        self._entries[str(entry["host"])] = entry
        self._save()
        self._log("allow_added", str(entry["host"]), "https", ",".join(map(str, entry["ports"])),  # type: ignore[arg-type]
                  "added", "person_entry", str(entry["purpose"]))

    def remove_entry(self, host: str) -> bool:
        h = normalise_host(host)
        found = self._entries.pop(h, None) is not None
        if found:
            for hosts in self._resolved.values():
                hosts.pop(h, None)
            self._save()
        self._log("allow_removed", h, "", "", "removed" if found else "not_found", "person_entry", "")
        return found

    # -- checks ---------------------------------------------------------------------------------------------------------
    def check_host(self, host: object, scheme: str = "https", port: int | None = None) -> bool:
        """True if a call to this host is allowed. Local calls are not logged (they never leave the machine)."""
        h = normalise_host(host)
        if is_local_host(h):
            return True
        entry = self._entries.get(h)
        if entry is None:
            ok, reason = False, "not_allowed"
        elif scheme != "https":
            ok, reason = False, "scheme_not_https"
        elif port is not None and port not in entry["ports"]:  # type: ignore[operator]
            ok, reason = False, "port_not_allowed"
        else:
            ok, reason = True, "allow_list"
        self._log("check", h, scheme, "" if port is None else str(port), "allowed" if ok else "denied", reason, "")
        return ok

    def check_url(self, url: str) -> bool:
        if not isinstance(url, str) or _BAD_CHARS.search(url):
            self._log("check", "", "", "", "denied", "bad_url", "")
            return False
        try:
            parts = urlsplit(url)
            host, scheme, port = parts.hostname, parts.scheme.lower(), parts.port
        except ValueError:
            self._log("check", "", "", "", "denied", "bad_url", "")
            return False
        if scheme not in ("http", "https", "ws", "wss", "ftp"):
            self._log("check", normalise_host(host), scheme, "", "denied", "scheme_not_supported", "")
            return False
        secure = scheme in ("https", "wss")
        return self.check_host(host, "https" if secure else scheme, port if port is not None else (443 if secure else 80))

    def require_url(self, url: str) -> None:
        if not self.check_url(url):
            raise EgressDenied("network call not allowed")

    # -- internals ------------------------------------------------------------------------------------------------------
    def _remember(self, host: str, ips: list[str]) -> None:
        """Remember public addresses an allowed host resolved to. Private, link-local and metadata addresses are refused
        (a DNS answer must not be able to point an allowed name at the local network)."""
        now = self._clock.now_ms()
        for ip in [i for i, hosts in self._resolved.items() if all(t <= now for t in hosts.values())]:
            del self._resolved[ip]  # purge expired answers
        for ip in ips:
            try:
                parsed = ipaddress.ip_address(ip)
                public = parsed.is_global and not parsed.is_multicast and not any(parsed in n for n in _NOT_PUBLIC_V6)
            except ValueError:
                public = False
            if public:
                self._resolved.setdefault(ip, {})[host] = now + RESOLVED_TTL_MS
            else:
                self._log("check", host, "ip", "", "denied", "private_or_unusable_address_in_answer", "")

    def _check_ip(self, ip: str, port: object, any_port: bool = False) -> bool:
        """`any_port` is only for reverse lookups, which have no port; a connect needs a real integer port."""
        if is_local_host(ip):
            return True
        if not any_port and (not isinstance(port, int) or isinstance(port, bool)):
            self._log("check", ip, "ip", "", "denied", "port_missing_or_not_a_number", "")
            return False
        now = self._clock.now_ms()
        for host, expires in self._resolved.get(ip, {}).items():
            entry = self._entries.get(host)
            if entry is not None and expires > now and (any_port or port in entry["ports"]):  # type: ignore[operator]
                return True
        self._log("check", ip, "ip", str(port) if isinstance(port, int) else "", "denied",
                  "address_not_resolved_from_allowed_host", "")
        return False

    def _validated(self, host: object, purpose: object, created_by: object, ports: object) -> dict[str, object]:
        if created_by != "person":
            raise AllowListError("only the person can add an allow-list entry")
        h = normalise_host(host)
        if not _DNS_NAME.fullmatch(h) or _is_ip_literal(h) or h in LOCAL_NAMES:
            raise AllowListError("an entry must be a DNS host name (no IP address, no wildcard, no path)")
        if not isinstance(purpose, str) or not 3 <= len(purpose.strip()) <= 120:
            raise AllowListError("an entry needs a purpose of 3 to 120 characters")
        if (not isinstance(ports, tuple | list) or not 1 <= len(ports) <= 5
                or not all(isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 65535 for p in ports)):
            raise AllowListError("ports must be 1 to 5 numbers between 1 and 65535")
        return {"host": h, "scheme": "https", "ports": sorted(set(ports)), "purpose": purpose.strip(),
                "created_by": "person", "at": 0}

    def _load(self) -> None:
        try:
            rows = json.loads(self._allow_path.read_text())  # type: ignore[union-attr]
            if not isinstance(rows, list):
                raise TypeError("not a list")
        except (OSError, ValueError, TypeError):
            self._log("allow_load", "", "", "", "denied", "allow_list_unreadable_treated_as_empty", "")
            return
        for row in rows:
            try:
                entry = self._validated(row["host"], row["purpose"], row["created_by"], tuple(row["ports"]))
                entry["at"] = row["at"] if isinstance(row["at"], int) else 0
            except (AllowListError, KeyError, TypeError):
                self._log("allow_load", "", "", "", "rejected", "bad_entry_dropped", "")
                continue
            self._entries[str(entry["host"])] = entry
            self._log("allow_load", str(entry["host"]), "https", "", "loaded", "person_entry", str(entry["purpose"]))

    def _log(self, event: str, host: str, scheme: str, port: str, decision: str, reason: str, purpose: str) -> None:
        safe_host = host if _LOG_HOST.fullmatch(host) and redact(host) == host else ("" if host == "" else "<invalid>")
        row: dict[str, object] = {
            "at": self._clock.now_ms(), "event": event, "host": safe_host,
            "scheme": scheme if scheme in _LOG_SCHEMES else "other", "port": port if re.fullmatch(r"[0-9,]{0,40}", port) else "",
            "decision": decision, "reason": reason, "purpose": redact(purpose),
        }
        self.log.append(row)
        del self.log[:-MAX_LOG_ROWS]
        if self._log_path:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    def _save(self) -> None:
        if self._allow_path:
            self._allow_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._allow_path.with_name(self._allow_path.name + ".tmp")
            tmp.write_text(json.dumps(list(self._entries.values()), indent=1))
            os.replace(tmp, self._allow_path)


# -- making it real for Python sockets -------------------------------------------------------------------------------------
_PATCHED: list[tuple[object, str, object]] = []


def _address_parts(address: object) -> tuple[str | None, int | None]:
    """(ip, port) of a socket address; ip '' for a Unix socket path (local); ip None if unreadable."""
    if isinstance(address, str | bytes):
        return "", None
    if isinstance(address, tuple) and len(address) >= 2 and isinstance(address[0], str):
        return address[0], address[1] if isinstance(address[1], int) else None
    return None, None


def install(guard: EgressGuard) -> None:
    """Patch socket DNS lookups and connections in this process. Call `uninstall` to undo."""
    if _PATCHED:
        raise RuntimeError("egress guard is already installed")

    def deny() -> EgressDenied:
        return EgressDenied("network call not allowed")

    def check_address(address: object) -> None:
        ip, port = _address_parts(address)
        if ip is None or (ip != "" and not guard._check_ip(ip, port)):
            raise deny()

    real_getaddrinfo = _socket.getaddrinfo
    real_gethostbyname, real_gethostbyname_ex = _socket.gethostbyname, _socket.gethostbyname_ex
    real_gethostbyaddr, real_getnameinfo = _socket.gethostbyaddr, _socket.getnameinfo

    def getaddrinfo(host, port, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host is not None and not guard.check_host(host, "https", _port_of(port)):
            raise deny()
        result = real_getaddrinfo(host, port, *args, **kwargs)
        if host is not None and not is_local_host(normalise_host(host)):
            guard._remember(normalise_host(host), [str(r[4][0]) for r in result])
        return result

    def gethostbyname(host):  # type: ignore[no-untyped-def]
        if not guard.check_host(host):
            raise deny()
        ip = real_gethostbyname(host)
        if not is_local_host(normalise_host(host)):
            guard._remember(normalise_host(host), [ip])
        return ip

    def gethostbyname_ex(host):  # type: ignore[no-untyped-def]
        if not guard.check_host(host):
            raise deny()
        result = real_gethostbyname_ex(host)
        if not is_local_host(normalise_host(host)):
            guard._remember(normalise_host(host), list(result[2]))
        return result

    def gethostbyaddr(ip):  # type: ignore[no-untyped-def]
        if not (isinstance(ip, str) and (is_local_host(ip) or guard._check_ip(ip, None, any_port=True))):
            raise deny()
        return real_gethostbyaddr(ip)

    def getnameinfo(sockaddr, flags):  # type: ignore[no-untyped-def]
        check_address(sockaddr)
        return real_getnameinfo(sockaddr, flags)

    cls = socket.socket
    real_connect, real_connect_ex, real_sendto, real_sendmsg = cls.connect, cls.connect_ex, cls.sendto, cls.sendmsg

    def connect(self, address):  # type: ignore[no-untyped-def]
        check_address(address)
        return real_connect(self, address)

    def connect_ex(self, address):  # type: ignore[no-untyped-def]
        check_address(address)
        return real_connect_ex(self, address)

    def sendto(self, data, *args):  # type: ignore[no-untyped-def]
        check_address(args[-1])
        return real_sendto(self, data, *args)

    def sendmsg(self, buffers, *args, **kwargs):  # type: ignore[no-untyped-def]
        address = kwargs.get("address", args[2] if len(args) > 2 else None)
        if address is not None:
            check_address(address)
        return real_sendmsg(self, buffers, *args, **kwargs)

    def put(owner: object, name: str, new: Callable) -> None:
        _PATCHED.append((owner, name, getattr(owner, name)))
        setattr(owner, name, new)

    put(_socket, "getaddrinfo", getaddrinfo)  # socket.getaddrinfo calls _socket.getaddrinfo, so this covers both
    for owner in (_socket, socket):
        put(owner, "gethostbyname", gethostbyname)
        put(owner, "gethostbyname_ex", gethostbyname_ex)
        put(owner, "gethostbyaddr", gethostbyaddr)
        put(owner, "getnameinfo", getnameinfo)
    put(cls, "connect", connect)
    put(cls, "connect_ex", connect_ex)
    put(cls, "sendto", sendto)
    put(cls, "sendmsg", sendmsg)


def uninstall() -> None:
    for owner, name, original in reversed(_PATCHED):
        setattr(owner, name, original)
    _PATCHED.clear()


@contextmanager
def enforce(guard: EgressGuard) -> Iterator[EgressGuard]:
    install(guard)
    try:
        yield guard
    finally:
        uninstall()
