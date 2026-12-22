"""X-06 finding: turn text that was erased, expired or redacted must also leave the backups, and a restore must
not bring it back."""

import sqlite3
from contextlib import closing

import pytest

from eq_memory import migrations
from eq_memory.embedding import HashEmbedder
from eq_memory.model import Namespace, TurnRole
from eq_memory.retrieval import MemorySearch
from eq_memory.turns import TurnLog

NS = Namespace("shashi")
START = 1_800_000_000_000
LATER = START + 400 * 86_400_000
SECRET, KEPT = "Quillfeather lives behind the blue door", "an ordinary remark about the weather"

REMOVALS = {
    "erase": lambda log, turn: log.erase_turn(turn),
    "conversation": lambda log, turn: log.delete_conversation("c1"),
    "expire": lambda log, turn: log.run_expiry(LATER),
    "redact": lambda log, turn: log.redact(turn, "[removed]"),
    "shorten_retention": lambda log, turn: log.set_retention_days(7, confirm_erasing=log.would_erase(7, LATER)),
}


def setup(tmp_path):
    search = MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact")
    clock = [START]
    log = TurnLog(search.store, lambda: clock[0])
    turn = log.add_turn("c1", TurnRole.USER, SECRET).turn_id
    log.add_turn("c2", TurnRole.USER, KEPT, at=LATER)
    backup = migrations.make_backup(search.store.path)
    clock[0] = LATER
    return search, log, turn, backup


def texts(path):
    with closing(sqlite3.connect(path)) as db:
        return [r[0] for r in db.execute("SELECT text FROM turns ORDER BY at")]


@pytest.mark.parametrize("how", REMOVALS)
def test_removed_turn_text_leaves_the_backups_at_once_and_other_turns_stay(tmp_path, how):
    search, log, turn, backup = setup(tmp_path)
    try:
        REMOVALS[how](log, turn)
        assert b"Quillfeather" not in backup.read_bytes(), how
        assert texts(backup) == texts(search.store.path)
        assert texts(backup)[1] == KEPT
    finally:
        search.close()


@pytest.mark.parametrize("how", REMOVALS)
def test_restoring_a_copy_made_before_the_removal_does_not_bring_the_text_back(tmp_path, how):
    search, log, turn, backup = setup(tmp_path)
    path = search.store.path
    elsewhere = tmp_path / "held-back.db"
    elsewhere.write_bytes(backup.read_bytes())  # a copy the clean-up did not reach
    REMOVALS[how](log, turn)
    search.close()
    backup.write_bytes(elsewhere.read_bytes())
    migrations.restore(path, backup, namespace=str(NS))
    assert b"Quillfeather" not in path.read_bytes()
    assert texts(path)[1] == KEPT


def test_a_backup_that_still_has_removed_text_is_cleaned_at_the_next_open(tmp_path):
    search, log, turn, backup = setup(tmp_path)
    old = backup.read_bytes()
    log.erase_turn(turn)
    search.close()
    backup.write_bytes(old)  # as left by the code before this fix
    MemorySearch.open(tmp_path, NS, HashEmbedder(), "exact").close()
    assert b"Quillfeather" not in backup.read_bytes()


def test_inside_a_transaction_the_backups_wait_for_the_commit(tmp_path):
    search, log, turn, backup = setup(tmp_path)
    try:
        with pytest.raises(RuntimeError), search.store.transaction():
            log.erase_turn(turn)
            assert b"Quillfeather" in backup.read_bytes()
            raise RuntimeError("stopped")
        assert b"Quillfeather" in backup.read_bytes() and texts(search.store.path)[0] == SECRET
    finally:
        search.close()


def test_a_backup_holding_the_redacted_text_loses_it_when_the_turn_is_erased(tmp_path):
    search, log, turn, _first = setup(tmp_path)
    try:
        log.redact(turn, "Sparrowgate only")
        later = migrations.make_backup(search.store.path, clock=lambda: 2_000_000_000)
        log.erase_turn(turn)
        assert b"Sparrowgate" not in later.read_bytes()
        assert texts(later) == texts(search.store.path)
    finally:
        search.close()
