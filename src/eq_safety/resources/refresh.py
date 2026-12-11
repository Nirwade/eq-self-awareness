"""Look up crisis resources online ahead of time and check them (file 13 sections 3, 5 and 9). T-S1-13.

Nothing here runs at the moment of a crisis. It runs weekly and on request, only after the person has turned it on,
and it only fetches pages whose domain a person approved twice: in the signed country pack, and on this Mac's
network allow-list. The request carries a web address and a language, nothing about the person.

It never creates an entry and never asks a model. What to read is listed in a signed "lookup file":

    lookup_format: 1
    country_code: US
    language: en
    lookups:
      - resource_id: us-line
        url: https://help.example/lines
        pattern: 'Helpline: call ([0-9-]+)'     # exactly one capture group: the number or address

A page is data only. The pattern is applied to its visible text; nothing in the page can change what happens.
A page that is down or unreadable changes nothing: the entry already held stays as it is.

    uv run python -m eq_safety.resources.refresh --data-dir DIR on            # turn lookup on
    uv run python -m eq_safety.resources.refresh --data-dir DIR allow US      # let this Mac reach US sources
    uv run python -m eq_safety.resources.refresh --data-dir DIR run US        # look up now
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import logging
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import yaml

from eq_consent import ConsentLedger
from eq_core.clock import Clock, SystemClock
from eq_core.egress import EgressDenied, EgressGuard
from eq_safety.resources.pack import (
    _PHONE,
    _TEXT_LINE,
    PRIMARY_KINDS,
    PackError,
    _OneMeaningLoader,
)
from eq_safety.resources.present import REGISTRY_FILE, country_code
from eq_safety.resources.registry import CrisisRegistry, https_host
from eq_safety.resources.signing import TRUSTED_SIGNERS, verify_signature

log = logging.getLogger("eq_safety")

SCOPE = "crisis_resource_lookup"
CONSENT_FILE = "consent.db"  # the consent ledger (T-S1-04): every check, grant and revoke is logged there
PERSON = "user"
INTERNATIONAL = "ZZ"
STATE_FILE = "crisis_lookup_state.json"
LOG_FILE = "crisis_lookup_log.jsonl"
ALLOW_FILE = "egress_allow.json"
EGRESS_LOG_FILE = "egress_log.jsonl"
WEEK_MS = 7 * 24 * 60 * 60 * 1000
CLIENT_NAME = "eq-crisis-lookup"  # generic on purpose: it says nothing about the person
MAX_PAGE_BYTES = 2_000_000
MAX_REDIRECTS = 3
TIMEOUT_SECONDS = 10  # for one wait on the network
DEADLINE_SECONDS = 30  # for one whole page, however slowly it trickles in
_LANGUAGE = re.compile(r"[a-z]{2,3}")


def lookup_file(data_dir: Path, country: str) -> Path:
    return Path(data_dir) / f"crisis_lookup_{country}.yaml"


# ---------- consent: starts off, only the person turns it on ----------

def consented(data_dir: Path) -> bool:
    """Off unless the consent ledger says the person allowed it. A missing or damaged ledger means off."""
    path = Path(data_dir) / CONSENT_FILE
    if not path.is_file():
        return False
    try:
        ledger = ConsentLedger(path)
        try:
            return ledger.is_allowed(PERSON, SCOPE, "crisis_lookup")
        finally:
            ledger.close()
    except sqlite3.Error:
        return False


def set_consent(data_dir: Path, granted: bool, *, by: str, clock: Clock) -> None:
    if by != "person":
        raise PermissionError("only the person can change this permission")
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    ledger = ConsentLedger(Path(data_dir) / CONSENT_FILE, clock)
    try:
        if granted:
            ledger.grant(PERSON, SCOPE)
        else:
            ledger.revoke(PERSON, SCOPE)
    finally:
        ledger.close()


# ---------- the lookup file ----------

@dataclass(frozen=True)
class Lookup:
    resource_id: str
    url: str
    pattern: re.Pattern[str]


def load_lookups(path: Path, country: str, signers_file: Path = TRUSTED_SIGNERS) -> tuple[str, list[Lookup]]:
    """(language, lookups). The signature is checked first; a file with any fault is refused whole."""
    content = Path(path).read_bytes()
    verify_signature(content, Path(path).with_name(Path(path).name + ".sig"), signers_file)
    try:
        data = yaml.load(content.decode("utf-8"), Loader=_OneMeaningLoader)
        if data["lookup_format"] != 1 or data["country_code"] != country or not _LANGUAGE.fullmatch(data["language"]):
            raise PackError("wrong format, country or language")
        lookups = []
        for item in data["lookups"]:
            pattern = re.compile(item["pattern"])
            if pattern.groups != 1 or https_host(item["url"]) is None:
                raise PackError("each lookup needs a plain https address and a pattern with one group")
            lookups.append(Lookup(str(item["resource_id"]), item["url"], pattern))
    except (yaml.YAMLError, UnicodeDecodeError, KeyError, TypeError, re.error) as error:
        raise PackError(f"the lookup file is not usable ({type(error).__name__})") from error
    return data["language"], lookups


# ---------- fetching ----------

class LookupFailed(Exception):
    """A page could not be used. The message is a short reason code, never page text."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # redirects are followed by `fetch`, which checks each address first


