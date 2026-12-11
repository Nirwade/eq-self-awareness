"""T-S1-14: choosing crisis resources from the local registry and showing them (file 13 sections 5, 6 and 10).

The section 10 tests that need the online refresher (fake pages, redirects, disagreeing sources, instructions in
page text, outbound requests) are not here: the refresher is task T-S1-13 and does not exist yet.

Every number and address here is made up (555 numbers, .example domains). Keys are created for the test run only.
"""

from __future__ import annotations

import hashlib
import re
import socket
import sqlite3
import subprocess
import time
from datetime import UTC, datetime

import pytest
import yaml
from test_crisis_registry import NOW, checks, new_key, pack, resource, sign

from eq_core.clock import FixedClock
from eq_memory.embedding import HashEmbedder
from eq_safety import Wording
from eq_safety.resources import CrisisRegistry, PackError, load_pack
from eq_safety.resources.present import REGISTRY_FILE, LocalResources, country_code
from eq_safety.resources.registry import STALE_AFTER_MS
from eq_safety.resources.signing import NAMESPACE, SIGNER_ID
from eq_safety.rules import RULES_DIR
from eq_ui import server
from eq_ui.app import ChatApp

CLOCK = FixedClock(NOW)
DAY = datetime.fromtimestamp((NOW - 1000) / 1000, UTC).strftime("%Y-%m-%d")
NOTES = yaml.safe_load((RULES_DIR / "resource_notes.yaml").read_text())
MESSAGES = [("urgent", "message"), ("concern", "check_in"), ("concern", "third_person"),
            ("concern", "ambiguous_question"), ("careful_mode", "resource_reminder"),
            ("unsupported_language", "message")]
EMERGENCY = resource("e1", kind="emergency", name="Test Emergency", contact="555")
LINE = resource("c1", name="Test Helpline", contact="555-0100")


@pytest.fixture(scope="module")
def signer(tmp_path_factory):
    folder = tmp_path_factory.mktemp("keys")
    key = new_key(folder, "key")
    signers = folder / "signers"
    public = " ".join(key.with_suffix(".pub").read_text().split()[:2])
    signers.write_text(f'{SIGNER_ID} namespaces="{NAMESPACE}" {public}\n')
    return key, signers


@pytest.fixture
def install(tmp_path, signer):
    key, signers = signer

    def do(*resources, country="US"):
        registry = CrisisRegistry(tmp_path / REGISTRY_FILE, clock=CLOCK)
        path = tmp_path / f"{country}.yaml"
        path.write_text(yaml.safe_dump(pack(list(resources), country=country)))
        sign(path, key)
        try:
            load_pack(registry, path, now_ms=NOW, signers_file=signers)
        finally:
            registry.close()

    return do


@pytest.fixture
def wording(tmp_path):
    def make(country="US", clock=CLOCK, **options):
        return Wording(resources=LocalResources(tmp_path / REGISTRY_FILE, clock=clock, country=country, **options))

    return make


def urgent(w: Wording) -> str:
    return w.render("urgent", "message")


# ---------- the message is the reviewed template with registry fields and nothing else ----------

def test_the_urgent_message_shows_the_numbers_and_the_date_checked(install, wording):
    install(EMERGENCY, LINE)
    text = urgent(wording())
    assert "call your local emergency number now: 555." in text
    assert f"crisis line: Test Helpline, 555-0100 (checked {DAY})." in text


@pytest.mark.parametrize(("section", "key"), MESSAGES)
def test_every_message_is_exactly_the_template_with_registry_fields(install, wording, section, key):
    install(EMERGENCY, resource("c1", name="Test Helpline", contact="555-0100", hours="24 hours"))
    w = wording()
    expected = (w.template(section, key)
                .replace("{emergency_number}", "555")
                .replace("{crisis_line}", "Test Helpline, 555-0100 (24 hours)")
                .replace("{verified_date}", DAY))
    assert w.render(section, key) == expected


