"""T-S2-11: no training manifest row can have eligible = 1 without a consent record and an approval record."""

from __future__ import annotations

import sqlite3

import pytest

from eq_consent import ConsentLedger, TrainingManifestGate
from eq_core.clock import MS_PER_DAY

NS, OTHER, SCOPE = "user", "someone_else", "use_in_training"
COLUMNS = ("ns", "example_id", "consent_scope", "eligible", "approved_by", "approved_at", "deleted")


class _Clock:
    def __init__(self) -> None:
        self.ms = 1_000 * MS_PER_DAY

    def now_ms(self) -> int:
        return self.ms


@pytest.fixture
def clock():
    return _Clock()


@pytest.fixture
def ledger(clock):
    led = ConsentLedger(clock=clock)
    TrainingManifestGate(led)
    yield led
    led.close()


def insert(ledger, example="ex1", **changes):
    row = {"ns": NS, "example_id": example, "consent_scope": SCOPE, "eligible": 1, "approved_by": "shashi",
           "approved_at": ledger._clock.now_ms(), "deleted": 0} | changes
    with ledger.db:
        ledger.db.execute(
            f"INSERT INTO training_manifest({', '.join(COLUMNS)}) VALUES({', '.join('?' * len(COLUMNS))})",
            [row[c] for c in COLUMNS],
        )


def update(ledger, **changes):
    with ledger.db:
        ledger.db.execute(
            f"UPDATE training_manifest SET {', '.join(f'{k} = ?' for k in changes)}", list(changes.values())
        )


def eligible(ledger):
    return ledger.db.execute("SELECT COUNT(*) FROM training_manifest WHERE eligible = 1").fetchone()[0]


def test_both_records_allow_an_eligible_row(ledger):
    ledger.grant(NS, SCOPE)
    insert(ledger)
    assert eligible(ledger) == 1


@pytest.mark.parametrize("changes", [
    {"approved_by": None}, {"approved_by": ""}, {"approved_by": "   "}, {"approved_at": None},
    {"approved_at": "yesterday"}, {"consent_scope": "store_memory"}, {"ns": OTHER}, {"ns": ""}, {"deleted": 1},
    {"eligible": 2}, {"eligible": -1},
])
def test_an_eligible_row_is_refused_when_a_record_is_missing_or_wrong(ledger, changes):
    ledger.grant(NS, SCOPE)
    ledger.grant(NS, "store_memory")
    with pytest.raises(sqlite3.IntegrityError):
        insert(ledger, **changes)
    assert eligible(ledger) == 0


def test_without_any_grant_it_is_refused_by_insert_replace_and_update(ledger):
    with pytest.raises(sqlite3.IntegrityError):
        insert(ledger)
    insert(ledger, eligible=0)
    with pytest.raises(sqlite3.IntegrityError):
        update(ledger, eligible=1)
    with pytest.raises(sqlite3.IntegrityError), ledger.db:
        ledger.db.execute("INSERT OR REPLACE INTO training_manifest(ns, example_id, consent_scope, eligible, "
                          "approved_by, approved_at) VALUES('user','ex1',?,1,'shashi',1)", (SCOPE,))
    assert eligible(ledger) == 0


def test_an_approval_dated_outside_the_grant_is_refused(ledger, clock):
    ledger.grant(NS, SCOPE, ttl_days=1)
    start = clock.ms
    for at in (start - 1, start + MS_PER_DAY):
        with pytest.raises(sqlite3.IntegrityError):
            insert(ledger, approved_at=at)
    insert(ledger, approved_at=start + MS_PER_DAY - 1)
    assert eligible(ledger) == 1


@pytest.mark.parametrize("change", [{"approved_by": None}, {"approved_at": None}, {"ns": OTHER}, {"deleted": 1}])
def test_an_eligible_row_cannot_lose_a_record_and_stay_eligible(ledger, change):
    ledger.grant(NS, SCOPE)
    insert(ledger)
    with pytest.raises(sqlite3.IntegrityError):
        update(ledger, **change)


@pytest.mark.parametrize("end", [
    lambda led: led.revoke(NS, SCOPE),
    lambda led: led.db.execute("DELETE FROM consent"),
    lambda led: led.db.execute("INSERT OR REPLACE INTO consent VALUES('user', ?, 0, 1, NULL, 1)", (SCOPE,)),
])
def test_taking_consent_away_ends_eligibility_and_granting_again_does_not_restore_it(ledger, clock, end):
    ledger.grant(NS, SCOPE)
    ledger.grant(OTHER, SCOPE)
    insert(ledger)
    insert(ledger, ns=OTHER)
    end(ledger)
    ledger.db.commit()
    rows = dict(ledger.db.execute("SELECT ns, eligible FROM training_manifest"))
    assert rows[NS] == 0
    clock.ms += 5
    ledger.grant(NS, SCOPE)
    assert dict(ledger.db.execute("SELECT ns, eligible FROM training_manifest"))[NS] == 0


