"""T-S1-10: local technical diagnostics (file 10 section 9): what failed and how long, never what was said."""

from __future__ import annotations

import json
import os
import socket
import stat
from pathlib import Path

import pytest

from eq_core import diagnostics as diag
from eq_core.clock import MS_PER_DAY, FixedClock
from eq_core.diagnostics import REDACTED, Diagnostics

CANARY = "ZXQ-CANARY-7731-private-words"
CANARY_PARTS = [CANARY, CANARY.lower(), CANARY.encode().hex(), "7731-private", "private-words"]
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def clock():
    return FixedClock(1_800_000_000_000)


@pytest.fixture
def store(tmp_path, clock):
    d = Diagnostics(tmp_path / "diag.noindex" / "diagnostics.db", clock=clock)
    yield d
    d.close()


def _raise(exc: BaseException) -> BaseException:
    try:
        raise exc
    except BaseException as caught:  # noqa: BLE001
        return caught


def _all_bytes(folder: Path) -> bytes:
    return b"".join(p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file())


# ---------- criterion 0: what is recorded ----------

def test_a_failure_records_module_step_class_scrubbed_message_and_frames(store):
    def inner():
        secret_local = CANARY  # a local variable: must never be recorded  # noqa: F841
        raise ValueError(f"cannot parse {CANARY}")

    try:
        inner()
    except ValueError as exc:
        assert store.record_failure("m12.adjust", "plan", exc) is True
    (row,) = store.failures()
    assert (row["module"], row["step"], row["error_class"]) == ("m12.adjust", "plan", "ValueError")
    assert row["message"].startswith("ValueError:") and CANARY not in row["message"]
    assert row["frames"] and all(len(f) == 3 for f in row["frames"])
    assert any(f[1] == "inner" for f in row["frames"]) and all(isinstance(f[2], int) for f in row["frames"])
    assert CANARY not in json.dumps(row)


def test_frames_are_built_without_locals_or_source_lines(store):
    code = compile("def boom():\n    pw = 'hunter2-" + CANARY + "'\n    raise RuntimeError('x')\n",
                   "/Users/someone/Projects/eq/src/eq_core/fake_module.py", "exec")
    scope: dict = {}
    exec(code, scope)  # noqa: S102
    try:
        scope["boom"]()
    except RuntimeError as exc:
        store.record_failure("core", "run", exc)
    (row,) = store.failures()
    assert ["eq_core/fake_module.py", "boom", 3] in row["frames"]
    assert "hunter2" not in json.dumps(row) and CANARY not in json.dumps(row)


def test_files_outside_the_code_are_hashed_not_named(store, tmp_path):
    private = tmp_path / f"{CANARY}-my-diary.py"
    private.write_text("def go():\n    raise KeyError('k')\n")
    scope: dict = {}
    exec(compile(private.read_text(), str(private), "exec"), scope)  # noqa: S102
    try:
        scope["go"]()
    except KeyError as exc:
        store.record_failure("core", "run", exc)
    (row,) = store.failures()
    assert row["frames"][-1][0].startswith("<path:") and "diary" not in json.dumps(row)


def test_harmless_messages_are_kept_and_others_become_a_salted_hash(store):
    store.record_failure("db", "write", _raise(RuntimeError("database is locked")))
    store.record_failure("db", "write", _raise(RuntimeError("Timeout")))
    store.record_failure("db", "write", _raise(RuntimeError("my sister Dana is sad")))
    store.record_failure("db", "write", _raise(RuntimeError("my sister Dana is sad")))
    store.record_failure("db", "write", _raise(RuntimeError("something else")))
    rows = {r["id"]: r for r in store.failures()}
    messages = [rows[i]["message"] for i in sorted(rows)]
    assert messages[0] == "database is locked" and messages[1] == "timeout"
    assert messages[2] == messages[3] and messages[2] != messages[4]  # same text, same short hash
    assert all("Dana" not in m and "sister" not in m for m in messages)
    assert messages[2].split(":")[1] and len(messages[2].split(":")[1]) == 8