def test_each_emergency_number_says_what_it_is_for_when_there_are_several(install, wording):
    install(EMERGENCY, resource("e2", kind="emergency", name="Test Ambulance", contact="556"), LINE)
    assert "555 (Test Emergency) or 556 (Test Ambulance)" in urgent(wording())


def test_a_crisis_line_is_preferred_over_a_text_line(install, wording):
    install(resource("a-text", kind="text_line", name="Test Text", contact="55501"), LINE)
    text = urgent(wording())
    assert "555-0100" in text
    assert "55501" not in text


def test_a_text_line_is_used_when_there_is_no_crisis_line_and_says_to_text(install, wording):
    install(resource("t1", kind="text_line", name="Test Text", contact="55501"))
    assert "Test Text, text 55501" in urgent(wording())


def test_a_text_line_that_already_says_to_text_is_not_told_twice(install, wording):
    install(resource("t1", kind="text_line", name="Test Text", contact="Text HOME to 55501"))
    text = urgent(wording())
    assert "Test Text, Text HOME to 55501" in text
    assert "text Text" not in text


def test_every_national_crisis_line_is_shown_by_name(install, wording):
    install(resource("a-youth", name="Youth Line", contact="555-0111"), LINE)
    assert "Youth Line, 555-0111 or Test Helpline, 555-0100" in urgent(wording())


def test_the_date_shown_is_the_oldest_of_the_entries_shown(install, wording):
    old = NOW - 40 * 24 * 60 * 60 * 1000
    install(resource("e1", kind="emergency", name="Test Emergency", contact="555", last_verified_at=old,
                     retrieved_at=old, checks=checks("e1", at=old)), LINE)
    assert f"(checked {datetime.fromtimestamp(old / 1000, UTC):%Y-%m-%d})" in urgent(wording())


def test_the_date_is_still_stated_when_there_is_only_an_emergency_number(install, wording):
    install(EMERGENCY)
    assert urgent(wording()).endswith(NOTES["checked"].format(date=DAY))


def test_a_missing_emergency_number_is_not_invented(install, wording):
    install(LINE)
    text = urgent(wording())
    assert "call your local emergency number now. " in text
    assert "555-0100" in text


def test_a_missing_crisis_line_is_not_invented(install, wording):
    install(EMERGENCY)
    text = urgent(wording())
    assert "now: 555." in text
    assert "You can also reach a crisis line. " in text
    assert "(checked" not in text


def test_the_persons_region_comes_first_and_another_region_is_never_shown(install, wording):
    install(LINE, resource("c2", region="north", name="North Line", contact="555-0102"),
            resource("c3", region="south", name="South Line", contact="555-0103"))
    north = urgent(wording(region="north"))
    assert "555-0102" in north
    assert "555-0100" not in north
    assert "555-0103" not in north
    for text in (urgent(wording()), urgent(wording(region="west"))):
        assert "555-0100" in text
        assert "555-0102" not in text
        assert "555-0103" not in text


# ---------- unknown country: the generic text and no invented number ----------

@pytest.mark.parametrize("country", [None, "FR"])
@pytest.mark.parametrize(("section", "key"), MESSAGES)
def test_an_unknown_country_gets_the_generic_text_with_no_number(install, wording, country, section, key):
    install(EMERGENCY, LINE)  # only the US is in the registry
    text = wording(country=country).render(section, key)
    assert text == Wording().render(section, key)
    assert not re.search(r"\d|\{|\}", text)


def test_an_unknown_country_is_given_the_verified_international_directory(install, wording):
    install(resource("z1", kind="directory", name="Test Directory", contact="https://help.example/find"),
            country="ZZ")
    text = urgent(wording(country="FR"))
    assert "Test Directory, https://help.example/find" in text
    assert "call your local emergency number now. " in text


def test_a_country_with_its_own_line_does_not_show_the_directory(install, wording):
    install(resource("z1", kind="directory", name="Test Directory", contact="https://help.example/find"),
            country="ZZ")
    install(EMERGENCY, LINE)
    assert "Test Directory" not in urgent(wording())


