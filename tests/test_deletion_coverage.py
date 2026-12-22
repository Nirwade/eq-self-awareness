"""T-S2-10: every place in the policy (file 08 section 9a) is covered: exports, temporary files, restore leftovers,
backups, the person model's tables, and the honest wording about what is not covered."""

import ast
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from test_deletion import CLAIM_WORDS, NS, TEXT, Clock, add, claim_on, open_search, raw

from eq_memory import migrations
from eq_memory.cli import main as cli_main
from eq_memory.delete import Deletion, statement
from eq_memory.export import export_memories, export_paths, record_path
from eq_memory.migrations import make_backup
from eq_memory.model import Actor, DeleteReason, JournalState, NotFound

SRC = Path(__file__).resolve().parents[1] / "src"
NOW = DeleteReason.USER_REQUESTED


@pytest.fixture
def search(tmp_path):
    s = open_search(tmp_path / "data")
    yield s
    s.close()


def delete(search, record, **kwargs):
    return Deletion(search).delete(record.memory_id, Actor.HUMAN, NOW, **kwargs)


# ---------- exports ----------

def test_an_export_is_recorded_private_and_named_after_deletion_but_not_touched(search, tmp_path):
    record, other = add(search), add(search, "an unrelated note about watering tomato plants")
    out = tmp_path / "outside" / "mine.json"
    out.parent.mkdir()
    assert export_memories(search, out) == 2
    assert out.stat().st_mode & 0o777 == 0o600
    assert {m["content"] for m in json.loads(out.read_text())} == {record.content, other.content}
    before = out.read_bytes()
    result = delete(search, record)
    assert result.exported_copies == (str(out),)
    assert out.read_bytes() == before  # it is the person's file
    assert result.state is JournalState.DONE  # a known export is named, not counted as a failed sweep
    assert str(out) in statement(result)


def test_an_export_without_the_memory_is_not_named(search, tmp_path):
    record, other = add(search), add(search, "an unrelated note about watering tomato plants")
    export_memories(search, tmp_path / "one.json", [other.memory_id])
    assert delete(search, record).exported_copies == ()


def test_export_refuses_an_existing_file_and_a_deleted_memory(search, tmp_path):
    record = add(search)
    (tmp_path / "there.json").write_text("keep me")
    with pytest.raises(FileExistsError):
        export_memories(search, tmp_path / "there.json")
    assert (tmp_path / "there.json").read_text() == "keep me"
    delete(search, record)
    with pytest.raises(NotFound):
        export_memories(search, tmp_path / "new.json", [record.memory_id])
    assert not (tmp_path / "new.json").exists()


def test_the_export_record_is_private_and_holds_no_memory_text(search, tmp_path):
    add(search)
    export_memories(search, tmp_path / "a.json")
    log = record_path(search.store.path)
    assert log.stat().st_mode & 0o777 == 0o600
    assert not any(word in log.read_text().split() for word in TEXT.split())


def test_a_half_written_record_line_does_not_hide_the_other_exports(search, tmp_path):
    record = add(search)
    export_memories(search, tmp_path / "a.json")
    with record_path(search.store.path).open("a") as log:
        log.write('{"path": "/half')
    assert delete(search, record).exported_copies == (str((tmp_path / "a.json").resolve()),)


def test_restoring_an_older_backup_keeps_the_export_record(search, tmp_path):
    record = add(search)
    path = search.store.path
    old = make_backup(path)
    export_memories(search, tmp_path / "a.json")
    search.close()
    migrations.restore(path, old, namespace=str(NS))
    again = open_search(tmp_path / "data")
    try:
        assert delete(again, record).exported_copies == (str((tmp_path / "a.json").resolve()),)
    finally:
        again.close()


def test_an_export_to_a_missing_folder_leaves_no_record(search, tmp_path):
    add(search)
    with pytest.raises(OSError):
        export_memories(search, tmp_path / "nowhere" / "a.json")
    assert export_paths(search.store.path) == []


def test_an_export_saved_inside_the_data_folder_is_named_not_counted_as_a_failed_wipe(search):
    record = add(search)
    out = search.store.path.parent / "my-export.json"
    export_memories(search, out)
    result = delete(search, record)
    assert result.state is JournalState.DONE, result.found_in
    assert result.exported_copies == (str(out.resolve()),)


def test_a_refused_export_is_not_recorded(search, tmp_path):
    add(search)
    (tmp_path / "there.json").write_text("keep me")
    with pytest.raises(FileExistsError):
        export_memories(search, tmp_path / "there.json")
    assert export_paths(search.store.path) == []


# ---------- the sweep reaches every managed place ----------

@pytest.mark.parametrize("name", ["safety_state.json", ".safety-abc.tmp", "egress.jsonl", "shashi/notes.txt",
                                  "shashi/personal.tvim.tmp", "cache/prompt.cache"])
def test_a_copy_of_the_words_anywhere_in_the_data_folder_is_found(search, name):
    record = add(search)
    stray = search.store.path.parent.parent / name
    stray.parent.mkdir(exist_ok=True)
    stray.write_text(f"left behind: {record.content}")
    result = delete(search, record)
    assert result.state is JournalState.NEEDS_REVIEW
    assert result.found_in and name.split("/")[-1] in " ".join(result.found_in)
    assert "not confirmed removed everywhere" in statement(result)