def test_two_stores_hash_the_same_message_differently(tmp_path, clock):
    a = Diagnostics(tmp_path / "a" / "d.db", clock=clock)
    b = Diagnostics(tmp_path / "b" / "d.db", clock=clock)
    a.record_failure("m", "s", _raise(ValueError("same")))
    b.record_failure("m", "s", _raise(ValueError("same")))
    assert a.failures()[0]["message"] != b.failures()[0]["message"]


def test_our_own_errors_can_carry_a_code(store):
    class Mine(Exception):
        diag_code = "bad_state"

    store.record_failure("core", "run", _raise(Mine(CANARY)))
    assert store.failures()[0]["error_code"] == "bad_state"
    err = _raise(Mine(CANARY))
    err.diag_code = f"free text {CANARY}"
    store.record_failure("core", "run", err)
    assert store.failures()[0]["error_code"] == REDACTED


def test_task_outcome_timings_and_resources_are_recorded(store):
    assert store.record_task("T-S1-10", "ok", attempt=1)
    assert store.record_task("T-S1-11", "failed", attempt=2, error_code="timeout")
    assert store.record_timing("m12.adjust", 12.7, tokens_in=40, tokens_out=9)
    assert store.record_timing("llm", 800, kind="model_call", tokens_in=300, tokens_out=120)
    assert store.snapshot_resources(model_size_mb=4500)
    summary = store.summary()
    assert summary["tasks"] == {"ok": 1, "failed": 1}
    by = {(t["module"], t["kind"]): t for t in summary["timings"]}
    assert by[("m12.adjust", "module")]["avg_ms"] == 12 and by[("llm", "model_call")]["max_ms"] == 800
    rows = store._db.execute("SELECT memory_mb, free_disk_mb, model_size_mb FROM resources").fetchall()
    assert rows[0][0] > 0 and rows[0][1] > 0 and rows[0][2] == 4500


def test_versions_and_model_digests_are_recorded(store):
    digest = "a" * 64
    written = store.record_versions(models=[("llama3.1:8b", "sha256:" + digest)], model_server_version="0.5.1")
    assert written >= 6
    versions = store.summary()["versions"]
    assert versions["python"].startswith("3.") and versions["model_server"] == "0.5.1"
    assert len(versions["lock_hash"]) == 64 and len(versions["git_commit"]) == 40
    assert any(k.startswith("pkg.") for k in versions)
    assert store.summary()["models"] == [{"name": "llama3.1:8b", "digest": "sha256:" + digest}]


def test_versions_without_a_project_folder_do_not_crash(tmp_path, clock):
    d = Diagnostics(tmp_path / "d.db", clock=clock, project_root=tmp_path / "empty")
    assert d.record_versions() >= 3
    assert "lock_hash" not in d.summary()["versions"] and "git_commit" not in d.summary()["versions"]


def test_a_packed_ref_git_head_is_read(tmp_path, clock):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (tmp_path / ".git" / "packed-refs").write_text("# pack\n" + "b" * 40 + " refs/heads/main\n")
    d = Diagnostics(tmp_path / "d" / "d.db", clock=clock, project_root=tmp_path)
    assert d._git_commit() == "b" * 40


# ---------- criterion 1: typed fields only ----------

@pytest.mark.parametrize("bad", ["Has Spaces", "UPPER", "a;b", "x" * 41, "", None, 5, f"hello {CANARY}"])
def test_a_module_or_step_that_is_not_a_short_code_word_is_redacted(store, bad):
    store.record_failure(bad, bad, _raise(ValueError("x")))
    row = store.failures()[0]
    assert row["module"] == REDACTED and row["step"] == REDACTED
    assert CANARY not in json.dumps(row)


@pytest.mark.parametrize("bad", ["", "no digit here", "x" * 40, "a b1", None, 5, [1], f"free text {CANARY}"])
def test_a_task_id_must_be_a_short_opaque_id(store, bad):
    store.record_task(bad, "ok")
    assert store._db.execute("SELECT task_id FROM tasks").fetchone()[0] == REDACTED