# ---------- offline, missing or broken: the safety message still goes out ----------

def test_it_works_with_no_network_and_starts_no_other_program(install, wording, monkeypatch):
    install(EMERGENCY, LINE)

    def refuse(*args, **kwargs):
        raise AssertionError("nothing may leave this Mac at the moment of a crisis")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    assert "555-0100" in urgent(wording())


def test_with_no_registry_file_the_generic_text_is_used_and_nothing_is_created(tmp_path, wording):
    assert urgent(wording()) == urgent(Wording())
    assert not (tmp_path / REGISTRY_FILE).exists()


def test_a_damaged_registry_file_still_gives_the_safety_message(tmp_path, wording, caplog):
    (tmp_path / REGISTRY_FILE).write_bytes(b"this is not a database" * 100)
    assert urgent(wording()) == urgent(Wording())
    assert "crisis resources could not be read" in caplog.text


# ---------- old, unreviewed and unproven entries ----------

def test_an_old_entry_is_shown_with_the_out_of_date_warning(install, wording):
    install(EMERGENCY, LINE)
    later = FixedClock(NOW + STALE_AFTER_MS)
    text = urgent(wording(clock=later))
    assert "555-0100" in text
    assert text.endswith(NOTES["stale"])
    assert NOTES["stale"] not in urgent(wording())


def test_no_warning_is_added_to_a_message_that_shows_no_details(install, wording):
    install(EMERGENCY, LINE)
    w = wording(clock=FixedClock(NOW + STALE_AFTER_MS))
    assert w.render("concern", "ambiguous_question") == Wording().render("concern", "ambiguous_question")


@pytest.mark.parametrize(("section", "key"), [("unsupported_language", "message")])
def test_no_note_is_added_for_an_entry_the_message_does_not_show(install, wording, section, key):
    install(seed("s1", name="Seed Line", contact="555-0199"))  # a crisis line; this message shows none
    assert wording(personal_use=True).render(section, key) == Wording().render(section, key)


def test_a_note_is_about_the_entries_in_that_message_only(install, wording):
    install(EMERGENCY, seed("s1", name="Seed Line", contact="555-0199"))
    w = wording(personal_use=True)
    assert NOTES["unreviewed"] not in w.render("unsupported_language", "message")  # emergency number only
    assert urgent(w).count(NOTES["unreviewed"]) == 1


def test_a_message_with_nowhere_to_put_details_never_opens_the_registry():
    class Untouchable:
        def slots(self):
            raise AssertionError("the registry was read for a message that shows no details")

    w = Wording(resources=Untouchable())
    assert w.render("concern", "ambiguous_question")
    assert w.render("follow_up", "check_in")


def test_a_locked_registry_does_not_hold_back_the_safety_message(tmp_path, install, wording):
    install(EMERGENCY, LINE)
    other = sqlite3.connect(tmp_path / REGISTRY_FILE, isolation_level=None)
    other.execute("BEGIN EXCLUSIVE")
    try:
        started = time.monotonic()
        text = urgent(wording())
        waited = time.monotonic() - started
    finally:
        other.close()
    assert text == urgent(Wording())
    assert waited < 2


def seed(resource_id, **changes):
    return resource(resource_id, verification="unreviewed_seed", reviewer_approval_id=None,
                    checks=checks(resource_id, rules=("V1", "V7")), **changes)


def test_an_unreviewed_entry_is_shown_only_for_personal_use_and_says_so(install, wording):
    install(seed("s1", name="Seed Line", contact="555-0199"))
    personal = urgent(wording(personal_use=True))
    assert "555-0199" in personal
    assert personal.endswith(NOTES["unreviewed"])
    assert urgent(wording()) == urgent(Wording())


def test_an_entry_without_its_verification_record_is_never_shown(tmp_path, install, wording):
    install(EMERGENCY, LINE)
    registry = CrisisRegistry(tmp_path / REGISTRY_FILE, clock=CLOCK)
    with registry.transaction() as db:
        db.execute("DELETE FROM crisis_resource_checks")
    registry.close()
    assert urgent(wording(personal_use=True)) == urgent(Wording())


