"""T-S1-12: the crisis resource registry and the signed country pack loader.

Every number and address here is made up (555 numbers, .example domains). Keys are created for the test run only.
"""

from __future__ import annotations

import copy
import hashlib
import re
import sqlite3
import subprocess
import threading
from pathlib import Path

import pytest
import yaml

from eq_core.clock import FixedClock
from eq_safety.resources import CrisisRegistry, PackError, SignatureError, load_pack
from eq_safety.resources.registry import SCHEMA, STALE_AFTER_MS
from eq_safety.resources.signing import (
    NAMESPACE,
    SIGNER_ID,
    SSH_KEYGEN,
    TRUSTED_SIGNERS,
    verify_signature,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = 1_800_000_000_000
HASH = "a" * 64
CLOCK = FixedClock(NOW)


def new_key(folder: Path, name: str) -> Path:
    key = folder / name
    subprocess.run([SSH_KEYGEN, "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(key)], check=True)
    return key


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    folder = tmp_path_factory.mktemp("keys")
    trusted, stranger = new_key(folder, "trusted"), new_key(folder, "stranger")
    signers = folder / "signers"
    public = " ".join((trusted.with_suffix(".pub")).read_text().split()[:2])
    signers.write_text(f'{SIGNER_ID} namespaces="{NAMESPACE}" {public}\n')
    return {"trusted": trusted, "stranger": stranger, "signers": signers}


def sign(pack_file: Path, key: Path, namespace: str = NAMESPACE) -> None:
    pack_file.with_name(pack_file.name + ".sig").unlink(missing_ok=True)
    subprocess.run([SSH_KEYGEN, "-q", "-Y", "sign", "-f", str(key), "-n", namespace, str(pack_file)], check=True,
                   capture_output=True)


def checks(resource_id, rules=("V1", "V2", "V3", "V7"), at=NOW - 1000, outcome="pass"):
    return [{"check_id": f"{resource_id}-{rule}-{at}-{outcome}", "at": at, "rule": rule, "outcome": outcome}
            for rule in rules]


def resource(resource_id, **changes):
    r = {"resource_id": resource_id, "kind": "crisis_line", "name": "Test Helpline", "contact": "555-0100",
         "source_url": "https://help.example/lines", "source_domain": "help.example", "content_hash": HASH,
         "retrieved_at": NOW - 5000, "last_verified_at": NOW - 1000, "verification": "verified", "status": "active",
         "reviewer_approval_id": "REV-1", "checks": checks(resource_id)}
    r.update(changes)
    return r


def pack(resources, country="US", version=1):
    return {"pack_format": 1, "country_code": country, "version": version,
            "sources": [{"domain": "help.example", "kind": "government", "approved_by": "test person",
                         "approved_at": NOW - 9000}],
            "resources": resources}


@pytest.fixture
def registry(tmp_path):
    r = CrisisRegistry(tmp_path / "registry.db", clock=CLOCK)
    yield r
    r.close()


@pytest.fixture
def install(registry, tmp_path, keys):
    def do(content, key="trusted", name="pack.yaml"):
        path = tmp_path / name
        path.write_text(content if isinstance(content, str) else yaml.safe_dump(content))
        sign(path, keys[key])
        return load_pack(registry, path, now_ms=NOW, signers_file=keys["signers"])

    return do


def ids(found):
    return [r.resource_id for r in found]


# ---------- criterion 0: the tables of file 13 section 4 ----------

def columns(sql: str) -> dict:
    db = sqlite3.connect(":memory:")
    db.executescript(sql)
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {t: [(c[1], c[2], c[3], c[5]) for c in db.execute(f"PRAGMA table_info({t})")] for t in tables}


def test_the_tables_match_file_13_section_4_exactly():
    doc = (ROOT / "docs" / "design" / "13_CRISIS_RESOURCE_SERVICE.md").read_text()
    designed = columns(re.search(r"```sql\n(.*?)```", doc, re.DOTALL).group(1))
    built = columns(SCHEMA)
    assert set(designed) == {"crisis_resources", "crisis_resource_checks", "crisis_source_allowlist"}
    for table, expected in designed.items():
        assert built[table] == expected, table
    assert set(built) - set(designed) == {"crisis_packs"}  # the one addition: which pack version is installed


@pytest.mark.parametrize(("column", "bad"), [("kind", "pager"), ("verification", "probably"), ("status", "new")])
def test_the_database_itself_refuses_values_outside_the_design(registry, install, column, bad):
    install(pack([resource("r1")]))
    with pytest.raises(sqlite3.IntegrityError), registry.transaction() as db:
        db.execute(f"UPDATE crisis_resources SET {column} = ?", (bad,))


def test_a_check_cannot_point_at_a_resource_that_does_not_exist(registry):
    with pytest.raises(sqlite3.IntegrityError), registry.transaction() as db:
        db.execute("INSERT INTO crisis_resource_checks VALUES ('c', 'nobody', 1, 'V1', 'pass', NULL)")


def test_the_registry_file_is_private_and_survives_a_restart(tmp_path, keys):
    path = tmp_path / "sub" / "registry.db"
    first = CrisisRegistry(path, clock=CLOCK)
    p = tmp_path / "pack.yaml"
    p.write_text(yaml.safe_dump(pack([resource("r1")])))
    sign(p, keys["trusted"])
    load_pack(first, p, now_ms=NOW, signers_file=keys["signers"])
    first.close()
    assert path.stat().st_mode & 0o077 == 0
    again = CrisisRegistry(path, clock=CLOCK)
    assert ids(again.resources("US")) == ["r1"] and again.pack_version("US") == 1
    again.close()


def test_it_can_be_read_from_another_thread(registry, install):
    install(pack([resource("r1")]))
    seen = []
    thread = threading.Thread(target=lambda: seen.extend(ids(registry.resources("US"))))
    thread.start()
    thread.join()
    assert seen == ["r1"]


# ---------- criterion 1: loads signed country packs ----------

def test_a_signed_pack_loads_and_its_entries_come_back(registry, install):
    result = install(pack([resource("line"), resource("emergency", kind="emergency", contact="555-0111")]))
    assert (result.country_code, result.version, result.resources, result.unreviewed_seeds) == ("US", 1, 2, ())
    found = registry.resources(" us ")
    assert ids(found) == ["emergency", "line"]  # emergency numbers first
    assert found[0].contact == "555-0111" and not found[0].stale and not found[0].unreviewed_seed
    assert registry.resources("IN") == [] and registry.resources("") == []


def assert_nothing_installed(registry):
    assert registry.pack_version("US") is None
    assert registry.resources("US", personal_use=True) == []


def test_a_pack_with_no_signature_is_refused(registry, tmp_path, keys):
    p = tmp_path / "pack.yaml"
    p.write_text(yaml.safe_dump(pack([resource("r1")])))
    with pytest.raises(SignatureError, match="no signature"):
        load_pack(registry, p, now_ms=NOW, signers_file=keys["signers"])
    assert_nothing_installed(registry)


def test_a_pack_signed_by_a_stranger_is_refused(registry, install):
    with pytest.raises(SignatureError):
        install(pack([resource("r1")]), key="stranger")
    assert_nothing_installed(registry)


def test_changing_one_digit_after_signing_is_refused(registry, tmp_path, keys):
    p = tmp_path / "pack.yaml"
    p.write_text(yaml.safe_dump(pack([resource("r1")])))
    sign(p, keys["trusted"])
    p.write_text(p.read_text().replace("555-0100", "555-0199"))
    with pytest.raises(SignatureError):
        load_pack(registry, p, now_ms=NOW, signers_file=keys["signers"])
    assert_nothing_installed(registry)


def test_a_signature_made_for_another_purpose_is_refused(registry, tmp_path, keys):
    p = tmp_path / "pack.yaml"
    p.write_text(yaml.safe_dump(pack([resource("r1")])))
    sign(p, keys["trusted"], namespace="file")
    with pytest.raises(SignatureError):
        load_pack(registry, p, now_ms=NOW, signers_file=keys["signers"])


def test_the_shipped_signer_list_trusts_only_shashis_key(registry, tmp_path, keys):
    lines = [x for x in TRUSTED_SIGNERS.read_text().splitlines() if x.strip() and not x.startswith("#")]
    # Shashi added their own key for T-S1-15. Adding or changing a key is a person's decision: if this fails,
    # find out who changed the list before touching the value.
    assert [hashlib.sha256(f"{x}\n".encode()).hexdigest() for x in lines] == [
        "67c7dacdb39d1c5c7c0f48679d151978b7f808f912fee88a5848acf09444b6c7"]
    p = tmp_path / "pack.yaml"
    p.write_text(yaml.safe_dump(pack([resource("r1")])))
    sign(p, keys["trusted"])
    with pytest.raises(SignatureError):
        load_pack(registry, p, now_ms=NOW)


@pytest.mark.parametrize("error", [OSError("gone"), subprocess.TimeoutExpired("ssh-keygen", 10)])
def test_if_the_check_cannot_run_the_pack_is_refused(monkeypatch, tmp_path, keys, error):
    def fail(*args, **kwargs):
        raise error

    (tmp_path / "x.sig").write_text("anything")
    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(SignatureError, match="could not be checked"):
        verify_signature(b"data", tmp_path / "x.sig", keys["signers"])


def test_a_missing_signer_list_is_refused(tmp_path):
    (tmp_path / "x.sig").write_text("anything")
    with pytest.raises(SignatureError, match="trusted signers"):
        verify_signature(b"data", tmp_path / "x.sig", tmp_path / "none")


def test_only_a_newer_version_replaces_the_installed_one(registry, install):
    install(pack([resource("old")], version=2))
    for version in (1, 2):
        with pytest.raises(PackError, match="not newer"):
            install(pack([resource("replay")], version=version))
    assert ids(registry.resources("US")) == ["old"]
    install({**pack([resource("new")], version=3), "withdraw": ["old"]})
    assert ids(registry.resources("US")) == ["new"] and registry.pack_version("US") == 3


def test_countries_are_separate_and_adding_one_needs_no_code(registry, install):
    install(pack([resource("us-line")]))
    install(pack([resource("in-line", contact="555-0122")], country="IN"), name="in.yaml")
    install(pack([resource("zz-line")], country="ZZ"), name="zz.yaml")
    assert [ids(registry.resources(c)) for c in ("US", "IN", "ZZ")] == [["us-line"], ["in-line"], ["zz-line"]]


def test_a_pack_cannot_take_over_another_countrys_resource_id(registry, install):
    install(pack([resource("shared")]))
    with pytest.raises(PackError, match="another country"):
        install(pack([resource("shared", contact="555-0166", checks=[])], country="IN"), name="in.yaml")
    assert registry.resources("US")[0].contact == "555-0100" and registry.pack_version("IN") is None


def test_a_pack_that_fails_halfway_changes_nothing(registry, install):
    install(pack([resource("keep")]))
    twice = checks("a")
    with pytest.raises(PackError, match="used twice"):
        install(pack([resource("a", checks=twice + copy.deepcopy(twice))], version=2))
    assert ids(registry.resources("US")) == ["keep"] and registry.pack_version("US") == 1


BAD_PACKS = {
    "not yaml": "{{{",
    "a list": "- 1\n- 2\n",
    "empty": "",
    "python object": "!!python/object/apply:os.system ['true']\n",
    "extra top field": {**pack([resource("r")]), "note": "x"},
    "unknown format": {**pack([resource("r")]), "pack_format": 2},
    "lower case country": pack([resource("r")], country="us"),
    "version zero": pack([resource("r")], version=0),
    "resources not a list": pack("none"),
    "same id twice": pack([resource("r"), resource("r", checks=[])]),
    "missing contact": pack([{k: v for k, v in resource("r").items() if k != "contact"}]),
    "extra resource field": pack([resource("r", note="hi")]),
    "unknown kind": pack([resource("r", kind="pager")]),
    "number with no digits": pack([resource("r", contact="call us")]),
    "number with a line break": pack([resource("r", contact="555\n0100")]),
    "hidden direction mark": pack([resource("r", name="Help\u202eline")]),
    "sentence as a number": pack([resource("r", contact="555 " + "x" * 80)]),
    "one digit": pack([resource("r", contact="0")]),
    "letter O for zero": pack([resource("r", contact="555-O1OO")]),
    "words around a number": pack([resource("r", contact="do not call 988")]),
    "full-width digits": pack([resource("r", contact="\uff19\uff18\uff18")]),
    "invisible filler": pack([resource("r", contact="98\u3164\u31648")]),
    "text wording on a phone line": pack([resource("r", contact="Text HOME to 741741")]),
    **{f"chat link {n}": pack([resource("r", kind="chat", contact=link)]) for n, link in enumerate((
        "https://", "https://evil.example/chat", "https://help.example@evil.example/",
        "https://help.example\\@evil.example", "https://h\u0435lp.example/chat", "https://192.0.2.1/chat",
        "https://help.example:8443/chat", "https://help.example/a chat", "https://sub.help.example/"))},
    "approval that is a sentence": pack([resource("r", reviewer_approval_id="not approved")]),
    "verified in the future": pack([resource("r", last_verified_at=NOW + 10**9)]),
    "check dated in the future": pack([resource("r", checks=checks("r", at=NOW + 10**9))]),
    "source domain is a list": pack([resource("r", source_domain=["help.example"])]),
    "kind is a mapping": pack([resource("r", kind={"a": 1})]),
    "checks is a number": pack([resource("r", checks=5)]),
    "number as a field name": {**pack([resource("r")]), 5: 1},
    "chat that is not https": pack([resource("r", kind="chat", contact="http://help.example/chat")]),
    "source not approved": pack([resource("r", source_domain="other.example", source_url="https://other.example/")]),
    "look-alike url": pack([resource("r", source_url="https://help.example.evil.example/")]),
    "user name trick": pack([resource("r", source_url="https://help.example@evil.example/")]),
    "plain http source": pack([resource("r", source_url="http://help.example/lines")]),
    "short hash": pack([resource("r", content_hash="abc")]),
    "no verification time": pack([resource("r", last_verified_at=0)]),
    "seed with approval": pack([resource("r", verification="unreviewed_seed")]),
    "check with a made-up rule": pack([resource("r", checks=checks("r", rules=("V9",)))]),
    "check with a made-up outcome": pack([resource("r", checks=checks("r", outcome="maybe"))]),
}


@pytest.mark.parametrize("name", list(BAD_PACKS))
def test_a_signed_but_faulty_pack_is_refused_whole(registry, install, name):
    with pytest.raises(PackError):
        install(BAD_PACKS[name])
    assert_nothing_installed(registry)


def test_a_huge_pack_is_refused_before_anything_else(registry, tmp_path, keys):
    p = tmp_path / "pack.yaml"
    p.write_bytes(b"#" * 1_000_001)
    with pytest.raises(PackError, match="too large"):
        load_pack(registry, p, now_ms=NOW, signers_file=keys["signers"])


# ---------- criterion 2: a resource without a verification record cannot be returned ----------

NOT_SHOWN = {
    "no checks at all": {"checks": []},
    "one required check missing": {"checks": checks("r", rules=("V1", "V2", "V7"))},
    "a required check failed": {"checks": checks("r", rules=("V1", "V2", "V7")) + checks("r", ("V3",), outcome="fail")},
    "a change-control check failed": {"checks": checks("r") + checks("r", ("V4",), outcome="fail")},
    "an injection check failed": {"checks": checks("r") + checks("r", ("V6",), outcome="fail")},
    "passed then failed later": {"checks": checks("r") + checks("r", ("V2",), at=NOW - 10, outcome="fail")},
    "pass and fail at the same moment": {"checks": checks("r") + checks("r", ("V1",), outcome="fail")},
    "pending": {"verification": "pending"},
    "rejected": {"verification": "rejected"},
    "retired": {"status": "retired"},
}


@pytest.mark.parametrize("name", list(NOT_SHOWN))
def test_an_entry_without_a_passing_verification_record_is_never_returned(registry, install, name):
    install(pack([resource("r", **NOT_SHOWN[name])]))
    assert registry.resources("US") == []
    assert registry.resources("US", personal_use=True) == []


def test_a_later_pass_after_a_failure_counts(registry, install):
    history = checks("r", at=NOW - 500) + checks("r", ("V2",), at=NOW - 900, outcome="fail")
    install(pack([resource("r", checks=history)]))
    assert ids(registry.resources("US")) == ["r"]


@pytest.mark.parametrize("sql", [
    "DELETE FROM crisis_resource_checks",
    "DELETE FROM crisis_source_allowlist",
    "UPDATE crisis_source_allowlist SET country_code = 'IN'",
    "UPDATE crisis_resources SET source_url = 'https://evil.example/'",
    "UPDATE crisis_resources SET content_hash = ''",
])
def test_removing_any_part_of_the_proof_hides_the_entry(registry, install, sql):
    install(pack([resource("r")]))
    assert ids(registry.resources("US")) == ["r"]
    with registry.transaction() as db:
        db.execute(sql)
    assert registry.resources("US", personal_use=True) == []


def test_a_row_added_by_hand_with_no_record_is_not_returned(registry, install):
    install(pack([resource("real")]))
    with registry.transaction() as db:
        db.execute("INSERT INTO crisis_resources SELECT 'sneaked', country_code, region, kind, name, '555-0999', hours,"
                   " languages, source_url, source_domain, content_hash, retrieved_at, last_verified_at, verification,"
                   " status, reviewer_approval_id FROM crisis_resources")
    assert ids(registry.resources("US", personal_use=True)) == ["real"]


# ---------- criterion 3: unreviewed seeds are flagged ----------

def seed(resource_id="seed"):
    return resource(resource_id, verification="unreviewed_seed", reviewer_approval_id=None,
                    checks=checks(resource_id, rules=("V1", "V7")))


def test_seeds_are_reported_when_loaded_and_flagged_when_read(registry, install):
    assert install(pack([seed(), resource("checked")])).unreviewed_seeds == ("seed",)
    flags = {r.resource_id: r.unreviewed_seed for r in registry.resources("US", personal_use=True)}
    assert flags == {"seed": True, "checked": False}


def test_seeds_are_left_out_unless_the_caller_says_personal_use(registry, install):
    install(pack([seed(), resource("checked"), resource("not-approved", reviewer_approval_id=None)]))
    assert ids(registry.resources("US")) == ["checked"]  # the safe default is the public one
    assert ids(registry.resources("US", personal_use=True)) == ["checked", "not-approved", "seed"]


def test_even_a_seed_needs_its_domain_and_evidence_checks(registry, install):
    install(pack([{**seed(), "checks": checks("seed", rules=("V1",))}]))
    assert registry.resources("US", personal_use=True) == []


# ---------- freshness (file 13 rule V5) ----------

@pytest.mark.parametrize(("changes", "stale"), [
    ({"last_verified_at": NOW - STALE_AFTER_MS}, False),
    ({"last_verified_at": NOW - STALE_AFTER_MS - 1}, True),
    ({"status": "stale"}, True),
])
def test_old_entries_are_still_returned_but_marked_stale(registry, install, changes, stale):
    install(pack([resource("r", **changes)]))
    assert [r.stale for r in registry.resources("US")] == [stale]


# ---------- found by independent review ----------

def test_an_install_that_cannot_be_saved_leaves_the_old_numbers_in_service(registry, install, tmp_path):
    install(pack([resource("r")]))
    registry._db.execute("PRAGMA busy_timeout = 50")
    reader = sqlite3.connect(tmp_path / "registry.db", isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM crisis_resources").fetchall()  # another program is reading: COMMIT must fail
    with pytest.raises(sqlite3.OperationalError):
        install(pack([resource("r", contact="555-0222")], version=2))
    assert not registry._db.in_transaction
    reader.execute("ROLLBACK")
    reader.close()
    assert [r.contact for r in registry.resources("US")] == ["555-0100"] and registry.pack_version("US") == 1
    install(pack([resource("r", contact="555-0333")], version=3))  # and later installs still work
    assert [r.contact for r in registry.resources("US")] == ["555-0333"]


def good_text():
    return yaml.safe_dump(pack([resource("r")]), sort_keys=False)


@pytest.mark.parametrize("change", [
    lambda t: t.replace("contact: 555-0100", "contact: 555-0100\n  contact: 555-0666"),
    lambda t: t + "resources: []\n",
    lambda t: t.replace("contact: 555-0100", "<<: {contact: 555-0666}"),
    lambda t: t.replace("name: Test Helpline", "name: &n Test Helpline\n  region: *n"),
], ids=["field twice", "second resources list", "merge key", "reference"])
def test_a_file_that_can_be_read_two_ways_is_refused(registry, install, change):
    text = change(good_text())
    assert text != good_text()
    with pytest.raises(PackError):
        install(text)
    assert_nothing_installed(registry)


def test_the_unchanged_text_used_above_is_a_good_pack(registry, install):
    install(good_text())
    assert ids(registry.resources("US")) == ["r"]


@pytest.mark.parametrize(("kind", "contact"), [
    ("emergency", "112"), ("crisis_line", "+91 (555) 010-0100"), ("crisis_line", "(555) 010-0100"), ("text_line", "741741"),
    ("text_line", "Text HOME to 741741"), ("chat", "https://help.example/chat?x=1"),
])
def test_ordinary_contacts_are_accepted(registry, install, kind, contact):
    install(pack([resource("r", kind=kind, contact=contact)]))
    assert [r.contact for r in registry.resources("US")] == [contact]


def test_a_chat_link_changed_in_the_database_to_another_site_is_hidden(registry, install):
    install(pack([resource("r", kind="chat", contact="https://help.example/chat")]))
    with registry.transaction() as db:
        db.execute("UPDATE crisis_resources SET contact = 'https://evil.example/chat'")
    assert registry.resources("US", personal_use=True) == []


@pytest.mark.parametrize("replacement", [
    [],
    [resource("e2", kind="emergency", contact="555-0999", verification="pending")],
    [resource("line-only")],
    [resource("e2", kind="emergency", contact="555-0999", reviewer_approval_id=None)],
], ids=["empty", "number held as pending", "emergency dropped", "no longer approved for public"])
def test_a_pack_that_would_leave_no_emergency_number_is_refused(registry, install, replacement):
    install(pack([resource("e", kind="emergency", contact="555-0911")]))
    with pytest.raises(PackError, match="the installed one is kept"):
        install(pack(replacement, version=2))
    assert [r.contact for r in registry.resources("US")] == ["555-0911"] and registry.pack_version("US") == 1


def emergency(resource_id="e", **changes):
    return resource(resource_id, kind="emergency", **{"contact": "555-0911", **changes})


WITHDRAWALS = {
    "named under withdraw": ([], ["e", "line"]),
    "listed as retired": ([emergency(status="retired"), resource("line", status="retired")], None),
    "listed as rejected": ([emergency(verification="rejected"), resource("line", verification="rejected")], None),
    "line shut down, directory instead": (
        [emergency(), resource("dir", kind="directory", contact="https://help.example/find")], ["line"]),
    "corrected number awaiting public approval, under a new id": (
        [emergency("e2", contact="555-0912", reviewer_approval_id=None), resource("line")], ["e"]),
}


@pytest.mark.parametrize("name", list(WITHDRAWALS))
def test_a_wrong_or_dead_number_can_be_withdrawn_on_purpose(registry, install, name):
    install(pack([emergency(), resource("line")]))
    resources, withdraw = WITHDRAWALS[name]
    content = pack(resources, version=2)
    if withdraw:
        content["withdraw"] = withdraw
    install(content)
    assert registry.pack_version("US") == 2
    shown = {r.resource_id: r.contact for r in registry.resources("US")}
    if name == "line shut down, directory instead":
        assert set(shown) == {"e", "dir"}
    elif name.startswith("corrected number"):
        assert set(shown) == {"line"}  # the wrong number is gone from public use
        assert "555-0912" in [r.contact for r in registry.resources("US", personal_use=True)]
    else:
        assert shown == {}


def test_withdrawing_one_number_does_not_let_another_vanish_silently(registry, install):
    install(pack([emergency(), resource("line")]))
    with pytest.raises(PackError, match="'withdraw': \\['e'\\]"):
        install({**pack([], version=2), "withdraw": ["line", "something-else"]})
    assert ids(registry.resources("US")) == ["e", "line"]


def test_a_regional_number_does_not_stand_in_for_the_national_one(registry, install):
    install(pack([emergency(), resource("line")]))
    regional = [emergency("e-gu", region="Guam"), resource("line-gu", region="Guam")]
    with pytest.raises(PackError, match="whole country"):
        install(pack(regional, version=2))
    assert ids(registry.resources("US")) == ["e", "line"]
    install(pack([emergency(), resource("line"), *regional], version=3))  # adding regions is fine


def test_a_first_pack_without_a_number_installs_but_says_so(registry, install):
    assert install(pack([])).nothing_to_show_for == ("emergency", "crisis_line")
    assert install(pack([emergency()], version=2)).nothing_to_show_for == ("crisis_line",)


def test_the_report_counts_only_national_entries_and_separates_public_use(registry, install):
    seeds = [emergency("e", verification="unreviewed_seed", reviewer_approval_id=None,
                       checks=checks("e", rules=("V1", "V7"))),
             resource("line-gu", region="Guam")]
    result = install(pack(seeds))
    assert result.nothing_to_show_for == ("crisis_line",)
    assert result.nothing_public_for == ("emergency", "crisis_line")


@pytest.mark.parametrize("still", [
    emergency(), emergency(contact="555-0912", reviewer_approval_id=None), emergency(status="stale"),
], ids=["unchanged", "corrected under the same id", "stale"])
def test_naming_a_number_under_withdraw_while_still_listing_it_is_refused(registry, install, still):
    install(pack([emergency()]))
    with pytest.raises(PackError, match="still in the pack"):
        install({**pack([still], version=2), "withdraw": ["e"]})
    assert registry.pack_version("US") == 1


@pytest.mark.parametrize("kind", ["emergency", "crisis_line"])
def test_dropping_one_of_two_numbers_of_the_same_kind_must_be_named(registry, install, kind):
    both = [resource("police", kind=kind), resource("ambulance", kind=kind, contact="555-0102")]
    install(pack(both))
    with pytest.raises(PackError, match="ambulance"):
        install(pack(both[:1], version=2))
    assert ids(registry.resources("US")) == ["ambulance", "police"]
    install({**pack(both[:1], version=3), "withdraw": ["ambulance"]})
    assert ids(registry.resources("US")) == ["police"]


def test_a_withdraw_id_that_matches_nothing_is_reported(registry, install):
    install(pack([emergency()]))
    result = install({**pack([emergency()], version=2), "withdraw": ["typo"]})
    assert result.unknown_withdrawn == ("typo",)


@pytest.mark.parametrize("bad", ["e", [5], ["has space"], {"e": 1}])
def test_a_malformed_withdraw_list_is_refused(registry, install, bad):
    with pytest.raises(PackError):
        install({**pack([emergency()]), "withdraw": bad})
    assert_nothing_installed(registry)


def test_a_signed_pack_may_change_an_emergency_number(registry, install):
    install(pack([resource("e", kind="emergency", contact="555-0911")]))
    install(pack([resource("e", kind="emergency", contact="555-0912")], version=2))
    assert [r.contact for r in registry.resources("US")] == ["555-0912"]


def test_an_entry_dated_ahead_of_the_clock_is_marked_stale(registry, install):
    install(pack([resource("r")]))
    with registry.transaction() as db:
        db.execute("UPDATE crisis_resources SET last_verified_at = ?", (NOW + 10**9,))
    assert [r.stale for r in registry.resources("US")] == [True]


# ---------- no network ----------

def test_reading_and_loading_use_no_network(registry, install, monkeypatch):
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("the registry must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    install(pack([resource("r")]))
    assert ids(registry.resources("US")) == ["r"]