@pytest.mark.parametrize("bad", ["done", "OK", "", None, 3, f"ok {CANARY}"])
def test_a_status_must_be_one_of_the_four(store, bad):
    store.record_task("T-1", bad)
    assert store._db.execute("SELECT status FROM tasks").fetchone()[0] == REDACTED


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True, "12", None, 10**15, [1]])
def test_numbers_must_be_numbers_in_range(store, bad):
    store.record_timing("core", bad, tokens_in=bad, tokens_out=bad)
    assert store._db.execute("SELECT duration_ms, tokens_in, tokens_out FROM timings").fetchone() == (None, None, None)


def test_versions_and_digests_must_have_their_shape(store):
    store.record_version("python", "3.12.1")
    store.record_version("python", f"free text {CANARY}")
    store.record_version(f"free name {CANARY}", "1.0")
    store.record_model("m", "not hex at all")
    store.record_model("m2", CANARY)
    rows = store._db.execute("SELECT name, value FROM versions ORDER BY id").fetchall()
    assert rows == [("python", "3.12.1"), ("python", REDACTED), (REDACTED, "1.0")]
    assert [r[0] for r in store._db.execute("SELECT digest FROM models")] == [REDACTED, REDACTED]


def test_the_tables_hold_only_typed_columns_and_no_free_text_column():
    ddl = diag.SCHEMA.lower()
    for forbidden in ("text_body", "content", "prompt", "output", "query", "locals", "args", "source_line"):
        assert forbidden not in ddl
    assert "journal_mode=delete" in (Path(diag.__file__).read_text().lower().replace(" ", ""))


def test_recording_never_raises_into_the_caller(store):
    class Hostile(Exception):
        def __str__(self):
            raise RuntimeError("broken str")

        @property
        def diag_code(self):
            raise RuntimeError("broken property")

    assert store.record_failure("core", "run", _raise(Hostile())) in (True, False)
    store.close()
    assert store.record_task("T-1", "ok") is False
    assert store.record_timing("core", 1) is False
    assert store.record_failure("core", "run", _raise(ValueError("x"))) is False
    assert store.dropped >= 3


# ---------- criterion 2: the canary never reaches the store ----------

def test_planted_text_never_reaches_the_store(tmp_path, clock):
    folder = tmp_path / "diag.noindex"
    d = Diagnostics(folder / "diagnostics.db", clock=clock)
    private = tmp_path / f"{CANARY}.py"
    private.write_text(f"def go():\n    note = '{CANARY}'\n    raise OSError('{CANARY}')\n")
    scope: dict = {}
    exec(compile(private.read_text(), str(private), "exec"), scope)  # noqa: S102
    errors = []
    for build in (lambda: scope["go"](), lambda: (_ for _ in ()).throw(ValueError(CANARY, CANARY)),
                  lambda: int(CANARY), lambda: {}[CANARY], lambda: open(f"/nonexistent/{CANARY}")):  # noqa: SIM115
        try:
            build()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    chained = ValueError(f"outer {CANARY}")
    chained.__cause__ = KeyError(CANARY)
    errors.append(_raise(chained))
    for index, exc in enumerate(errors):
        d.record_failure(f"mod{index}", "step", exc)
        d.record_failure(f"said {CANARY}", f"said {CANARY.lower()}", exc)
    said = f"what she said: {CANARY}"  # free text in a typed field: not the shape of a code word, id, version or digest
    d.record_task(said, said)
    d.record_task("T-9", "failed", 1, error_code=f"code {CANARY}")
    d.record_timing(said, 5, kind=said)
    d.record_version(said, said)
    d.record_model(said, said)
    d.record_versions(models=[(said, said)], model_server_version=said)
    d.snapshot_resources()
    texts = [d.export_text(), json.dumps(d.summary()), json.dumps(d.failures())]
    d.close()
    blob = _all_bytes(tmp_path / "diag.noindex") + b"".join(t.encode() for t in texts)
    for part in CANARY_PARTS:
        assert part.encode() not in blob, part


def test_a_task_id_must_look_like_a_task_id_so_hyphenated_notes_are_refused(store):
    for note in (CANARY, "CANARY-Zq9-private-note", "my-note-9", "t-s1-10", "T-S1-10 and more"):
        store.record_task(note, "ok")
    for good in ("T-S1-10", "X-24", "T-LEG-08", "T-A-006", "T-S7-R1"):
        store.record_task(good, "ok")
    ids = [r[0] for r in store._db.execute("SELECT task_id FROM tasks ORDER BY id")]
    assert ids == [REDACTED] * 5 + ["T-S1-10", "X-24", "T-LEG-08", "T-A-006", "T-S7-R1"]


