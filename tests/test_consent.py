"""Consent v0 (T-S1-04): default deny, revoke on the next call, expiry, every check logged, manifest gate."""

import ast
from pathlib import Path

import pytest

from eq_consent import (
    ConsentDenied,
    ConsentError,
    ConsentLedger,
    Decision,
    TrainingManifestGate,
)
from eq_consent.scopes import default_ttl_days, is_valid_scope
from eq_core.clock import MS_PER_DAY, FixedClock

NS = "shashi"
SRC = Path(__file__).resolve().parent.parent / "src"


@pytest.fixture
def clock():
    return FixedClock(1_000_000)


@pytest.fixture
def ledger(clock):
    return ConsentLedger(clock=clock)


# -- default deny (acceptance 0) ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("scope", ["store_memory", "use_in_training", "desktop_control", "crisis_resource_lookup",
                                   "connect:gmail", "ai_share:claude", "docs:read", "gmail:send"])
def test_everything_is_denied_before_any_grant(ledger, scope):
    assert ledger.check(NS, scope) is Decision.DENIED
    assert not ledger.is_allowed(NS, scope)


def test_unknown_scope_and_bad_input_are_denied_not_raised(ledger):
    for ns, scope in [(NS, "nonsense"), (NS, "connect:"), (NS, "Connect:Gmail"), (NS, ""), (NS, None), ("", "store_memory"),
                      (None, "store_memory"), (NS, "store_memory:extra"), (NS, 5)]:
        assert ledger.check(ns, scope) is Decision.DENIED


def test_every_check_is_logged_even_for_bad_input_and_never_with_the_raw_text(ledger):
    bad = [(NS, ""), ("", "store_memory"), (None, "store_memory"), (NS, None), (NS, 5), (NS, "x" * 5000),
           (NS, "my password is hunter2"), ("n" * 500, "store_memory"), ("my secret ns", "store_memory"), (NS, "docs:read\n")]
    for ns, scope in bad:
        assert ledger.check(ns, scope) is Decision.DENIED
    rows = ledger.log_rows()
    assert len(rows) == len(bad)
    assert all(r["decision"] == "denied" and r["reason"].startswith("invalid_") for r in rows)
    text = " ".join(str(v) for r in rows for v in r.values())
    assert "hunter2" not in text and "x" * 20 not in text and "secret" not in text
    assert max(len(str(r["ns"])) for r in rows) <= 64 and max(len(str(r["scope"])) for r in rows) <= 64


def test_namespaces_like_the_memory_package_are_accepted_and_odd_shapes_are_not(ledger):
    for ns in ("shashi", "shashi/personal", "a" * 64 + "/" + "b" * 64):
        ledger.grant(ns, "store_memory")
        assert ledger.is_allowed(ns, "store_memory")
    for ns in ("/", "//", "a/b/c", "a/", "/a", "a" * 65, "a b", "a\n"):
        assert ledger.check(ns, "store_memory") is Decision.DENIED
        with pytest.raises(ConsentError):
            ledger.grant(ns, "store_memory")


def test_denied_error_message_never_carries_raw_scope_text(ledger):
    with pytest.raises(ConsentDenied) as err:
        ledger.require(NS, "my password is hunter2")
    assert "hunter2" not in str(err.value)


def test_trailing_newline_is_not_a_valid_scope(ledger):
    assert not is_valid_scope("docs:read\n")
    with pytest.raises(ConsentError):
        ledger.grant(NS, "docs:read\n")


@pytest.mark.parametrize("ttl", [float("inf"), float("nan"), 1e30, -1, 0, "7", 36501])
def test_odd_ttl_values_are_a_consent_error(ledger, ttl):
    with pytest.raises(ConsentError):
        ledger.grant(NS, "docs:read", ttl_days=ttl)


def test_a_grant_or_revoke_that_cannot_be_logged_changes_nothing(ledger):
    ledger.grant(NS, "store_memory")
    ledger.db.execute("DROP TABLE consent_log")
    with pytest.raises(Exception):  # noqa: B017 - sqlite error type; the point is that it fails loudly
        ledger.revoke(NS, "store_memory")
    ledger.db.execute(
        "CREATE TABLE consent_log (log_id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL, event TEXT NOT NULL, "
        "ns TEXT NOT NULL, scope TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL)"
    )
    assert ledger.is_allowed(NS, "store_memory")  # the failed revoke was rolled back


def test_granting_an_unknown_scope_or_namespace_is_an_error(ledger):
    with pytest.raises(ConsentError):
        ledger.grant(NS, "everything")
    with pytest.raises(ConsentError):
        ledger.grant("", "store_memory")
    with pytest.raises(ConsentError):
        ledger.grant(NS, "store_memory", ttl_days=0)
    with pytest.raises(ConsentError):
        ledger.grant(NS, "store_memory", ttl_days=True)
    assert ledger.check(NS, "store_memory") is Decision.DENIED  # failed grants changed nothing


def test_grant_allows_only_that_scope_and_namespace(ledger):
    ledger.grant(NS, "store_memory")
    assert ledger.check(NS, "store_memory") is Decision.ALLOWED
    assert ledger.check(NS, "use_in_training") is Decision.DENIED
    assert ledger.check("someone_else", "store_memory") is Decision.DENIED


