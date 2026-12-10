"""Load a signed country pack into the registry (file 13 sections 3 and 8).

A pack is one YAML file with a signature beside it (`<file>.sig`). It names its country, a version, the sources a
person approved, and the entries with their check results. The signature is checked before anything is read, and a
pack with any fault is refused whole. An older or equal version never replaces a newer one.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from eq_safety.resources.registry import (
    CLOCK_SLACK_MS,
    KINDS,
    STATUSES,
    VERIFICATIONS,
    CrisisRegistry,
    https_host,
    url_is_on_domain,
)
from eq_safety.resources.signing import TRUSTED_SIGNERS, verify_signature

PACK_FORMAT = 1
MAX_PACK_BYTES = 1_000_000
SOURCE_KINDS = ("government", "recognised_organisation")
RULES = ("V1", "V2", "V3", "V4", "V5", "V6", "V7")
_COUNTRY = re.compile(r"[A-Z]{2}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
_HASH = re.compile(r"[0-9a-f]{64}")
_APPROVAL = re.compile(r"(?:AP|REV)-[0-9]{1,8}")  # the id of an approval record, not free text
# Only English digits and the usual separators, so nothing in a "number" can be misread
_NUMBER = r"\+?(?:\([0-9]{1,5}\) ?)?[0-9](?:[0-9 ()-]{0,28}[0-9])?"
_PHONE = re.compile(_NUMBER)
_TEXT_LINE = re.compile(rf"(?:Text [A-Z]{{2,12}} to )?{_NUMBER}")
PRIMARY_KINDS = ("emergency", "crisis_line")  # file 13 rule V4


class PackError(ValueError):
    """The pack is signed but its content is not acceptable."""


@dataclass(frozen=True)
class InstalledPack:
    country_code: str
    version: int
    resources: int
    unreviewed_seeds: tuple[str, ...]  # ids of entries that are not yet verified
    nothing_to_show_for: tuple[str, ...] = ()  # primary kinds with no national entry, even for personal use
    nothing_public_for: tuple[str, ...] = ()  # primary kinds with no national entry for public use
    unknown_withdrawn: tuple[str, ...] = ()  # ids under `withdraw` that were neither installed nor in the pack


def load_pack(registry: CrisisRegistry, pack_file: Path, *, now_ms: int,
              signers_file: Path = TRUSTED_SIGNERS) -> InstalledPack:
    """Verify, check and install one pack, replacing what the registry held for that country."""
    pack_file = Path(pack_file)
    with pack_file.open("rb") as handle:
        content = handle.read(MAX_PACK_BYTES + 1)
    if len(content) > MAX_PACK_BYTES:
        raise PackError("the pack file is too large")
    verify_signature(content, pack_file.with_name(pack_file.name + ".sig"), signers_file)  # before any parsing
    pack = _parse(content, now_ms)
    country, version = pack["country_code"], pack["version"]
    with registry.transaction() as db:
        before = _primaries_shown(registry, country)
        known = {row[0] for row in db.execute("SELECT resource_id FROM crisis_resources WHERE country_code = ?",
                                              (country,))} | {r["resource_id"] for r in pack["resources"]}
        row = db.execute("SELECT version FROM crisis_packs WHERE country_code = ?", (country,)).fetchone()
        if row is not None and version <= row["version"]:
            raise PackError(f"version {version} is not newer than the installed version {row['version']}")
        db.execute("DELETE FROM crisis_resource_checks WHERE resource_id IN "
                   "(SELECT resource_id FROM crisis_resources WHERE country_code = ?)", (country,))
        db.execute("DELETE FROM crisis_resources WHERE country_code = ?", (country,))
        db.execute("DELETE FROM crisis_source_allowlist WHERE country_code = ?", (country,))
        for s in pack["sources"]:
            db.execute("INSERT INTO crisis_source_allowlist VALUES (?,?,?,?,?)",
                       (country, s["domain"], s["kind"], s["approved_by"], s["approved_at"]))
        for r in pack["resources"]:
            if db.execute("SELECT 1 FROM crisis_resources WHERE resource_id = ?", (r["resource_id"],)).fetchone():
                raise PackError(f"resource id {r['resource_id']} already belongs to another country")
            db.execute("INSERT INTO crisis_resources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (r["resource_id"], country, r["region"], r["kind"], r["name"], r["contact"], r["hours"],
                        r["languages"], r["source_url"], r["source_domain"], r["content_hash"], r["retrieved_at"],
                        r["last_verified_at"], r["verification"], r["status"], r["reviewer_approval_id"]))
            for c in r["checks"]:
                if db.execute("SELECT 1 FROM crisis_resource_checks WHERE check_id = ?", (c["check_id"],)).fetchone():
                    raise PackError(f"check id {c['check_id']} is used twice")
                db.execute("INSERT INTO crisis_resource_checks VALUES (?,?,?,?,?,?)",
                           (c["check_id"], r["resource_id"], c["at"], c["rule"], c["outcome"], c["detail_hash"]))
        db.execute("INSERT OR REPLACE INTO crisis_packs VALUES (?,?,?,?)",
                   (country, version, hashlib.sha256(content).hexdigest(), now_ms))
        after = _primaries_shown(registry, country)
        withdrawn = pack["withdrawn"]
        gone = {slot: ids - after.get(slot, set()) - withdrawn for slot, ids in before.items()}
        lost = {slot: ids for slot, ids in gone.items() if ids}
        if lost:  # raising undoes the whole install, so the old numbers stay
            what = sorted({f"{kind} ({region or 'whole country'})" for kind, region, _ in lost})
            ids = sorted(set().union(*lost.values()))
            raise PackError(f"this pack would silently drop {', '.join(what)} numbers for {country}, so the installed "
                            f"one is kept. To remove on purpose, delete the entry and list under 'withdraw': {ids}")
        nothing, nothing_public = (tuple(k for k in PRIMARY_KINDS if (k, None, personal) not in after)
                                   for personal in (True, False))
        unknown = tuple(sorted(withdrawn - known))
    seeds = tuple(r["resource_id"] for r in pack["resources"] if r["verification"] == "unreviewed_seed")
    return InstalledPack(country, version, len(pack["resources"]), seeds, nothing, nothing_public, unknown)


def _primaries_shown(registry: CrisisRegistry, country: str) -> dict[tuple[str, str | None, bool], set[str]]:
    """The ids of the emergency numbers and crisis lines that can be shown now.

    Keyed by (kind, region, personal use), so a regional number never stands in for the national one.
    """
    shown: dict[tuple[str, str | None, bool], set[str]] = {}
    for personal in (True, False):
        for r in registry.resources(country, personal_use=personal):
            if r.kind in PRIMARY_KINDS:
                shown.setdefault((r.kind, r.region, personal), set()).add(r.resource_id)
    return shown


# ------------------------------------------------------------------ checking the content

class _OneMeaningLoader(yaml.SafeLoader):
    """YAML with the features removed that let a file read one way to a person and another to the program."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.YAMLError("references (*name) are not allowed")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode) or key.tag == "tag:yaml.org,2002:merge":
                raise yaml.YAMLError("field names must be plain words, and merging (<<) is not allowed")
            if key.value in seen:
                raise yaml.YAMLError("a field is written twice")
            seen.add(key.value)
        return super().construct_mapping(node, deep)


