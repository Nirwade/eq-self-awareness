"""T-S1-15: the signed US, India and international packs that ship with EQ.

These tests use the real shipped files, their real signatures and the real trusted key. No network.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from eq_core.clock import FixedClock
from eq_safety import Wording
from eq_safety.resources import CrisisRegistry, SignatureError, load_pack
from eq_safety.resources.present import REGISTRY_FILE, LocalResources

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "src" / "eq_safety" / "resources" / "packs"
COUNTRIES = ("US", "IN", "ZZ")
# the websites Shashi approved (AP-00010)
APPROVED_SITES = {"www.nimh.nih.gov", "www.usa.gov", "www.va.gov", "988lifeline.org", "www.crisistextline.org",
                  "dghs.mohfw.gov.in", "findahelpline.com"}


def content(country):
    return yaml.safe_load((PACKS / f"{country}.yaml").read_text())


def entries():
    return {r["resource_id"]: r for c in COUNTRIES for r in content(c)["resources"]}


CLOCK = FixedClock(max(r["retrieved_at"] for r in entries().values()) + 60_000)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("installed")
    registry = CrisisRegistry(folder / REGISTRY_FILE, clock=CLOCK)
    for country in COUNTRIES:
        load_pack(registry, PACKS / f"{country}.yaml", now_ms=CLOCK.now_ms())
    registry.close()
    return folder


def message(data_dir, country, personal_use=True):
    resources = LocalResources(data_dir / REGISTRY_FILE, clock=CLOCK, country=country, personal_use=personal_use)
    return Wording(resources=resources).render("urgent", "message")


def test_the_shipped_entries_are_the_ones_shown_to_shashi():
    assert {i: (r["contact"], r["verification"]) for i, r in entries().items()} == {
        "us-911": ("911", "verified"),
        "us-988": ("988", "verified"),
        "us-crisis-text": ("Text HOME to 741741", "unreviewed_seed"),
        "in-tele-manas": ("14416", "unreviewed_seed"),
        "zz-find-a-helpline": ("https://findahelpline.com/", "unreviewed_seed"),
    }


def test_an_unconfirmed_candidate_is_left_out():
    assert "112" not in [r["contact"] for r in entries().values()]  # no official page could be read for it


@pytest.mark.parametrize("country", COUNTRIES)
def test_only_approved_websites_are_sources_and_a_person_approved_them(country):
    sources = content(country)["sources"]
    assert {s["domain"] for s in sources} <= APPROVED_SITES
    assert {s["approved_by"] for s in sources} == {"shashi"}


def test_every_entry_has_its_evidence():
    for r in entries().values():
        passed = {c["rule"] for c in r["checks"] if c["outcome"] == "pass" and len(c["detail_hash"]) == 64}
        needed = {"V1", "V2", "V3", "V7"} if r["verification"] == "verified" else {"V1", "V7"}
        assert needed <= passed, r["resource_id"]
        assert len(r["content_hash"]) == 64
        assert r["source_url"].startswith(f"https://{r['source_domain']}/")


def test_no_entry_claims_the_public_use_reviewers_approval_yet(data_dir):
    assert not any(r.get("reviewer_approval_id") for r in entries().values())
    for country in ("US", "IN", "FR"):  # so a public release would show no number at all
        assert message(data_dir, country, personal_use=False) == Wording().render("urgent", "message")


def test_the_us_message_shows_911_and_988(data_dir):
    text = message(data_dir, "US")
    assert "emergency number now: 911." in text
    assert "Suicide & Crisis Lifeline, 988" in text
    assert "have not been reviewed" not in text


def test_india_shows_tele_manas_and_no_emergency_number(data_dir):
    text = message(data_dir, "IN")
    assert "Tele MANAS, 14416" in text
    assert "call your local emergency number now. " in text
    assert "have not been reviewed" in text


def test_another_country_gets_the_directory(data_dir):
    assert "Find A Helpline, https://findahelpline.com/" in message(data_dir, "FR")


@pytest.mark.parametrize("country", COUNTRIES)
def test_a_changed_pack_is_refused(tmp_path, country):
    for name in (f"{country}.yaml", f"{country}.yaml.sig"):
        shutil.copy(PACKS / name, tmp_path / name)
    path = tmp_path / f"{country}.yaml"
    path.write_text(path.read_text().replace("version: 1", "version: 2"))
    registry = CrisisRegistry(tmp_path / "r.db", clock=CLOCK)
    with pytest.raises(SignatureError):
        load_pack(registry, path, now_ms=CLOCK.now_ms())
    registry.close()


def test_the_install_command_installs_them_and_can_be_run_again(tmp_path, capsys, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import install_crisis_packs

    assert install_crisis_packs.main(["--data-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.count("installed") == 3
    assert install_crisis_packs.main(["--data-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.count("already installed") == 3


def test_a_changed_pack_with_the_same_version_is_reported_not_called_installed(tmp_path, capsys, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import install_crisis_packs

    assert install_crisis_packs.main(["--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()
    # as if the installed US pack came from an earlier file with the same version number
    registry = CrisisRegistry(tmp_path / REGISTRY_FILE, clock=CLOCK)
    with registry.transaction() as db:
        db.execute("UPDATE crisis_packs SET content_hash = ? WHERE country_code = 'US'", ("0" * 64,))
    registry.close()
    assert install_crisis_packs.main(["--data-dir", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "NOT UPDATED US" in out.err
    assert "already installed: US" not in out.out


def test_a_rebuilt_pack_gets_a_higher_version(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import build_crisis_packs

    assert build_crisis_packs.next_version("US") == content("US")["version"] + 1
    monkeypatch.setattr(build_crisis_packs, "PACKS", tmp_path)
    assert build_crisis_packs.next_version("US") == 1
