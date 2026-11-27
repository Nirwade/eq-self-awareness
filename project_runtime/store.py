"""Append-only JSON-lines storage with a file lock, and the task event log built on it."""

from __future__ import annotations

import fcntl
import json
import os
import time
from collections.abc import Callable
from pathlib import Path


def now_ms() -> int:
    return int(time.time() * 1000)


class JsonlLog:
    """One JSON object per line. Records are only ever appended."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with open(self.path, "a", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
            fcntl.flock(f, fcntl.LOCK_UN)

    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with open(self.path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{self.path.name} line {n} is not valid JSON") from exc
        return out


class TaskStore:
    """Each line is a full snapshot of one task plus who changed it, when, and why."""

    def __init__(self, path: Path, clock: Callable[[], int] = now_ms) -> None:
        self.log = JsonlLog(path)
        self.clock = clock

    def put(self, task: dict, *, event: str, actor: str, note: str = "") -> dict:
        if "id" not in task or "status" not in task:
            raise ValueError("a task needs an id and a status")
        snap = dict(task)
        snap.update({"event": event, "actor": actor, "note": note, "at": self.clock()})
        self.log.append(snap)
        return snap

    def latest(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for rec in self.log.read():
            out[rec["id"]] = rec
        return out

    def history(self, task_id: str) -> list[dict]:
        return [r for r in self.log.read() if r["id"] == task_id]