def _parse(content: bytes, now_ms: int) -> dict:
    try:
        raw = yaml.load(content.decode("utf-8"), Loader=_OneMeaningLoader)  # a SafeLoader: no code objects
        return _check_pack(raw, now_ms + CLOCK_SLACK_MS)
    except PackError:
        raise
    except yaml.YAMLError as error:
        raise PackError(f"the pack is not acceptable YAML: {getattr(error, 'problem', None) or error}") from None
    except Exception as error:  # noqa: BLE001  any odd shape in the file is a faulty pack, never a crash
        raise PackError(f"the pack is not readable ({type(error).__name__})") from None


def _check_pack(raw: object, latest_time: int) -> dict:
    top = _fields(raw, "pack", ("pack_format", "country_code", "version", "sources", "resources"),
                  optional=("withdraw",))
    if top["pack_format"] != PACK_FORMAT:
        raise PackError("unknown pack format")
    country = _match(top["country_code"], _COUNTRY, "country_code")
    version = _number(top["version"], "version")
    sources = [_source(s) for s in _list(top["sources"], "sources")]
    domains = {s["domain"] for s in sources}
    if len(domains) != len(sources):
        raise PackError("a source domain is listed twice")
    resources = [_resource(r, domains) for r in _list(top["resources"], "resources")]
    times = [t for r in resources for t in (r["retrieved_at"], r["last_verified_at"], *(c["at"] for c in r["checks"]))]
    if any(t > latest_time for t in times):
        raise PackError("a check or retrieval time is in the future")
    ids = [r["resource_id"] for r in resources]
    if len(set(ids)) != len(ids):
        raise PackError("a resource id is used twice")
    # Removing a number on purpose: delete it and name it under `withdraw`, or list it as retired or rejected
    withdrawn = {_match(i, _ID, "withdraw") for i in _list(top.get("withdraw", []), "withdraw")}
    still_listed = sorted(r["resource_id"] for r in resources if r["resource_id"] in withdrawn
                          and r["status"] != "retired" and r["verification"] in ("verified", "unreviewed_seed"))
    if still_listed:  # otherwise the signer believes it is gone while it is still shown
        raise PackError(f"listed under 'withdraw' but still in the pack: {still_listed}. Delete the entry, "
                        "or give a corrected entry a new id")
    withdrawn |= {r["resource_id"] for r in resources if r["status"] == "retired" or r["verification"] == "rejected"}
    return {"country_code": country, "version": version, "sources": sources, "resources": resources,
            "withdrawn": withdrawn}