def test_connecting_or_reading_grants_nothing_else(ledger):
    """D-083: separate scopes. A read scope never implies sharing; one service never implies another."""
    ledger.grant(NS, "docs:read")
    assert ledger.check(NS, "docs:read") is Decision.ALLOWED
    for other in ("docs:write", "drive:share", "ai_share:claude", "ai_share:gemini", "connect:gmail"):
        assert ledger.check(NS, other) is Decision.DENIED
    ledger.grant(NS, "ai_share:claude")
    ledger.grant(NS, "ai_share:gemini")
    ledger.revoke(NS, "ai_share:claude")
    assert ledger.check(NS, "ai_share:claude") is Decision.DENIED
    assert ledger.check(NS, "ai_share:gemini") is Decision.NEEDS_CONFIRM  # still granted, still needs confirmation


def test_sharing_and_desktop_scopes_need_confirmation_even_when_granted(ledger):
    for scope in ("ai_share:claude", "connect:gmail", "desktop_control"):
        ledger.grant(NS, scope)
        assert ledger.check(NS, scope) is Decision.NEEDS_CONFIRM
        assert not ledger.is_allowed(NS, scope)
        with pytest.raises(ConsentDenied):
            ledger.require(NS, scope)


# -- revoke on the next call (acceptance 1) ----------------------------------------------------------------------------
def test_revoke_takes_effect_on_the_next_call(ledger):
    ledger.grant(NS, "store_memory")
    assert ledger.is_allowed(NS, "store_memory")
    assert ledger.revoke(NS, "store_memory") is True
    assert ledger.check(NS, "store_memory") is Decision.DENIED


def test_revoke_is_seen_by_another_ledger_on_the_same_file(tmp_path, clock):
    path = tmp_path / "consent.db"
    a, b = ConsentLedger(path, clock), ConsentLedger(path, clock)
    a.grant(NS, "store_memory")
    assert b.is_allowed(NS, "store_memory")
    a.revoke(NS, "store_memory")
    assert not b.is_allowed(NS, "store_memory")  # no cached "allowed" survives


def test_revoke_without_a_grant_returns_false_and_is_logged(ledger):
    assert ledger.revoke(NS, "store_memory") is False
    assert ledger.log_rows()[-1]["reason"] == "no_active_grant"


def test_regrant_after_revoke_works_and_clears_the_revocation(ledger):
    ledger.grant(NS, "store_memory")
    ledger.revoke(NS, "store_memory")
    ledger.grant(NS, "store_memory")
    assert ledger.is_allowed(NS, "store_memory")


def test_grants_survive_reopening_the_file(tmp_path, clock):
    path = tmp_path / "consent.db"
    ConsentLedger(path, clock).grant(NS, "store_memory")
    assert ConsentLedger(path, clock).is_allowed(NS, "store_memory")


# -- expiry (acceptance 2) ---------------------------------------------------------------------------------------------
def test_grant_expires_at_its_time(ledger, clock):
    ledger.grant(NS, "store_memory", ttl_days=1)
    clock.advance(ms=MS_PER_DAY - 1)
    assert ledger.is_allowed(NS, "store_memory")
    clock.advance(ms=1)
    assert ledger.check(NS, "store_memory") is Decision.DENIED
    assert ledger.log_rows()[-1]["reason"] == "expired"


def test_local_scopes_do_not_expire_by_default_but_connector_scopes_do(ledger, clock):
    ledger.grant(NS, "store_memory")
    ledger.grant(NS, "docs:read")
    ledger.grant(NS, "docs:write")
    clock.advance(days=31)
    assert ledger.is_allowed(NS, "store_memory")
    assert ledger.is_allowed(NS, "docs:read")
    assert ledger.check(NS, "docs:write") is Decision.DENIED  # acting scope: 30 days
    clock.advance(days=60)
    assert ledger.check(NS, "docs:read") is Decision.DENIED  # read scope: 90 days
    assert ledger.is_allowed(NS, "store_memory")


def test_default_ttl_table():
    assert default_ttl_days("store_memory") is None
    assert default_ttl_days("docs:read") == 90
    assert default_ttl_days("gmail:send") == 30
    assert default_ttl_days("ai_share:claude") == 30
    assert default_ttl_days("calendar:search") == 90


def test_explicit_no_expiry_and_renewal(ledger, clock):
    ledger.grant(NS, "docs:read", ttl_days=None)
    clock.advance(days=400)
    assert ledger.is_allowed(NS, "docs:read")
    ledger.grant(NS, "gmail:send")
    clock.advance(days=29)
    ledger.grant(NS, "gmail:send")  # renewed: new 30 days from now
    clock.advance(days=29)
    assert ledger.check(NS, "gmail:send") is Decision.ALLOWED