def test_revoking_one_persons_consent_leaves_the_other_eligible(ledger):
    ledger.grant(NS, SCOPE)
    ledger.grant(OTHER, SCOPE)
    ledger.grant(NS, "store_memory")
    insert(ledger)
    insert(ledger, ns=OTHER)
    ledger.revoke(NS, "store_memory")
    assert eligible(ledger) == 2
    ledger.revoke(NS, SCOPE)
    assert eligible(ledger) == 1


def test_the_gate_keeps_each_namespace_apart_and_nothing_it_adds_is_eligible(ledger):
    gate = TrainingManifestGate(ledger)
    ledger.grant(NS, SCOPE)
    ledger.grant(OTHER, SCOPE)
    gate.add_candidate(NS, "same", "mem1")
    gate.add_candidate(OTHER, "same", "mem2")
    assert gate.count() == 2 and eligible(ledger) == 0


def test_the_guard_holds_on_another_connection_and_after_reopening(tmp_path):
    path = tmp_path / "consent.db"
    led = ConsentLedger(path)
    TrainingManifestGate(led)
    led.close()
    raw = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError):
        raw.execute("INSERT INTO training_manifest(ns, example_id, consent_scope, eligible, approved_by, approved_at) "
                    "VALUES('user','ex1','use_in_training',1,'shashi',1)")
    raw.close()


OLD = """CREATE TABLE training_manifest (
  example_id TEXT PRIMARY KEY, source_memory_id TEXT, consent_scope TEXT NOT NULL,
  eligible INTEGER NOT NULL DEFAULT 0, approved_by TEXT, approved_at INTEGER,
  dataset_version TEXT, used_in_model TEXT, deleted INTEGER NOT NULL DEFAULT 0);
INSERT INTO training_manifest VALUES ('old1','mem1','use_in_training',1,NULL,NULL,'d1','m1',0);"""


def test_a_table_from_before_keeps_its_rows_but_none_is_eligible(tmp_path):
    path = tmp_path / "consent.db"
    raw = sqlite3.connect(path)
    raw.executescript(OLD)
    raw.close()
    led = ConsentLedger(path)
    led.grant(NS, SCOPE)
    for _ in range(2):  # the upgrade happens once; opening again changes nothing
        TrainingManifestGate(led)
    rows = led.db.execute("SELECT ns, example_id, source_memory_id, eligible, dataset_version, used_in_model "
                          "FROM training_manifest").fetchall()
    assert rows == [("", "old1", "mem1", 0, "d1", "m1")]
    with pytest.raises(sqlite3.IntegrityError):
        update(led, eligible=1, approved_by="shashi", approved_at=1)
    led.close()


def test_a_failed_upgrade_leaves_the_old_table_as_it_was(tmp_path):
    path = tmp_path / "consent.db"
    raw = sqlite3.connect(path)
    raw.executescript(OLD + "CREATE TABLE training_manifest_v0 (x);")  # makes the rename fail
    raw.close()
    led = ConsentLedger(path)
    with pytest.raises(sqlite3.OperationalError):
        TrainingManifestGate(led)
    assert led.db.execute("SELECT example_id, eligible FROM training_manifest").fetchall() == [("old1", 1)]
    led.close()


def test_renewing_consent_means_rows_need_approving_again(ledger, clock):
    ledger.grant(NS, SCOPE)
    insert(ledger)
    clock.ms += 5
    ledger.grant(NS, SCOPE)
    assert eligible(ledger) == 0


def test_an_upgrade_done_by_another_program_first_is_not_repeated(tmp_path):
    path = tmp_path / "consent.db"
    raw = sqlite3.connect(path)
    raw.executescript(OLD)
    raw.close()
    late, first = ConsentLedger(path), ConsentLedger(path)
    first.grant(NS, SCOPE)
    ran = []

    def beat_it(statement):
        if statement.startswith("BEGIN IMMEDIATE") and not ran:
            ran.append(1)
            TrainingManifestGate(first).add_candidate(NS, "new1")

    late.db.set_trace_callback(beat_it)
    TrainingManifestGate(late)
    late.db.set_trace_callback(None)
    assert ran
    rows = late.db.execute("SELECT ns, example_id FROM training_manifest ORDER BY example_id").fetchall()
    assert rows == [(NS, "new1"), ("", "old1")]
    late.close()
    first.close()