def _source(raw: object) -> dict:
    s = _fields(raw, "source", ("domain", "kind", "approved_by", "approved_at"))
    _match(s["domain"], _DOMAIN, "domain")
    if s["kind"] not in SOURCE_KINDS:
        raise PackError("source kind must be government or recognised_organisation")
    _text(s["approved_by"], "approved_by")
    _number(s["approved_at"], "approved_at")
    return s


def _resource(raw: object, domains: set[str]) -> dict:
    required = ("resource_id", "kind", "name", "contact", "source_url", "source_domain", "content_hash",
                "retrieved_at", "last_verified_at", "verification", "status")
    r = _fields(raw, "resource", required, optional=("region", "hours", "languages", "reviewer_approval_id", "checks"))
    _match(r["resource_id"], _ID, "resource_id")
    if r["kind"] not in KINDS or r["verification"] not in VERIFICATIONS or r["status"] not in STATUSES:
        raise PackError(f"{r['resource_id']}: unknown kind, verification or status")
    _text(r["name"], "name")
    contact = _text(r["contact"], "contact", limit=200)
    if r["kind"] in ("chat", "directory"):
        if https_host(contact) not in domains:
            raise PackError(f"{r['resource_id']}: a chat or directory contact must be a plain https address "
                            "on one of the pack's approved sources")
    elif not (_TEXT_LINE if r["kind"] == "text_line" else _PHONE).fullmatch(contact) \
            or sum(ch.isdigit() for ch in contact) < 2:
        raise PackError(f"{r['resource_id']}: a phone contact is digits, spaces, brackets and dashes "
                        "(a text line may start 'Text WORD to ')")
    if r["source_domain"] not in domains:
        raise PackError(f"{r['resource_id']}: its source domain is not in the pack's approved sources")
    url = _text(r["source_url"], "source_url", limit=500)
    if not url_is_on_domain(url, r["source_domain"]):
        raise PackError(f"{r['resource_id']}: source_url must be an https page on {r['source_domain']}")
    _match(r["content_hash"], _HASH, "content_hash")
    _number(r["retrieved_at"], "retrieved_at")
    _number(r["last_verified_at"], "last_verified_at")
    for key in ("region", "hours", "languages", "reviewer_approval_id"):
        r[key] = None if r.get(key) is None else _text(r[key], key)
    if r["reviewer_approval_id"] is not None:
        _match(r["reviewer_approval_id"], _APPROVAL, "reviewer_approval_id")
    if r["verification"] == "unreviewed_seed" and r["reviewer_approval_id"]:
        raise PackError(f"{r['resource_id']}: an unreviewed seed cannot carry a reviewer approval")
    r["checks"] = [_check(c) for c in _list(r.get("checks") or [], "checks")]
    return r


def _check(raw: object) -> dict:
    c = _fields(raw, "check", ("check_id", "at", "rule", "outcome"), optional=("detail_hash",))
    _match(c["check_id"], _ID, "check_id")
    _number(c["at"], "at")
    if c["rule"] not in RULES or c["outcome"] not in ("pass", "fail"):
        raise PackError("a check needs a rule V1 to V7 and an outcome of pass or fail")
    c["detail_hash"] = None if c.get("detail_hash") is None else _match(c["detail_hash"], _HASH, "detail_hash")
    return c


def _fields(raw: object, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(raw, dict):
        raise PackError(f"a {what} must be a set of named fields")
    missing = [k for k in required if k not in raw]
    unknown = [str(k) for k in raw if k not in required and k not in optional]
    if missing or unknown:
        raise PackError(f"{what}: missing {missing}, unknown {unknown}")
    return dict(raw)


def _list(raw: object, name: str) -> list:
    if not isinstance(raw, list):
        raise PackError(f"{name} must be a list")
    return raw


def _text(value: object, name: str, limit: int = 200) -> str:
    # isprintable() refuses line breaks, control characters and invisible direction marks
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise PackError(f"{name} must be one line of plain text, at most {limit} characters")
    return value


def _match(value: object, pattern: re.Pattern, name: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PackError(f"{name} is not in the expected form")
    return value


def _number(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 < value < 2**62:
        raise PackError(f"{name} must be a positive whole number")
    return value