def test_known_limit_a_model_or_version_name_of_the_right_shape_is_stored(store):
    """Typed means shape, not meaning: names and versions are chosen by code. A short word-like string would be kept."""
    store.record_model(CANARY, "ab" * 16)
    store.record_version(CANARY, CANARY)
    assert store._db.execute("SELECT name FROM models").fetchone()[0] == CANARY
    assert store._db.execute("SELECT value FROM versions").fetchone()[0] == CANARY


def test_the_known_limit_a_lower_case_word_has_the_shape_of_a_module_name(store):
    store.record_failure("dana", "run", _raise(ValueError("x")))  # callers must pass constants
    assert store.failures()[0]["module"] == "dana"


def test_old_rows_are_zeroed_in_the_file_when_deleted(tmp_path, clock):
    folder = tmp_path / "diag.noindex"
    d = Diagnostics(folder / "diagnostics.db", clock=clock)
    d.record_failure("zzmarkermodule", "zzmarkerstep", _raise(ValueError("x")))
    d._db.commit() if d._db.in_transaction else None
    assert b"zzmarkermodule" in _all_bytes(folder)
    clock.advance(days=31)
    assert d.purge() == 1
    d.close()
    assert b"zzmarkermodule" not in _all_bytes(folder)


# ---------- criterion 3: no network call ----------