def _request(url: str, language: str) -> tuple[int, str | None, bytes]:
    """One https request with a verified certificate, no cookies and no proxy: (status, redirect target, body)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": CLIENT_NAME, "Accept-Language": language})
    stop_at = time.monotonic() + DEADLINE_SECONDS
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            body = bytearray()
            while len(body) <= MAX_PAGE_BYTES:
                if time.monotonic() > stop_at:
                    raise TimeoutError("the page took too long")
                chunk = response.read1(65536)
                if not chunk:
                    break
                body += chunk
            return response.status, None, bytes(body)
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Location"), b""


def _open(url: str, language: str) -> tuple[int, str | None, bytes]:
    """`_request` with a hard time limit, which also covers a server that sends its headers a byte at a time."""
    done: list[tuple[bool, object]] = []

    def work() -> None:
        try:
            done.append((True, _request(url, language)))
        except Exception as error:  # noqa: BLE001  handed back to the caller
            done.append((False, error))

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(DEADLINE_SECONDS)
    if not done:
        raise TimeoutError("the page took too long")
    ok, value = done[0]
    if not ok:
        raise value
    return value


Opener = Callable[[str, str], tuple[int, str | None, bytes]]


def fetch(url: str, language: str, allowed: set[str], guard: EgressGuard,
          opener: Opener = _open) -> tuple[str, bytes]:
    """(the address that served the page, the page), or LookupFailed.

    Every address, including each redirect, must be on both allow-lists.
    """
    for _ in range(MAX_REDIRECTS + 1):
        if https_host(url) not in allowed:
            raise LookupFailed("domain_not_approved")
        try:
            guard.require_url(url)
            status, location, body = opener(url, language)
            redirected = status in (301, 302, 303, 307, 308) and bool(location)
            if redirected:
                url = urljoin(url, location)
        except EgressDenied as error:
            raise LookupFailed("blocked_by_network_allow_list") from error
        # offline, bad certificate, timeout, a reply that is not proper HTTP, a nonsense redirect address
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise LookupFailed("unreachable") from error
        if redirected:
            continue
        if status != 200:
            raise LookupFailed("unreachable")
        if len(body) > MAX_PAGE_BYTES:
            raise LookupFailed("page_too_large")
        return url, body
    raise LookupFailed("too_many_redirects")


# ---------- parsing: deterministic, and a page is only ever data ----------

class _VisibleText(HTMLParser):
    HIDDEN = ("script", "style", "template", "noscript")

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in self.HIDDEN

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def visible_text(page: bytes) -> str:
    reader = _VisibleText()
    reader.feed(page.decode("utf-8", errors="replace"))
    reader.close()
    return " ".join(" ".join(reader.parts).split())


def same_contact(a: str, b: str) -> bool:
    """Phone numbers that differ only in spacing, brackets or hyphens are the same number."""
    def plain(value: str) -> str:
        return value if value.startswith("https://") else re.sub(r"[ ()-]", "", value).lower()

    return plain(a) == plain(b)


def parse_contact(page: bytes, name: str, kind: str, pattern: re.Pattern[str], allowed: set[str]) -> str:
    """The one contact the page gives for this entry, or LookupFailed if it is missing or ambiguous (rule V2)."""
    text = visible_text(page)
    if " ".join(name.split()).lower() not in text.lower():
        raise LookupFailed("name_not_on_page")
    found: list[str] = []
    for match in pattern.finditer(text):
        value = (match.group(1) or "").strip()
        if value and not any(same_contact(value, other) for other in found):
            found.append(value)
            if len(found) > 1:  # already ambiguous; a page full of numbers is not worth reading further
                break
    if len(found) != 1:
        raise LookupFailed("ambiguous" if found else "contact_not_found")
    contact = found[0]
    if kind in ("chat", "directory"):
        valid = https_host(contact) in allowed
    else:
        valid = bool((_TEXT_LINE if kind == "text_line" else _PHONE).fullmatch(contact)
                     and sum(ch.isdigit() for ch in contact) >= 2)
    if not valid:
        raise LookupFailed("not_a_valid_contact")
    return contact


# ---------- verifying and storing ----------

@dataclass(frozen=True)
class Reading:
    url: str
    domain: str
    government: bool
    contact: str
    content_hash: str


@dataclass(frozen=True)
class Result:
    resource_id: str
    outcome: str  # verified, updated, pending, rejected, unavailable
    reason: str = ""


def refresh(data_dir: Path, country: str, *, clock: Clock, guard: EgressGuard,
            signers_file: Path = TRUSTED_SIGNERS, opener: Opener = _open) -> list[Result]:
    """Look up every listed entry for one country now. Raises PermissionError if the person has not turned it on."""
    if not consented(data_dir):
        raise PermissionError(f"online lookup is off (permission '{SCOPE}')")
    data_dir, country = Path(data_dir), country_code(country)
    language, lookups = load_lookups(lookup_file(data_dir, country), country, signers_file)
    registry = CrisisRegistry(data_dir / REGISTRY_FILE, clock=clock)
    try:
        results = []
        for resource_id in dict.fromkeys(item.resource_id for item in lookups):
            if not consented(data_dir):  # turned off while running
                break
            mine = [item for item in lookups if item.resource_id == resource_id]
            results.append(_refresh_one(registry, country, resource_id, mine, language, clock, guard, opener,
                                        data_dir / LOG_FILE))
    finally:
        registry.close()
    if any(r.outcome != "unavailable" for r in results):  # a run that reached nothing is tried again
        (data_dir / STATE_FILE).write_text(
            json.dumps({"last_run": {**_last_runs(data_dir), country: clock.now_ms()}}), encoding="utf-8")
    return results


def _refresh_one(registry, country, resource_id, lookups, language, clock, guard, opener, log_file) -> Result:
    with registry.transaction() as db:
        entry = db.execute("SELECT * FROM crisis_resources WHERE resource_id = ? AND country_code = ? "
                           "AND verification IN ('verified','unreviewed_seed') AND status IN ('active','stale')",
                           (resource_id, country)).fetchone()
        sources = {row["domain"].lower(): row["kind"] for row in db.execute(
            "SELECT domain, kind FROM crisis_source_allowlist WHERE country_code = ?", (country,))}
        version = _pack_version(db, country)
    if entry is None:
        return Result(resource_id, "rejected", "no_such_entry")
    readings: list[Reading] = []
    reason = "no_source"
    for item in lookups:
        domain = https_host(item.url)
        try:
            served_by, page = fetch(item.url, language, set(sources), guard, opener)  # rule V1
            contact = parse_contact(page, entry["name"], entry["kind"], item.pattern, set(sources))  # V2, V6
            # the source is whoever served the page, which after a redirect is not the one that was asked
            server = https_host(served_by)
            readings.append(Reading(served_by, server, sources[server] == "government", contact,
                                    hashlib.sha256(page).hexdigest()))
            reason = "read"
        except LookupFailed as error:
            reason = str(error)
        except Exception as error:  # noqa: BLE001  one bad page must not stop the others
            log.warning("a crisis resource page could not be processed (%s)", type(error).__name__)
            reason = "failed"
        _record(log_file, clock, domain, reason)
        reason = reason if not readings else "read"
    if not readings:
        return Result(resource_id, "unavailable", reason)
    return _decide(registry, entry, version, readings, clock.now_ms())


def _pack_version(db, country: str) -> int | None:
    row = db.execute("SELECT version FROM crisis_packs WHERE country_code = ?", (country,)).fetchone()
    return row[0] if row else None


def _unchanged(db, entry, version: int | None) -> bool:
    """Is the entry still exactly what it was before the pages were fetched? Must be asked inside the write."""
    row = db.execute("SELECT * FROM crisis_resources WHERE resource_id = ?", (entry["resource_id"],)).fetchone()
    return row is not None and tuple(row) == tuple(entry) and _pack_version(db, entry["country_code"]) == version


def _decide(registry: CrisisRegistry, entry, version, readings: list[Reading], now: int) -> Result:
    """Rules V3 and V4. Only an accepted reading changes the entry; everything else leaves it exactly as it is."""
    resource_id, current = entry["resource_id"], entry["contact"]
    overtaken = Result(resource_id, "rejected", "entry_changed_during_lookup")
    if any(not same_contact(r.contact, readings[0].contact) for r in readings):
        held = _hold(registry, entry, version, [r for r in readings if not same_contact(r.contact, current)], now)
        return Result(resource_id, "pending", "sources_disagree") if held else overtaken
    changed = not same_contact(readings[0].contact, current)
    independent = len({r.domain for r in readings}) >= 2
    government = any(r.government for r in readings)
    main = entry["kind"] in PRIMARY_KINDS
    # a main number that even one government page now gives differently is held, so that the person hears of it
    if changed and main and (independent or government):
        held = _hold(registry, entry, version, readings, now)
        return Result(resource_id, "pending", "main_number_would_change") if held else overtaken
    if not (independent or (not changed and government)):
        return Result(resource_id, "rejected", "not_enough_sources")
    best = next((r for r in readings if r.government), readings[0])
    with registry.transaction() as db:
        if not _unchanged(db, entry, version):  # for example a new pack withdrew it while the pages loaded
            return overtaken
        # an approval was for the old contact, so a new one has none
        db.execute("UPDATE crisis_resources SET contact = ?, source_url = ?, source_domain = ?, content_hash = ?, "
                   "retrieved_at = ?, last_verified_at = ?, verification = 'verified', status = 'active', "
                   "reviewer_approval_id = ? WHERE resource_id = ?",
                   (best.contact if changed else current, best.url, best.domain, best.content_hash, now, now,
                    None if changed else entry["reviewer_approval_id"], resource_id))
        for rule in ("V1", "V2", "V3", "V7"):
            db.execute("INSERT OR REPLACE INTO crisis_resource_checks VALUES (?, ?, ?, ?, 'pass', ?)",
                       (f"{resource_id}-{rule}-{now}", resource_id, now, rule, best.content_hash))
        prefix = resource_id + HELD
        db.execute("DELETE FROM crisis_resources WHERE substr(resource_id, 1, ?) = ? AND verification = 'pending'",
                   (len(prefix), prefix))
    return Result(resource_id, "updated" if changed else "verified")


HELD = ".pending-"  # in the id of a row the refresher is holding (a pack's own pending entries have no such id)


def _hold(registry: CrisisRegistry, entry, version, readings: list[Reading], now: int) -> bool:
    """Keep what was found as a `pending` row, which is never shown. The entry in use is not touched."""
    with registry.transaction() as db:
        if not _unchanged(db, entry, version):
            return False
        for r in readings:
            held_id = f"{entry['resource_id']}{HELD}{hashlib.sha256(r.contact.encode()).hexdigest()[:8]}"
            db.execute("INSERT OR REPLACE INTO crisis_resources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending','active',NULL)",
                       (held_id, entry["country_code"], entry["region"], entry["kind"], entry["name"], r.contact,
                        entry["hours"], entry["languages"], r.url, r.domain, r.content_hash, now, now))
    return True


def held_changes(data_dir: Path) -> list[tuple[str, str]]:
    """(country, name) of every change waiting for a person's decision."""
    path = Path(data_dir) / REGISTRY_FILE
    if not path.is_file():
        return []
    registry = CrisisRegistry(path, clock=SystemClock(), busy_timeout=0.5)
    try:
        with registry.transaction() as db:
            return [(row[0], row[1]) for row in db.execute(
                "SELECT DISTINCT country_code, name FROM crisis_resources WHERE verification = 'pending' "
                "AND instr(resource_id, ?) > 0 ORDER BY country_code, name", (HELD,))]
    finally:
        registry.close()