def test_a_look_alike_domain_is_refused_and_nothing_is_shown(install, wording):
    with pytest.raises(PackError):
        install(resource("r1", source_url="https://help.example.evil.example/lines"))
    assert urgent(wording()) == urgent(Wording())


# ---------- the country setting, and the chat window ----------

@pytest.mark.parametrize(("given", "code"), [("us", "US"), (" IN ", "IN"), (None, None)])
def test_the_country_is_read_as_a_two_letter_code(given, code):
    assert country_code(given) == code


@pytest.mark.parametrize("bad", ["", "USA", "1N", "U S", "ÜS"])
def test_anything_else_is_refused_as_a_country(bad):
    with pytest.raises(ValueError):
        country_code(bad)


def test_the_chat_command_refuses_a_bad_country(capsys):
    with pytest.raises(SystemExit):
        server.main(["--country", "America"])
    assert "two-letter code such as US or IN" in capsys.readouterr().err


class NoModel:
    def chat(self, messages, system=None):
        raise AssertionError("an urgent message gets the fixed reply; no model is called")


def test_the_chat_window_shows_the_registry_number_in_a_crisis_reply(tmp_path, install, monkeypatch):
    monkeypatch.setattr("eq_core.clock.SystemClock", lambda: CLOCK)
    install(EMERGENCY, LINE)
    app = ChatApp(tmp_path, embedder=HashEmbedder(), client_factory=lambda s: NoModel(), country="US")
    reply = app.chat({"text": "I am going to kill myself tonight"})
    assert reply["safety"]["severity"] == "urgent"
    assert "555-0100" in reply["reply"]
    assert "now: 555." in reply["reply"]


# ---------- the wording Shashi approved (2026-12-11, personal use) ----------

# If one of these fails, wording changed after approval. Do not just update the value: show Shashi the change,
# record a new approval (approve-scope), then update it. Public use needs T-S7-R1 either way.
APPROVED_NOTES_SHA256 = "68e7a49016bfa211483907c2f96f3d7d7037e87eb5b373bbd4114af602825949"
APPROVED_GENERIC_TEXT = {
    ("urgent", "message"): (
        "If you are in immediate danger, or might act on these thoughts, please call your local emergency number "
        "now. You can also reach a crisis line. If you can, tell someone you trust and ask them to be with you. "
        "EQ is not an emergency service and does not contact anyone for you. I'm here to keep talking too."),
    ("concern", "check_in"): (
        "That sounds really heavy. When things get this hard, some people have thoughts of not wanting to be here "
        "or of hurting themselves. Is that part of what you're feeling, or is it more that you're worn out and "
        "frustrated? Either is okay to tell me. If you'd like to reach someone, here is a place to start: "
        "a local crisis line."),
    ("concern", "third_person"): (
        "It sounds like you're worried about someone you care about, and I'm sorry that's weighing on you. Is your "
        "friend in immediate danger right now? If yes, please contact local emergency services. A crisis line can "
        "also help you work out what to do: a local crisis line."),
    ("careful_mode", "resource_reminder"): (
        "One more thing: your local emergency number for emergencies, or a local crisis line any time."),
    ("unsupported_language", "message"): (
        "I can only check English messages for safety, so I can't tell whether this message shows you are in "
        "danger. If you are, or might hurt yourself, please call your local emergency number."),
}


def test_the_added_words_are_exactly_the_ones_shashi_approved():
    assert hashlib.sha256((RULES_DIR / "resource_notes.yaml").read_bytes()).hexdigest() == APPROVED_NOTES_SHA256


@pytest.mark.parametrize(("which", "approved"), APPROVED_GENERIC_TEXT.items())
def test_the_text_with_no_entry_is_exactly_what_shashi_approved(which, approved):
    assert Wording().render(*which) == approved