def test_nothing_in_the_store_touches_the_network(store, tmp_path, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("network call attempted")

    for name in ("getaddrinfo", "gethostbyname", "create_connection"):
        monkeypatch.setattr(socket, name, deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "sendto", deny)
    store.record_failure("core", "run", _raise(ValueError("x")))
    store.record_task("T-1", "ok")
    store.record_versions()
    store.snapshot_resources()
    store.summary()
    store.export_to(tmp_path / "out.json")
    assert diag.main(["--db", str(tmp_path / "diag.noindex" / "diagnostics.db"), "summary"]) == 0


def test_the_module_imports_no_network_library():
    text = Path(diag.__file__).read_text()
    for word in ("import socket", "import requests", "urllib", "http.client", "import ssl", "import asyncio",
                 "import subprocess", "import ctypes", "smtplib", "webbrowser", "os.system"):
        assert word not in text, word


# ---------- criterion 4: 30-day retention ----------

def test_the_default_retention_is_30_days_and_rows_expire_at_that_age(tmp_path, clock):
    path = tmp_path / "d" / "diagnostics.db"
    d = Diagnostics(path, clock=clock)
    assert d._retention_days == 30
    d.record_failure("core", "run", _raise(ValueError("x")))
    d.record_task("T-1", "ok")
    d.record_timing("core", 5)
    d.record_resources(1, 2, 3)
    d.record_version("python", "3.12.1")
    d.record_model("m", "ab" * 16)
    clock.advance(days=29)
    assert d.purge() == 0
    clock.advance(days=2)
    assert d.purge() == 6
    assert d.failures() == [] and d.summary()["tasks"] == {}


def test_rows_expire_when_the_store_is_opened_again(tmp_path, clock):
    path = tmp_path / "d" / "diagnostics.db"
    d = Diagnostics(path, clock=clock)
    d.record_failure("core", "run", _raise(ValueError("x")))
    d.close()
    clock.advance(days=40)
    d2 = Diagnostics(path, clock=clock)
    assert d2.failures() == []


def test_retention_can_be_set_but_only_to_a_sane_number(tmp_path, clock):
    d = Diagnostics(tmp_path / "a.db", clock=clock, retention_days=7)
    d.record_task("T-1", "ok")
    clock.advance(days=8)
    assert d.purge() == 1
    for bad in (0, -1, 366, 1.5, True, None, "30"):
        with pytest.raises(diag.DiagnosticsError):
            Diagnostics(tmp_path / "b.db", clock=clock, retention_days=bad)


def test_the_salt_survives_purges_and_reopening(tmp_path, clock):
    path = tmp_path / "d" / "diagnostics.db"
    d = Diagnostics(path, clock=clock)
    salt = d._salt
    clock.advance(days=100)
    d.purge()
    d.close()
    assert Diagnostics(path, clock=clock)._salt == salt


# ---------- the file: place and permissions ----------

def test_the_store_file_is_private_and_in_a_noindex_folder(tmp_path, clock):
    path = tmp_path / "diagnostics.noindex" / "diagnostics.db"
    Diagnostics(path, clock=clock)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert diag.DEFAULT_PATH.parent.name.endswith(".noindex") and diag.DEFAULT_PATH.parts[0] == "data"


def test_an_existing_store_file_with_loose_permissions_is_tightened_but_a_folder_we_did_not_make_is_left(tmp_path, clock):
    path = tmp_path / "diagnostics.noindex" / "diagnostics.db"
    Diagnostics(path, clock=clock).close()
    path.chmod(0o644)
    Diagnostics(path, clock=clock)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    other = tmp_path / "shared"
    other.mkdir(mode=0o755)
    other.chmod(0o755)
    Diagnostics(other / "d.db", clock=clock)
    assert stat.S_IMODE(other.stat().st_mode) == 0o755


def test_no_journal_or_wal_file_is_left_behind(tmp_path, clock):
    d = Diagnostics(tmp_path / "x.noindex" / "diagnostics.db", clock=clock)
    d.record_failure("core", "run", _raise(ValueError("x")))
    d.close()
    assert sorted(p.name for p in (tmp_path / "x.noindex").iterdir()) == ["diagnostics.db"]


# ---------- criterion 5: eq-diag summary, show, export ----------

@pytest.fixture
def filled(tmp_path, clock):
    path = tmp_path / "diag.noindex" / "diagnostics.db"
    d = Diagnostics(path, clock=clock)
    d.record_failure("m12.adjust", "plan", _raise(ValueError(CANARY)))
    d.record_failure("m12.adjust", "plan", _raise(KeyError("k")))
    d.record_failure("llm", "call", _raise(RuntimeError("timeout")))
    d.record_timing("llm", 800, kind="model_call", tokens_in=10, tokens_out=5)
    d.record_task("T-1", "ok", 1)
    d.record_versions()
    d.close()
    return path


def test_summary_lists_failures_by_module_with_counts_last_class_timings_and_versions(filled, capsys):
    assert diag.main(["--db", str(filled), "summary"]) == 0
    out = capsys.readouterr().out
    assert "m12.adjust: 2 (last: KeyError)" in out and "llm: 1 (last: RuntimeError)" in out
    assert "llm [model_call]: 1 calls, avg 800 ms" in out and "python:" in out and "ok=1" in out
    assert CANARY not in out


def test_show_prints_one_failure_or_says_there_is_none(filled, capsys):
    assert diag.main(["--db", str(filled), "show", "3"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["module"] == "llm" and shown["message"] == "timeout" and shown["frames"]
    assert diag.main(["--db", str(filled), "show", "99"]) == 1
    assert "no failure with id 99" in capsys.readouterr().out


def test_export_without_out_only_previews_and_writes_nothing(filled, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = sorted(p.name for p in tmp_path.rglob("*"))
    assert diag.main(["--db", str(filled), "export"]) == 0
    out = capsys.readouterr().out
    assert "preview only; nothing was written" in out and '"failures"' in out and CANARY not in out
    assert sorted(p.name for p in tmp_path.rglob("*")) == before


def test_export_with_out_shows_then_writes_a_private_new_file_and_never_overwrites(filled, capsys, tmp_path):
    out_file = tmp_path / "bundle.json"
    assert diag.main(["--db", str(filled), "export", "--out", str(out_file)]) == 0
    printed = capsys.readouterr().out
    assert printed.index('"failures"') < printed.index("written to")
    assert stat.S_IMODE(out_file.stat().st_mode) == 0o600
    bundle = json.loads(out_file.read_text())
    assert set(bundle) >= {"failures", "tasks", "timings", "resources", "versions", "models", "retention_days"}
    assert CANARY not in out_file.read_text()
    out_file.write_text("keep me")
    assert diag.main(["--db", str(filled), "export", "--out", str(out_file)]) == 1
    assert out_file.read_text() == "keep me"


def test_eq_diag_without_a_store_says_so_and_creates_nothing(tmp_path, capsys):
    missing = tmp_path / "nope.noindex" / "diagnostics.db"
    assert diag.main(["--db", str(missing), "summary"]) == 0
    assert "no diagnostics recorded yet" in capsys.readouterr().out
    assert not missing.parent.exists()


def test_eq_diag_is_a_declared_command():
    text = (ROOT / "pyproject.toml").read_text()
    assert 'eq-diag = "eq_core.diagnostics:main"' in text


def test_the_policy_in_file_10_matches():
    doc = (ROOT / "docs" / "design" / "10_SECURITY_PRIVACY.md").read_text()
    assert "Kept 30 days by default" in doc and "`eq-diag summary`" in doc and "no network call" in doc.lower()
    assert os.path.exists(ROOT / "docs" / "design" / "18_DIAGNOSTICS.md")
    assert MS_PER_DAY == 86_400_000


# ---------- hardening from review: foreign files, threads, odd paths ----------

def _foreign(path):
    import sqlite3

    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY, ts_ms INTEGER, note TEXT)")
    db.execute("INSERT INTO tasks (ts_ms, note) VALUES (1, 'precious')")
    db.commit()
    db.close()


def test_a_database_that_is_not_ours_is_refused_and_left_untouched(tmp_path, clock):
    path = tmp_path / "other.db"
    _foreign(path)
    before = path.read_bytes()
    folder_mode = stat.S_IMODE(tmp_path.stat().st_mode)
    with pytest.raises(diag.DiagnosticsError):
        Diagnostics(path, clock=clock)
    assert path.read_bytes() == before and stat.S_IMODE(tmp_path.stat().st_mode) == folder_mode


def test_a_file_that_is_not_a_database_is_refused_and_left_untouched(tmp_path, clock):
    path = tmp_path / "notes.txt"
    path.write_text("my private notes")
    with pytest.raises(diag.DiagnosticsError):
        Diagnostics(path, clock=clock)
    assert path.read_text() == "my private notes"


def test_eq_diag_on_a_foreign_file_says_so_and_changes_nothing(tmp_path, capsys):
    path = tmp_path / "other.db"
    _foreign(path)
    before = path.read_bytes()
    assert diag.main(["--db", str(path), "summary"]) == 1
    assert "cannot open the diagnostics store" in capsys.readouterr().out
    assert path.read_bytes() == before


def test_our_own_store_reopens_and_an_empty_file_is_accepted(tmp_path, clock):
    path = tmp_path / "d.db"
    path.write_bytes(b"")
    Diagnostics(path, clock=clock).close()
    Diagnostics(path, clock=clock).close()


def test_recording_from_other_threads_works_and_reading_does_too(store):
    import threading

    def work(n):
        for i in range(25):
            store.record_timing("core", n * 100 + i)
            store.record_task("T-S1-10", "ok", i)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert store.dropped == 0
    assert store.summary()["tasks"] == {"ok": 100}
    assert store._db.execute("SELECT COUNT(*) FROM timings").fetchone()[0] == 100


def test_summary_can_be_read_from_another_thread(store):
    import threading

    store.record_task("T-S1-10", "ok", 1)
    result = {}
    t = threading.Thread(target=lambda: result.update(store.summary()))
    t.start()
    t.join()
    assert result["tasks"] == {"ok": 1}


def test_export_into_a_missing_folder_is_a_clean_message_not_a_traceback(filled, capsys, tmp_path):
    assert diag.main(["--db", str(filled), "export", "--out", str(tmp_path / "nope" / "b.json")]) == 1
    assert "not written: FileNotFoundError" in capsys.readouterr().out


def test_the_default_store_is_in_the_project_wherever_eq_diag_is_run(tmp_path, monkeypatch):
    monkeypatch.delenv("EQ_DIAG_DB", raising=False)
    monkeypatch.chdir(tmp_path)
    assert diag.default_path() == ROOT / "data" / "diagnostics.noindex" / "diagnostics.db"
    monkeypatch.setenv("EQ_DIAG_DB", str(tmp_path / "mine.db"))
    assert diag.default_path() == tmp_path / "mine.db"
