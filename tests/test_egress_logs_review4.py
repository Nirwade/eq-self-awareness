"""T-S1-08, review round 4: encoded forms, curl credentials, odd separators, full-width letters, and no slow patterns."""

import time

import pytest

from eq_core import logging as eqlog


@pytest.mark.parametrize("text", [
    "token%253Dabc123xyz", "password%25253Dhunter2", "token+%3D+abc123xyz", "password+%3A+hunter2", "[token]=abc123xyz",
    "token -> abc123xyz", "curl -u dana:hunter2 https://example.com", "curl --user dana:hunter2 https://example.com",
    "curl --user=dana:hunter2 https://example.com", "ｔｏｋｅｎ=abc123xyz",
    "ｐａｓｓｗｏｒｄ: hunter2",
])
def test_more_encodings_separators_and_curl_credentials_are_redacted(text):
    out = eqlog.redact(text)
    for leaked in ("abc123xyz", "hunter2", "dana"):
        assert leaked not in out, out


@pytest.mark.parametrize("body", ["a-" * 40_000, "a.b" * 30_000, "a@" * 40_000, "x" * 200_000, "token=" * 20_000,
                                  "%25" * 30_000, "a+" * 40_000, "dana@" + "a." * 40_000, "[" * 50_000, "-u " * 30_000])
def test_redaction_stays_fast_on_long_hostile_input(body):
    start = time.perf_counter()
    eqlog.redact(body)
    assert time.perf_counter() - start < 2.0


def test_ordinary_logging_is_not_changed_by_the_new_rules():
    text = "gate.checked severity=urgent turn_id=t-17 prompt_tokens=116 model=llama3.1:8b mail <email> -u is a flag"
    assert eqlog.redact("mail dana@example.com used -x") == "mail <email> used -x"
    assert eqlog.redact("prompt_tokens=116 turn_id=t-17") == "prompt_tokens=116 turn_id=t-17"
    assert "severity=urgent" in eqlog.redact(text)


@pytest.mark.parametrize("unit", ["secret-", "token.", "password-"])
def test_redaction_stays_fast_on_a_long_run_of_secret_words(unit):
    import time

    from eq_core.logging import redact

    start = time.perf_counter()
    redact(unit * 30000)
    assert time.perf_counter() - start < 2.0


def test_a_normal_long_key_is_still_redacted():
    from eq_core.logging import redact

    assert "abc123" not in redact("my_service_api_key=abc123")
