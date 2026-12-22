"""Export memories to a file the person chooses (file 08 section 9). Every export is recorded, so a later deletion
can name the files that still hold the words: the system cannot reach a copy once it has left the data folder.

The record is a small file beside the database, holding paths and memory ids and no memory text. It is not in the
database, so restoring an older backup cannot lose it."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from eq_memory.model import NotFound, Status

if TYPE_CHECKING:
    from eq_memory.retrieval import MemorySearch


def record_path(db_path: Path) -> Path:
    return db_path.with_name(f"{db_path.stem}.exports.jsonl")


def _records(db_path: Path | None) -> list[dict]:
    if db_path is None:
        return []
    try:
        lines = record_path(db_path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    found = []
    for line in lines:
        try:
            found.append(json.loads(line))
        except ValueError:
            continue  # a half-written last line: that export never got as far as its content
    return found


def export_paths(db_path: Path | None) -> list[str]:
    return list(dict.fromkeys(r["path"] for r in _records(db_path)))


def exports_containing(db_path: Path | None, memory_id: str) -> list[str]:
    return list(dict.fromkeys(r["path"] for r in _records(db_path) if memory_id in r["memory_ids"]))


def _record(db_path: Path, row: dict) -> None:
    handle = os.open(record_path(db_path), os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    try:
        os.write(handle, (json.dumps(row) + "\n").encode())  # one write: parallel exports do not mix lines
        os.fsync(handle)
    finally:
        os.close(handle)


def export_memories(
    search: MemorySearch, out: Path | str, memory_ids: Sequence[str] | None = None,
    clock: Callable[[], int] | None = None,
) -> int:
    """Write live memories (all of them, or those named) to a new file only its owner can read. Returns how many."""
    store = search.store
    out = Path(out).resolve()
    ids = list(store.iter_ids()) if memory_ids is None else list(memory_ids)
    records = []
    for memory_id in ids:
        record = store.get(memory_id)
        if record is None or (record.status is Status.DELETED and memory_ids is not None):
            raise NotFound(memory_id)
        if record.status is not Status.DELETED:
            records.append(record)
    body = json.dumps([{"memory_id": r.memory_id, "kind": r.kind.value, "content": r.content,
                        "created_at": r.created_at} for r in records], indent=1, ensure_ascii=False)
    now = (clock or (lambda: int(time.time() * 1000)))()
    if out.exists():
        raise FileExistsError(f"{out} already exists; choose a new name")
    handle = os.open(out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)  # first: a bad place records nothing
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        try:  # recorded before any content: a stop while writing must not leave an unknown copy
            _record(store.path, {"path": str(out), "at": now, "memory_ids": [r.memory_id for r in records]})
        except BaseException:
            out.unlink(missing_ok=True)
            raise
        file.write(body)
    return len(records)