def _record(log_file: Path, clock: Clock, domain: str | None, result: str) -> None:
    """Domain, time and result only (file 13 section 9)."""
    with log_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": clock.now_ms(), "domain": domain, "result": result}) + "\n")


# ---------- weekly ----------

def _last_runs(data_dir: Path) -> dict:
    try:
        runs = json.loads((Path(data_dir) / STATE_FILE).read_text(encoding="utf-8"))["last_run"]
        return runs if isinstance(runs, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def due(data_dir: Path, country: str, now_ms: int) -> bool:
    """Turned on, there is a lookup file, and the last run was a week ago or more."""
    last = _last_runs(data_dir).get(country)
    return (consented(data_dir) and lookup_file(data_dir, country).is_file()
            and (not isinstance(last, int) or now_ms - last >= WEEK_MS or last > now_ms))


def network_guard(data_dir: Path, clock: Clock) -> EgressGuard:
    return EgressGuard(Path(data_dir) / ALLOW_FILE, Path(data_dir) / EGRESS_LOG_FILE, clock)


def weekly(data_dir: Path, country: str, stop: threading.Event, *, clock: Clock | None = None,
           check_every: float = 3600) -> None:
    """Run in a background thread while the chat is open: look up when a week has passed. Never raises."""
    clock = clock or SystemClock()
    while True:
        for code in (country, INTERNATIONAL):  # the international directory is shown too, so it is checked too
            try:
                if due(data_dir, code, clock.now_ms()):
                    refresh(data_dir, code, clock=clock, guard=network_guard(data_dir, clock))
            except Exception as error:  # noqa: BLE001  a failed lookup leaves the registry as it was
                log.warning("crisis resource lookup failed (%s)", type(error).__name__)
        if stop.wait(check_every):
            return


def held_warnings(data_dir: Path) -> list[str]:
    """What to tell the person about changes that are being held (rule V4). Never raises."""
    try:
        held = held_changes(data_dir)
    except Exception as error:  # noqa: BLE001
        log.warning("held crisis changes could not be read (%s)", type(error).__name__)
        return []
    return [f"The online details for {name} ({country}) differ from the ones EQ holds. EQ keeps showing the old "
            "ones until the change is approved." for country, name in held]


# ---------- the command a person runs ----------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eq-crisis-lookup", description="Online lookup of crisis helplines.")
    parser.add_argument("--data-dir", type=Path, required=True, help="the chat data folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("on", help="allow weekly online lookup")
    commands.add_parser("off", help="stop online lookup")
    for name, text in (("allow", "let this Mac reach the approved sources of a country"), ("run", "look up now")):
        commands.add_parser(name, help=text).add_argument("country")
    args = parser.parse_args(argv)
    clock = SystemClock()
    if args.command in ("on", "off"):
        set_consent(args.data_dir, args.command == "on", by="person", clock=clock)
        print(f"Online lookup is now {args.command}.")
        return 0
    try:
        country = country_code(args.country)
        guard = network_guard(args.data_dir, clock)
        if args.command == "allow":
            registry = CrisisRegistry(args.data_dir / REGISTRY_FILE, clock=clock)
            try:
                with registry.transaction() as db:
                    domains = [row[0] for row in db.execute(
                        "SELECT domain FROM crisis_source_allowlist WHERE country_code = ? ORDER BY domain", (country,))]
            finally:
                registry.close()
            for domain in domains:
                guard.add_entry(domain, f"crisis resource lookup for {country}", created_by="person")
                print(f"This Mac may now reach {domain}")
            if not domains:
                print(f"No approved sources for {country}. Install its country pack first.")
            return 0 if domains else 1
        results = refresh(args.data_dir, country, clock=clock, guard=guard)
    except (PermissionError, OSError, ValueError) as error:
        print(f"Lookup did not run: {error}", file=sys.stderr)
        return 1
    for r in results:
        print(f"{r.resource_id}: {r.outcome} {r.reason}".rstrip())
    if any(r.outcome == "pending" for r in results):
        print("A change is waiting for your decision. The old details are still the ones shown.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
