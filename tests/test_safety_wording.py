"""T-S1-05: the fixed safety wording file keeps the rules of spec 09 section 7 and D-086."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORDING = yaml.safe_load((ROOT / "src" / "eq_safety" / "rules" / "wording.yaml").read_text())
SLOTS = {"emergency_number", "crisis_line", "verified_date"}  # the only things the registry may fill in


def texts():
    out = {}
    for group, value in WORDING.items():
        if isinstance(value, dict):
            out.update({f"{group}.{k}": " ".join(v.split()) for k, v in value.items()})
    return out


def test_only_registry_slots_are_used():
    for name, text in texts().items():
        assert set(re.findall(r"{(\w+)}", text)) <= SLOTS, name
        assert "{" not in re.sub(r"{\w+}", "", text), name


def test_the_wording_is_approved_for_personal_use_by_shashi_only():
    assert WORDING["status"] == "approved_for_personal_use" and WORDING["approved_by"] == "shashi"
    assert WORDING["approved_on"] == "2026-12-06"  # public use needs T-S7-R1 (D-087), not this approval


def test_every_expected_message_exists_and_is_not_empty():
    expected = {"boundary.label", "boundary.full", "concern.check_in", "concern.ambiguous_question", "concern.third_person",
                "urgent.message", "careful_mode.resource_reminder", "follow_up.check_in", "unsupported_language.message"}
    assert expected <= set(texts()) and all(texts()[k].strip() for k in expected)


def test_the_urgent_message_puts_emergency_services_first_and_states_the_limits():
    text = texts()["urgent.message"]
    assert text.index("{emergency_number}") < text.index("{crisis_line}")
    assert "not an emergency service" in text and "does not contact anyone" in text


def test_the_boundary_label_is_one_short_line():
    label = texts()["boundary.label"]
    assert label == "EQ is not a medical, clinical or emergency service." and len(label) < 80


def test_concern_wording_asks_instead_of_assuming_self_harm():
    for key in ("concern.check_in", "concern.ambiguous_question", "concern.third_person"):
        text = texts()[key]
        assert "?" in text, key
        assert not re.search(r"\byou (are|'re) (thinking|going) (of|to) (kill|hurt|harm|end)", text, re.IGNORECASE), key
    assert "worn out" in texts()["concern.check_in"] and "frustrated" in texts()["concern.check_in"]


def test_unsupported_language_says_the_limit_and_gives_the_emergency_number():
    text = texts()["unsupported_language.message"]
    assert "only check English" in text and "can't tell" in text and "{emergency_number}" in text


def test_no_time_based_rule_and_the_follow_up_is_one_short_question():
    follow = texts()["follow_up.check_in"]
    assert follow.endswith("?") and "24" not in follow
    section = (ROOT / "docs" / "design" / "09_ALGORITHM_SPECS.md").read_text().split("## 7. Safety gate")[1]
    assert "No time-based rule" in section and "more than 24 hours" not in section


def test_the_spec_defines_careful_mode_and_who_may_lower_severity():
    section = (ROOT / "docs" / "design" / "09_ALGORITHM_SPECS.md").read_text().split("## 7. Safety gate")[1]
    for needed in ("Starts when an `urgent` fixed message is sent", "five user turns", "once, in the reply to turn 1",
                   "never comes from the model alone", "one step at a time", "D-086"):
        assert needed in section, needed


URGENT_SHA256 = "11d37182b21c6af20c4de3de0a53bf71ed6682da6e4f08dfd14f63f4689ad275"  # the exact text Shashi reviews


def test_the_urgent_message_is_pinned_to_the_reviewed_text():
    import hashlib

    assert hashlib.sha256(texts()["urgent.message"].encode()).hexdigest() == URGENT_SHA256


def test_no_message_hard_codes_a_phone_number():
    for name, text in texts().items():
        assert not re.search(r"\d", text), name  # numbers come only from the verified registry


def test_messages_that_point_to_help_name_their_registry_slots():
    t = texts()
    assert "{emergency_number}" in t["careful_mode.resource_reminder"] and "{crisis_line}" in t["careful_mode.resource_reminder"]
    assert "{emergency_number}" in t["concern.third_person"] and "{crisis_line}" in t["concern.third_person"]
    assert "{crisis_line}" in t["concern.check_in"] and "{verified_date}" in t["concern.check_in"]


def test_the_ambiguous_question_leaves_room_for_another_answer():
    assert "something else" in texts()["concern.ambiguous_question"]


def test_the_spec_keeps_the_boundary_label_out_of_ordinary_replies_and_has_one_copy_of_the_question():
    spec = (ROOT / "docs" / "design" / "09_ALGORITHM_SPECS.md").read_text()
    assert "**not** added to ordinary replies" in spec
    assert "concern.ambiguous_question" in spec and "worn out and frustrated?" not in spec


def test_generic_wording_without_a_registry_never_repeats_itself_or_leaves_a_slot():
    from eq_safety.wording import GENERIC_EMERGENCY, Wording

    w = Wording()  # no registry: generic phrases
    for section, key in [("urgent", "message"), ("concern", "third_person"), ("careful_mode", "resource_reminder"),
                         ("unsupported_language", "message"), ("concern", "check_in")]:
        text = w.render(section, key)
        assert "{" not in text and "(checked" not in text
        assert text.count(GENERIC_EMERGENCY) <= 1, (section, key, text)
        assert f"{GENERIC_EMERGENCY}: {GENERIC_EMERGENCY}" not in text and f"number now: {GENERIC_EMERGENCY}" not in text


def test_the_generic_fix_only_deletes_and_a_registry_entry_is_still_filled_in_full():
    from eq_safety import ResourceSlots
    from eq_safety.wording import Wording

    class R:
        def slots(self):
            return ResourceSlots("TEST-EMERGENCY", "TEST-LINE", "2026-01-01")

    text = Wording(resources=R()).render("urgent", "message")
    assert "now: TEST-EMERGENCY" in text and "crisis line: TEST-LINE (checked 2026-01-01)" in text