def test_another_memory_areas_database_is_not_counted(search):
    record = add(search)
    other = search.store.path.parent.parent / "someone" / "else.db"
    other.parent.mkdir()
    other.write_text(record.content)
    assert delete(search, record).state is JournalState.DONE


def test_the_database_rows_are_checked_even_when_the_words_are_too_short_to_search_for(search, monkeypatch):
    record = add(search, "Quillon")
    real = migrations.holds_deleted
    seen = []

    def spy(path, memory_ids, claim_ids):
        seen.append((Path(path).name, memory_ids))
        return real(path, memory_ids, claim_ids)

    monkeypatch.setattr(migrations, "holds_deleted", spy)
    result = delete(search, record)
    assert result.sweep.startswith("not run") and seen
    assert all(ids == [record.memory_id] for _name, ids in seen)
    assert "only the database records were checked" in statement(result)


def test_a_database_copy_that_still_holds_a_row_is_noticed(search, tmp_path):
    record = add(search, "Quillon")
    stale = tmp_path / "stale.db"
    with closing(sqlite3.connect(search.store.path)) as source, closing(sqlite3.connect(stale)) as copy:
        source.backup(copy)
    assert migrations.holds_deleted(stale, [record.memory_id], [])
    delete(search, record)
    assert not migrations.holds_deleted(search.store.path, [record.memory_id], [])
    assert migrations.holds_deleted(stale, [record.memory_id], [])


def test_forgotten_claims_leave_no_words_in_claim_tables_of_the_live_file_or_backups(search, tmp_path):
    record = add(search)
    _model, claim = claim_on(search, Clock(), record.memory_id)
    make_backup_path = tmp_path / "copy.db"
    with closing(sqlite3.connect(search.store.path)) as source, closing(sqlite3.connect(make_backup_path)) as copy:
        source.backup(copy)
    assert migrations.holds_deleted(make_backup_path, [], [claim.claim_id])
    result = delete(search, record, forget_claims=True)
    assert result.state is JournalState.DONE, result.found_in
    assert not migrations.holds_deleted(search.store.path, [record.memory_id], [claim.claim_id])
    migrations.apply_deletions(make_backup_path, [record.memory_id], [claim.claim_id])
    for path in (search.store.path, make_backup_path):
        with closing(sqlite3.connect(path)) as db:
            for name in ("person_claims", "claim_evidence", "claim_history"):
                rows = " ".join(map(str, db.execute(f"SELECT * FROM {name}").fetchall()))
                assert "Quillfeather" not in rows, (path.name, name)
        assert not any(word.encode() in raw(path) for word in CLAIM_WORDS.split() if len(word) > 6)


def test_a_vanished_database_file_is_not_recreated(tmp_path):
    gone = tmp_path / "gone.db"
    with pytest.raises(FileNotFoundError):
        migrations.holds_deleted(gone, ["mem_x"], [])
    assert not gone.exists()


def test_a_database_that_vanishes_after_the_check_is_not_created_again(tmp_path, monkeypatch):
    gone = tmp_path / "gone.db"
    monkeypatch.setattr(migrations.os.path, "isfile", lambda path: True)  # it was there a moment ago
    with pytest.raises(sqlite3.OperationalError):
        migrations.holds_deleted(gone, ["mem_x"], [])
    assert not gone.exists()


def test_an_unreadable_copy_is_reported_not_taken_for_clean(search):
    record = add(search)
    search.store.path.with_name(f"{search.store.path.name}.restoring").write_bytes(b"not a database")
    result = delete(search, record)
    assert result.state is JournalState.NEEDS_REVIEW
    assert "restore leftover (cannot be read)" in result.found_in


def test_the_diagnostics_file_and_model_server_logs_are_on_the_list(tmp_path, monkeypatch, real_outside_locations):
    (tmp_path / ".ollama" / "logs").mkdir(parents=True)
    (tmp_path / ".ollama" / "logs" / "server.log").write_text("x")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("EQ_DIAG_DB", str(tmp_path / "diag.db"))
    assert real_outside_locations() == [
        tmp_path / "diag.db", tmp_path / "diag.db-journal", tmp_path / ".ollama" / "logs" / "server.log"]


def test_the_diagnostics_path_matches_the_one_the_diagnostics_module_uses(monkeypatch):
    from eq_core.diagnostics import default_path
    from eq_memory.delete import _diagnostics_path

    monkeypatch.delenv("EQ_DIAG_DB", raising=False)
    assert _diagnostics_path() == default_path()
    monkeypatch.setenv("EQ_DIAG_DB", "/x/y.db")
    assert _diagnostics_path() == default_path()


def test_words_in_a_model_server_log_stop_the_deletion_being_called_clean(search, tmp_path, monkeypatch):
    record = add(search)
    log = tmp_path / "server.log"
    log.write_text(f"prompt={record.content}")
    monkeypatch.setattr("eq_memory.delete.outside_locations", lambda: [log])
    result = delete(search, record)
    assert result.state is JournalState.NEEDS_REVIEW and str(log) in result.found_in
    assert log.read_text() == f"prompt={record.content}"  # read, never changed


