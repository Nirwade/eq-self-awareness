"""Local technical diagnostics (T-S1-10, D-078, file 10 section 9): what failed, how long it took, what versions ran,
without ever recording what the person said. Local only: no network, no telemetry.

Rules (tested):
1. Typed fields only. Every value written is a number, an enum, an id, a short code word, a hex digest, a version, or a
   code location. A value that does not have the shape of its field is stored as `<redacted>`; a number outside its range
   as nothing. There is no free-text column.
2. An exception is recorded as: module, step, class name, a *scrubbed* message, an optional code from our own errors
   (`exc.diag_code`), and the stack as (file, function, line) frames built without local variables and without source lines.
   The message is kept only if it is on a small list of known harmless messages; otherwise it becomes `Class:hash8`, a salted
   hash that shows "same error again" without showing the text. Files outside this code's `src/` or `site-packages/` are hashed.
3. Recording never raises into the caller: a failure to record is counted (`dropped`) and the program carries on.
4. The store is one SQLite file in a `.noindex` folder (Spotlight skips those): folder 0700, file 0600, deleted rows are
   zeroed (`secure_delete`), rows older than the retention (30 days by default) are deleted when the store opens and on `purge`.
5. `eq-diag summary`, `show`, `export`. Export shows the whole bundle first and writes a file only when `--out` is given,
   never over an existing file; the file is 0600.
Not covered (docs/design/18_DIAGNOSTICS.md): a code word, model name or version chosen by a *caller* is trusted to be a constant
(a lower-case word has the right shape, so `module=dana` would be stored); the salted message hash lives in the same file, so a short
message can be guessed and confirmed by someone who has the file; Time Machine exclusion needs the installer (not yet built).
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import resource
import secrets
import shutil
import sqlite3
import sys
import threading
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from eq_core import startup_checks
from eq_core.clock import Clock, SystemClock

MS_PER_DAY = 86_400_000
DEFAULT_RETENTION_DAYS = 30
DEFAULT_PATH = Path("data") / "diagnostics.noindex" / "diagnostics.db"  # relative to the project folder, see default_path()
REDACTED = "<redacted>"
MAX_FRAMES = 40
STATUSES = ("ok", "failed", "retried", "escalated")
TIMING_KINDS = ("module", "model_call")
PACKAGES = ("fastembed", "numpy", "pypdf", "pyyaml", "turbovec")
HARMLESS_MESSAGES = frozenset({
    "database is locked", "timeout", "timed out", "disk i/o error", "out of memory", "unable to open database file",
    "model not loaded", "connection refused",
})

_WORD = re.compile(r"[a-z][a-z0-9_.]{0,39}")  # a module, step, code or kind: lower-case word
_ID = re.compile(r"[A-Z]{1,4}(?:-[A-Z0-9]{1,4}){0,2}-[A-Z]?[0-9]{1,4}")  # a task id such as T-S1-10, X-24, T-LEG-08
_CLASS = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,59}")
_FILE = re.compile(r"[A-Za-z0-9_./<>:-]{1,120}")
_FUNC = re.compile(r"[A-Za-z_<][A-Za-z0-9_<>.]{0,79}")
_VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+:-]{0,127}")
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,59}")
_HEX = re.compile(r"(sha256:)?[0-9a-f]{8,128}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS failures (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, module TEXT NOT NULL, step TEXT NOT NULL, error_class TEXT NOT NULL,
  message TEXT NOT NULL, error_code TEXT, frames TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, task_id TEXT NOT NULL, status TEXT NOT NULL, attempt INTEGER,
  error_code TEXT);
CREATE TABLE IF NOT EXISTS timings (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, module TEXT NOT NULL, kind TEXT NOT NULL, duration_ms INTEGER,
  tokens_in INTEGER, tokens_out INTEGER);
CREATE TABLE IF NOT EXISTS resources (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, memory_mb INTEGER, free_disk_mb INTEGER, model_size_mb INTEGER);
CREATE TABLE IF NOT EXISTS versions (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS models (
  id INTEGER PRIMARY KEY, ts_ms INTEGER NOT NULL, name TEXT NOT NULL, digest TEXT NOT NULL);
"""
TABLES = ("failures", "tasks", "timings", "resources", "versions", "models")