# -- every check logged (acceptance 3) ---------------------------------------------------------------------------------
def test_every_check_writes_one_row_with_the_outcome(ledger):
    ledger.check(NS, "store_memory", "store")
    ledger.grant(NS, "store_memory")
    ledger.check(NS, "store_memory", "store")
    ledger.check(NS, "bogus", "x")
    rows = ledger.log_rows()
    assert [(r["event"], r["decision"], r["reason"]) for r in rows] == [
        ("check", "denied", "no_grant"),
        ("grant", "granted", "ok"),
        ("check", "allowed", "granted"),
        ("check", "denied", "invalid_scope"),
    ]
    assert rows[0]["action"] == "store" and rows[0]["ns"] == NS and rows[0]["scope"] == "store_memory"


def test_is_allowed_and_require_are_logged_too(ledger):
    ledger.is_allowed(NS, "store_memory")
    with pytest.raises(ConsentDenied):
        ledger.require(NS, "store_memory")
    assert len(ledger.log_rows()) == 2


def test_log_rows_filter_by_namespace_and_log_has_no_content(ledger):
    ledger.check("a", "store_memory")
    ledger.check("b", "store_memory")
    assert {r["ns"] for r in ledger.log_rows("a")} == {"a"}
    assert set(ledger.log_rows()[0]) == {"log_id", "at", "event", "ns", "scope", "action", "decision", "reason"}


def test_check_fails_closed_when_the_log_cannot_be_written(ledger):
    ledger.grant(NS, "store_memory")
    ledger.db.execute("DROP TABLE consent_log")
    assert ledger.check(NS, "store_memory") is Decision.DENIED


def test_check_denies_when_the_ledger_table_is_unreadable(ledger):
    ledger.grant(NS, "store_memory")
    ledger.db.execute("DROP TABLE consent")
    assert ledger.check(NS, "store_memory") is Decision.DENIED


def test_long_action_text_is_cut(ledger):
    ledger.check(NS, "store_memory", "x" * 500)
    assert len(ledger.log_rows()[0]["action"]) == 60


# -- training manifest gate (acceptance 4) -----------------------------------------------------------------------------
def test_manifest_add_is_refused_without_consent_and_writes_nothing(ledger):
    gate = TrainingManifestGate(ledger)
    with pytest.raises(ConsentDenied):
        gate.add_candidate(NS, "ex1", "mem1")
    assert gate.count() == 0
    assert ledger.log_rows()[-1]["decision"] == "denied"


def test_manifest_add_works_with_consent_and_is_not_eligible(ledger):
    gate = TrainingManifestGate(ledger)
    ledger.grant(NS, "use_in_training")
    gate.add_candidate(NS, "ex1", "mem1")
    row = ledger.db.execute("SELECT consent_scope, eligible, approved_by FROM training_manifest").fetchone()
    assert row == ("use_in_training", 0, None)


def test_manifest_add_is_refused_after_revoke_expiry_or_for_another_scope_or_namespace(ledger, clock):
    gate = TrainingManifestGate(ledger)
    ledger.grant(NS, "use_in_training", ttl_days=1)
    ledger.grant(NS, "store_memory")  # a different scope does not help
    with pytest.raises(ConsentDenied):
        gate.add_candidate("someone_else", "ex0")
    gate.add_candidate(NS, "ex1")
    clock.advance(days=2)
    with pytest.raises(ConsentDenied):
        gate.add_candidate(NS, "ex2")
    ledger.grant(NS, "use_in_training")
    ledger.revoke(NS, "use_in_training")
    with pytest.raises(ConsentDenied):
        gate.add_candidate(NS, "ex3")
    assert gate.count() == 1


def test_manifest_add_checks_every_time_and_rejects_bad_ids(ledger):
    gate = TrainingManifestGate(ledger)
    ledger.grant(NS, "use_in_training")
    gate.add_candidate(NS, "ex1")
    gate.add_candidate(NS, "ex1")  # same id twice: one row
    assert gate.count() == 1
    assert sum(r["action"] == "manifest_add" for r in ledger.log_rows()) == 2
    for bad in ("", None, 3):
        with pytest.raises(ConsentError):
            gate.add_candidate(NS, bad)


def test_only_the_gate_writes_training_manifest_in_the_source_tree():
    """No code path outside eq_consent/manifest.py names the table at all (so none can insert into it)."""
    offenders = []
    for path in SRC.rglob("*.py"):
        if path.name == "manifest.py" and path.parent.name == "eq_consent":
            continue
        if "training_manifest" in path.read_text():
            offenders.append(str(path.relative_to(SRC)))
    assert offenders == []


def test_the_gate_requires_consent_before_its_only_insert():
    tree = ast.parse((SRC / "eq_consent" / "manifest.py").read_text())
    add = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "add_candidate")
    calls = [(n.lineno, n.func.attr) for n in ast.walk(add) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    require_line = next(line for line, name in calls if name == "require")
    insert_lines = [n.lineno for n in ast.walk(add) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                    and n.value.startswith("INSERT")]
    assert insert_lines and all(line > require_line for line in insert_lines)


def test_scope_names():
    assert is_valid_scope("connect:gmail") and is_valid_scope("store_memory")
    assert not is_valid_scope("connect") and not is_valid_scope("evil:thing") and not is_valid_scope(None)