def test_the_app_never_gives_the_model_client_a_prompt_log():
    for name in ("eq_ui/app.py", "eq_eval/cli.py"):
        for node in ast.walk(ast.parse((SRC / name).read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "OllamaClient":
                assert "log_path" not in {k.arg for k in node.keywords}, name


def test_shared_everyday_phrases_do_not_raise_a_false_alarm(search):
    record = add(search, "I go running in the morning before work")
    add(search, "I drink coffee in the morning with Anita")
    (search.store.path.parent.parent / "helplines.json").write_text("Helplines in the United States")
    moved = add(search, "I moved to the United States in 2015")
    for each in (record, moved):
        result = delete(search, each)
        assert (result.state, result.sweep) == (JournalState.DONE, "clean"), result.found_in


def test_a_memory_said_twice_is_checked_by_rows_and_said_so(search):
    text = "I keep the spare key under the green flower pot"
    record, _twin = add(search, text), add(search, text + " at home")
    result = delete(search, record)
    assert result.state is JournalState.DONE and result.sweep.startswith("not run: the same words")
    assert "could not be searched for" in statement(result)


@pytest.mark.parametrize("text,copy", [
    ("I keep the spare key under the green flower pot", "note: keep the spare key under the green"),
    ("Zed loves quince", "Zed loves quince"),
])
def test_a_real_copy_of_a_long_run_or_a_whole_short_text_is_still_found(search, text, copy):
    record = add(search, text)
    add(search, "something else entirely about the garden shed")
    (search.store.path.parent.parent / "stray.txt").write_text(copy)
    assert delete(search, record).found_in == ("stray.txt",)


# ---------- temporary files and leftovers ----------

def test_a_restore_leftover_is_removed_the_next_time_the_memory_is_opened(search):
    from eq_memory.sqlite_store import SqliteMemoryStore
    add(search)
    path = search.store.path
    leftover = path.with_name(f"{path.name}.restoring")
    shutil.copy(path, leftover)
    Path(f"{leftover}-journal").write_text(TEXT)
    SqliteMemoryStore.open(path.parent.parent, NS).close()
    assert not leftover.exists() and not Path(f"{leftover}-journal").exists()


def test_sorting_never_uses_a_temporary_file(search):
    assert search.store.connection.execute("PRAGMA temp_store").fetchone()[0] == 2


def test_temporary_files_are_only_made_beside_their_target():
    """File 08 section 9: no temporary file with personal text outside the data folder."""
    allowed = {"eq_eval/conditions.py"}  # evaluation runs on synthetic scenarios only
    for file in SRC.rglob("*.py"):
        name = str(file.relative_to(SRC))
        for node in ast.walk(ast.parse(file.read_text())):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "tempfile"):
                continue
            if node.func.attr == "mkstemp":
                assert "dir" in {k.arg for k in node.keywords}, f"{name}:{node.lineno}"
            else:
                assert name in allowed, f"{name}:{node.lineno} uses tempfile.{node.func.attr}"


def test_no_browser_storage_in_the_chat_window():
    page = (SRC / "eq_ui" / "index.html").read_text()
    assert not any(word in page for word in ("localStorage", "sessionStorage", "indexedDB", "document.cookie"))


# ---------- the command line ----------

def test_the_command_line_exports_and_tells_the_truth_after_deleting(search, tmp_path, monkeypatch, capsys):
    record = add(search)
    data, namespace = search.store.path.parent.parent, NS
    monkeypatch.setattr("eq_memory.cli.FastEmbedEmbedder", lambda *a, **k: search.embedder)
    base = ["--data-dir", str(data), "--user", namespace.user_id, "--space", namespace.memory_space,
            "--backend", search.backend]
    assert cli_main([*base, "export", "--out", str(tmp_path / "cli.json")]) == 0
    assert cli_main([*base, "delete", record.memory_id]) == 0
    said = capsys.readouterr().out
    assert "cli.json" in said and "does not cover copies outside this program" in said
    assert "erased" not in said.lower()


def test_the_statement_never_says_completely_erased(search):
    record = add(search)
    deletion = Deletion(search)
    text = statement(deletion.delete(record.memory_id, Actor.HUMAN, NOW, idempotency_key="k")).lower()
    assert "completely" not in text and "erased" not in text
    assert "time machine" in text and "still holds in memory" in text
    again = deletion.delete(record.memory_id, Actor.HUMAN, NOW, idempotency_key="k")
    assert statement(again) == "That memory had already been deleted."


def test_if_the_export_cannot_be_recorded_no_copy_is_left(search, tmp_path, monkeypatch):
    add(search)

    def full_disk(*args):
        raise OSError("no space")

    monkeypatch.setattr("eq_memory.export._record", full_disk)
    with pytest.raises(OSError):
        export_memories(search, tmp_path / "a.json")
    assert not (tmp_path / "a.json").exists()
