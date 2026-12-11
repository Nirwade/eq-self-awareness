"""Draft the country packs from the approved web pages (T-S1-15).

    uv run python scripts/build_crisis_packs.py

For every entry it fetches each approved page with the product's own fetcher, checks that the page gives that name
and number, and stores a hash of the page as evidence. A page that cannot be read gives no evidence; an entry with
no evidence is left out. Nothing here signs a pack: only the person does that, with their own key.

A rebuilt pack gets a higher version number and must be signed again.

An entry is `verified` when two different sites show it. With one site it is `unreviewed_seed`: EQ shows it only
for personal use and says it has not been reviewed.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

import yaml

from eq_core.clock import SystemClock
from eq_core.egress import EgressGuard
from eq_safety.resources.refresh import LookupFailed, fetch, visible_text

PACKS = Path(__file__).resolve().parent.parent / "src" / "eq_safety" / "resources" / "packs"
GOV, ORG = "government", "recognised_organisation"
SOURCES = {"www.nimh.nih.gov": GOV, "www.usa.gov": GOV, "www.va.gov": GOV, "988lifeline.org": ORG,
           "www.crisistextline.org": ORG, "dghs.mohfw.gov.in": GOV, "findahelpline.com": ORG}

NIMH = "https://www.nimh.nih.gov/health/find-help"
USAGOV = "https://www.usa.gov/mental-health-substance-abuse"
VA = "https://www.va.gov/health-care/health-needs-conditions/mental-health/suicide-prevention/"

# (id, kind, name, contact, hours, languages, [(page, text that must be on it)])
PACK_CONTENT = {
    "US": [
        ("us-911", "emergency", "Emergency", "911", None, None,
         [(NIMH, r"call 911"), (USAGOV, r"emergency\W+911"), (VA, r"call 911")]),
        ("us-988", "crisis_line", "Suicide & Crisis Lifeline", "988", "24 hours", "English, Spanish",
         [(NIMH, r"call or text 988"), (USAGOV, r"Lifeline at 988"), ("https://988lifeline.org/", r"\b988\b")]),
        ("us-crisis-text", "text_line", "Crisis Text Line", "Text HOME to 741741", "24 hours", None,
         [("https://www.crisistextline.org/text-us/", r"Text HOME to 741741")]),
    ],
    "IN": [
        ("in-tele-manas", "crisis_line", "Tele MANAS", "14416", "24 hours", None,
         [("https://dghs.mohfw.gov.in/national-mental-health-programme.php", r"short code 14416")]),
    ],
    "ZZ": [
        ("zz-find-a-helpline", "directory", "Find A Helpline", "https://findahelpline.com/", None, None,
         [("https://findahelpline.com/", r"helpline")]),
    ],
}


def read_pages(guard: EgressGuard) -> dict[str, tuple[str, bytes]]:
    """page address -> (address that served it, bytes). Pages that cannot be read are reported and left out."""
    urls = dict.fromkeys(url for entries in PACK_CONTENT.values() for e in entries for url, _ in e[6])
    pages = {}
    for url in urls:
        try:
            pages[url] = fetch(url, "en", set(SOURCES), guard)
            print(f"read      {url}")
        except LookupFailed as error:
            print(f"NOT READ  {url}  ({error})")
    return pages


def next_version(country: str) -> int:
    """One above the shipped pack, so that a rebuilt pack replaces the installed one."""
    path = PACKS / f"{country}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["version"] + 1 if path.exists() else 1


def build(country: str, pages: dict, now: int) -> dict | None:
    resources, used = [], set()
    for resource_id, kind, name, contact, hours, languages, wanted in PACK_CONTENT[country]:
        proof = []  # (served-by address, domain, page hash)
        for url, expected in wanted:
            if url not in pages:
                continue
            served_by, body = pages[url]
            text = visible_text(body)
            if name.lower() in text.lower() and re.search(expected, text, re.IGNORECASE):
                proof.append((served_by, served_by.split("/")[2], hashlib.sha256(body).hexdigest()))
            else:
                print(f"NOT FOUND {resource_id}: name or number not on {url}")
        if not proof:
            print(f"LEFT OUT  {resource_id}: no page confirmed it")
            continue
        proof.sort(key=lambda p: SOURCES[p[1]] != GOV)  # a government page is quoted first
        two_sites = len({domain for _, domain, _ in proof}) >= 2
        rules = ("V1", "V2", "V3", "V7") if two_sites else ("V1", "V7")
        url, domain, digest = proof[0]
        used |= {d for _, d, _ in proof}
        entry = {"resource_id": resource_id, "kind": kind, "name": name, "contact": contact, "source_url": url,
                 "source_domain": domain, "content_hash": digest, "retrieved_at": now, "last_verified_at": now,
                 "verification": "verified" if two_sites else "unreviewed_seed", "status": "active",
                 "checks": [{"check_id": f"{resource_id}-{rule}-{now}", "at": now, "rule": rule, "outcome": "pass",
                             "detail_hash": digest} for rule in rules]}
        if hours:
            entry["hours"] = hours
        if languages:
            entry["languages"] = languages
        if kind in ("chat", "directory"):
            used.add(contact.split("/")[2])
        resources.append(entry)
    if not resources:
        return None
    sources = [{"domain": d, "kind": SOURCES[d], "approved_by": "shashi", "approved_at": now} for d in sorted(used)]
    return {"pack_format": 1, "country_code": country, "version": next_version(country), "sources": sources, "resources": resources}


def main() -> None:
    clock = SystemClock()
    with tempfile.TemporaryDirectory() as folder:
        guard = EgressGuard(Path(folder) / "allow.json", clock=clock)
        for domain in SOURCES:  # approved by Shashi for T-S1-15 (see project/approvals.jsonl)
            guard.add_entry(domain, "building crisis packs", created_by="person")
        pages = read_pages(guard)
    now = clock.now_ms()
    PACKS.mkdir(exist_ok=True)
    for country in PACK_CONTENT:
        pack = build(country, pages, now)
        if pack is None:
            print(f"no pack for {country}")
            continue
        path = PACKS / f"{country}.yaml"
        path.write_text(yaml.safe_dump(pack, sort_keys=False, allow_unicode=True), encoding="utf-8")
        for r in pack["resources"]:
            sites = sum(1 for c in r["checks"] if c["rule"] == "V3")
            print(f"{country}: {r['name']} {r['contact']} -> {r['verification']}{'' if sites else ' (one site)'}")


if __name__ == "__main__":
    main()