class DiagnosticsError(Exception):
    pass


def _locked(method):  # type: ignore[no-untyped-def]
    """Run a method holding the store's lock, so another thread cannot use the connection at the same moment."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


# ---------- typed values: the only way anything gets into the store ----------

def _word(value: object) -> str:
    return value if isinstance(value, str) and _WORD.fullmatch(value) else REDACTED


def _opaque_id(value: object) -> str:
    return value if isinstance(value, str) and _ID.fullmatch(value) else REDACTED


def _class_name(value: object) -> str:
    return value if isinstance(value, str) and _CLASS.fullmatch(value) else REDACTED


def _version(value: object) -> str:
    return value if isinstance(value, str) and _VERSION.fullmatch(value) else REDACTED


def _version_name(value: object) -> str:
    if not isinstance(value, str) or not _NAME.fullmatch(value):
        return REDACTED
    return value


def _digest(value: object) -> str:
    return value if isinstance(value, str) and _HEX.fullmatch(value) else REDACTED


def _number(value: object, high: int = 10**12) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    number = int(value)
    return number if 0 <= number <= high else None


def _enum(value: object, allowed: Sequence[str]) -> str:
    return value if isinstance(value, str) and value in allowed else REDACTED


# ---------- the store ----------

class Diagnostics:
    def __init__(self, path: Path | str = DEFAULT_PATH, clock: Clock | None = None,
                 retention_days: int = DEFAULT_RETENTION_DAYS, project_root: Path | None = None) -> None:
        if not isinstance(retention_days, int) or isinstance(retention_days, bool) or not 1 <= retention_days <= 365:
            raise DiagnosticsError("retention must be 1 to 365 days")
        self._path = Path(path)
        self._clock = clock or SystemClock()
        self._retention_days = retention_days
        self._root = project_root
        self.dropped = 0
        self._lock = threading.RLock()
        self._open()
        self._salt = self._load_salt()
        self.purge()

    # -- setup --
    def _open(self) -> None:
        folder = self._path.parent
        created = not folder.exists()
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if created:
            os.chmod(folder, 0o700)  # only a folder this code made is ever changed
        existed = self._path.exists() and self._path.stat().st_size > 0
        if existed and not self._is_ours(self._path):
            raise DiagnosticsError("that file is not a diagnostics store; it was left untouched")
        fd = os.open(self._path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        os.chmod(self._path, 0o600)
        self._db = sqlite3.connect(self._path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=DELETE")  # no -wal file that could keep old rows
        self._db.execute("PRAGMA secure_delete=ON")  # deleted rows are overwritten with zeros
        self._db.executescript(SCHEMA)
        self._db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('store', 'eq-diagnostics')")

    @staticmethod
    def _is_ours(path: Path) -> bool:
        """True only for a SQLite file we made: it has our marker row in its meta table. Never writes to the file."""
        try:
            probe = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                row = probe.execute("SELECT value FROM meta WHERE key='store'").fetchone()
            finally:
                probe.close()
            return bool(row) and row[0] == "eq-diagnostics"
        except sqlite3.Error:
            return False

    def _load_salt(self) -> str:
        row = self._db.execute("SELECT value FROM meta WHERE key='salt'").fetchone()
        if row:
            return str(row[0])
        salt = secrets.token_hex(16)
        self._db.execute("INSERT INTO meta (key, value) VALUES ('salt', ?)", (salt,))
        return salt

    @_locked
    def close(self) -> None:
        self._db.close()

    def _hash(self, text: str) -> str:
        return hashlib.sha256((self._salt + text).encode("utf-8", "replace")).hexdigest()[:8]

    # -- retention --
    def purge(self) -> int:
        """Delete rows older than the retention; returns how many were deleted."""
        cutoff = self._clock.now_ms() - self._retention_days * MS_PER_DAY
        total = 0
        with self._lock:
            for table in TABLES:
                total += self._db.execute(f"DELETE FROM {table} WHERE ts_ms < ?", (cutoff,)).rowcount
        return total

    # -- writing (never raises into the caller) --
    def _write(self, sql: str, values: tuple[Any, ...]) -> bool:
        try:
            with self._lock:
                self._db.execute(sql, values)
            return True
        except Exception:  # noqa: BLE001 (recording must never break the program)
            self.dropped += 1
            return False

    def _scrub_message(self, exc: BaseException) -> str:
        try:
            text = str(exc)
        except Exception:  # noqa: BLE001 (a broken __str__)
            text = ""
        if text.strip().lower() in HARMLESS_MESSAGES:
            return text.strip().lower()
        return f"{type(exc).__name__}:{self._hash(text)}"

    def _frame_file(self, filename: str) -> str:
        normal = filename.replace("\\", "/")
        for marker in ("/src/", "/site-packages/"):
            if marker in normal:
                tail = normal.rsplit(marker, 1)[1]
                if _FILE.fullmatch(tail) and not tail.startswith("."):
                    return tail
        return f"<path:{self._hash(normal)}>"

    def _frames(self, exc: BaseException) -> list[list[Any]]:
        try:
            frames = traceback.extract_tb(exc.__traceback__)[-MAX_FRAMES:]  # no locals, no source lines
        except Exception:  # noqa: BLE001
            return []
        out: list[list[Any]] = []
        for frame in frames:
            func = frame.name if isinstance(frame.name, str) and _FUNC.fullmatch(frame.name) else REDACTED
            out.append([self._frame_file(frame.filename), func, _number(frame.lineno, 10**7)])
        return out

    def record_failure(self, module: str, step: str, exc: BaseException) -> bool:
        try:
            code = getattr(exc, "diag_code", None)
            code_value = _word(code) if code is not None else None
            return self._write(
                "INSERT INTO failures (ts_ms, module, step, error_class, message, error_code, frames) VALUES (?,?,?,?,?,?,?)",
                (self._clock.now_ms(), _word(module), _word(step), _class_name(type(exc).__name__),
                 self._scrub_message(exc), code_value, json.dumps(self._frames(exc))),
            )
        except Exception:  # noqa: BLE001
            self.dropped += 1
            return False

    def record_task(self, task_id: str, status: str, attempt: int | None = None, error_code: str | None = None) -> bool:
        return self._write(
            "INSERT INTO tasks (ts_ms, task_id, status, attempt, error_code) VALUES (?,?,?,?,?)",
            (self._clock.now_ms(), _opaque_id(task_id), _enum(status, STATUSES), _number(attempt, 1000),
             _word(error_code) if error_code is not None else None),
        )

    def record_timing(self, module: str, duration_ms: float, kind: str = "module", tokens_in: int | None = None,
                      tokens_out: int | None = None) -> bool:
        return self._write(
            "INSERT INTO timings (ts_ms, module, kind, duration_ms, tokens_in, tokens_out) VALUES (?,?,?,?,?,?)",
            (self._clock.now_ms(), _word(module), _enum(kind, TIMING_KINDS), _number(duration_ms, 10**9),
             _number(tokens_in), _number(tokens_out)),
        )

    def record_resources(self, memory_mb: float | None = None, free_disk_mb: float | None = None,
                         model_size_mb: float | None = None) -> bool:
        return self._write(
            "INSERT INTO resources (ts_ms, memory_mb, free_disk_mb, model_size_mb) VALUES (?,?,?,?)",
            (self._clock.now_ms(), _number(memory_mb), _number(free_disk_mb), _number(model_size_mb)),
        )

    def snapshot_resources(self, model_size_mb: float | None = None) -> bool:
        """Record this process's peak memory and the free space of the disk holding the store."""
        try:
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS
            memory = peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024
            free = shutil.disk_usage(self._path.parent).free / (1024 * 1024)
            return self.record_resources(memory, free, model_size_mb)
        except Exception:  # noqa: BLE001
            self.dropped += 1
            return False

    def record_version(self, name: str, value: str) -> bool:
        return self._write("INSERT INTO versions (ts_ms, name, value) VALUES (?,?,?)",
                           (self._clock.now_ms(), _version_name(name), _version(value)))

    def record_model(self, name: str, digest: str) -> bool:
        return self._write("INSERT INTO models (ts_ms, name, digest) VALUES (?,?,?)",
                           (self._clock.now_ms(), _version_name(name), _digest(digest)))

    def record_versions(self, models: Sequence[tuple[str, str]] = (), model_server_version: str | None = None) -> int:
        """Record software versions: Python, OS, lock hash, git commit, key packages, model digests, model server."""
        written = 0
        facts: list[tuple[str, str | None]] = [
            ("python", platform.python_version()), ("os", platform.mac_ver()[0] or platform.release()),
            ("machine", platform.machine()), ("lock_hash", self._lock_hash()), ("git_commit", self._git_commit()),
            ("model_server", model_server_version),
        ]
        for package in PACKAGES:
            try:
                facts.append((f"pkg.{package}", importlib.metadata.version(package)))
            except importlib.metadata.PackageNotFoundError:
                continue
        for name, value in facts:
            if value is not None:
                written += self.record_version(name, value)
        for name, digest in models:
            written += self.record_model(name, digest)
        return written

    def _find_root(self) -> Path | None:
        if self._root is not None:
            return self._root
        here = Path(__file__).resolve()
        for parent in here.parents:
            if (parent / "pyproject.toml").exists():
                return parent
        return None

    def _lock_hash(self) -> str | None:
        root = self._find_root()
        try:
            return hashlib.sha256((root / "uv.lock").read_bytes()).hexdigest() if root else None
        except OSError:
            return None

    def _git_commit(self) -> str | None:
        """The commit of the code, read from .git without running git."""
        root = self._find_root()
        try:
            head = (root / ".git" / "HEAD").read_text().strip() if root else ""
            if head.startswith("ref: "):
                ref = head[5:]
                ref_file = root / ".git" / ref
                if ref_file.exists():
                    head = ref_file.read_text().strip()
                else:
                    head = next((line.split()[0] for line in (root / ".git" / "packed-refs").read_text().splitlines()
                                 if line.endswith(" " + ref)), "")
            return head if re.fullmatch(r"[0-9a-f]{40}", head) else None
        except (OSError, StopIteration):
            return None

    # -- reading --
    @_locked
    def failures(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._db.execute(
            "SELECT id, ts_ms, module, step, error_class, message, error_code, frames FROM failures ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 1000)),),
        ).fetchall()
        keys = ("id", "ts_ms", "module", "step", "error_class", "message", "error_code", "frames")
        return [{**dict(zip(keys, row, strict=True)), "frames": json.loads(row[7])} for row in rows]

    def failure(self, failure_id: int) -> dict[str, Any] | None:
        rows = [f for f in self.failures(1000) if f["id"] == failure_id]
        return rows[0] if rows else None

    @_locked
    def summary(self) -> dict[str, Any]:
        by_module = [
            {"module": r[0], "failures": r[1], "last_error_class": r[2], "last_ts_ms": r[3]}
            for r in self._db.execute(
                "SELECT module, COUNT(*), (SELECT error_class FROM failures f2 WHERE f2.module=f.module ORDER BY id DESC LIMIT 1),"
                " MAX(ts_ms) FROM failures f GROUP BY module ORDER BY COUNT(*) DESC, module"
            )
        ]
        timings = [
            {"module": r[0], "kind": r[1], "calls": r[2], "avg_ms": round(r[3] or 0), "max_ms": r[4] or 0}
            for r in self._db.execute(
                "SELECT module, kind, COUNT(*), AVG(duration_ms), MAX(duration_ms) FROM timings GROUP BY module, kind ORDER BY module"
            )
        ]
        tasks = dict(self._db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status").fetchall())
        versions: dict[str, str] = {}
        for name, value in self._db.execute("SELECT name, value FROM versions ORDER BY id"):
            versions[name] = value  # the latest value of each name
        models = [{"name": n, "digest": d} for n, d in self._db.execute(
            "SELECT name, digest FROM models WHERE id IN (SELECT MAX(id) FROM models GROUP BY name) ORDER BY name")]
        return {"failures_by_module": by_module, "timings": timings, "tasks": tasks, "versions": versions, "models": models,
                "retention_days": self._retention_days}

    @_locked
    def export_text(self) -> str:
        """The whole bundle as JSON text. Nothing is written; the caller shows it first."""
        bundle: dict[str, Any] = {"retention_days": self._retention_days}
        for table in TABLES:
            cursor = self._db.execute(f"SELECT * FROM {table} ORDER BY id")
            names = [c[0] for c in cursor.description]
            bundle[table] = [dict(zip(names, row, strict=True)) for row in cursor]
        for row in bundle["failures"]:
            row["frames"] = json.loads(row["frames"])
        return json.dumps(bundle, indent=1, sort_keys=True)

    def export_to(self, out: Path | str) -> Path:
        """Write the bundle to a new file (never over an existing one), 0600. Call only when the person asked."""
        target = Path(out)
        text = self.export_text()
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(text + "\n")
        return target


# ---------- eq-diag ----------

def default_path() -> Path:
    """The store of this project: next to pyproject.toml, wherever eq-diag is run from. `EQ_DIAG_DB` overrides it."""
    override = os.environ.get("EQ_DIAG_DB")
    if override:
        return Path(override)
    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").exists():
            return parent / DEFAULT_PATH
    return Path.cwd() / DEFAULT_PATH


def _format_summary(summary: dict[str, Any]) -> str:
    lines = [f"Diagnostics (local only, kept {summary['retention_days']} days)", "", "Failures by module:"]
    lines += [f"  {m['module']}: {m['failures']} (last: {m['last_error_class']})" for m in summary["failures_by_module"]] or ["  none"]
    lines += ["", "Timings:"]
    lines += [f"  {t['module']} [{t['kind']}]: {t['calls']} calls, avg {t['avg_ms']} ms, max {t['max_ms']} ms" for t in summary["timings"]] or ["  none"]
    lines += ["", "Tasks: " + (", ".join(f"{k}={v}" for k, v in sorted(summary["tasks"].items())) or "none"), "", "Versions:"]
    lines += [f"  {k}: {v}" for k, v in sorted(summary["versions"].items())] or ["  none"]
    lines += ["", "Models:"] + ([f"  {m['name']}: {m['digest']}" for m in summary["models"]] or ["  none"])
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eq-diag", description="Local technical diagnostics. Nothing is sent anywhere.")
    parser.add_argument("--db", default=str(default_path()), help="the diagnostics file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("summary", help="recent failures by module, timings, versions")
    show = sub.add_parser("show", help="one failure")
    show.add_argument("id", type=int)
    export = sub.add_parser("export", help="show the bundle; write it only with --out")
    export.add_argument("--out", help="write the bundle to this new file after showing it")
    args = parser.parse_args(argv)
    if args.command == "summary":
        warning = startup_checks.filevault_warning(startup_checks.filevault_state())
        print(f"WARNING: {warning}\n" if warning else "FileVault: on\n")
    if not Path(args.db).exists():
        print("no diagnostics recorded yet")
        return 0
    try:
        diag = Diagnostics(args.db)
    except (DiagnosticsError, sqlite3.Error, OSError) as exc:
        print(f"cannot open the diagnostics store: {type(exc).__name__}: {exc if isinstance(exc, DiagnosticsError) else ''}".rstrip(": "))
        return 1
    try:
        if args.command == "summary":
            print(_format_summary(diag.summary()))
        elif args.command == "show":
            failure = diag.failure(args.id)
            if failure is None:
                print(f"no failure with id {args.id}")
                return 1
            print(json.dumps(failure, indent=1, sort_keys=True))
        else:
            print(diag.export_text())
            if args.out:
                try:
                    print(f"written to {diag.export_to(args.out)}")
                except FileExistsError:
                    print("not written: that file already exists")
                    return 1
                except OSError as exc:
                    print(f"not written: {type(exc).__name__}")
                    return 1
            else:
                print("(preview only; nothing was written. Use --out FILE to save it.)")
    finally:
        diag.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
