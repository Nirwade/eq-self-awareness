"""The audit hash chain and its anchor file (file 08 section 5). No SQL here; the store owns the queries.

This guards against accidents and partial tampering. Someone who can rewrite both the database and the
anchor file can still forge history.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

FIRST = ""  # prev_hash of the first row


def row_hash(prev_hash: str, audit_id: int, memory_id: str | None, action: str, actor: str, reason: str,
             at: int) -> str:
    canonical = json.dumps([audit_id, memory_id, action, actor, reason, at], ensure_ascii=False,
                           separators=(",", ":"))
    return hashlib.sha256(f"{prev_hash}\n{canonical}".encode()).hexdigest()


def anchor_path(db_path: Path) -> Path:
    return Path(f"{db_path}.anchor")


def read_anchor(db_path: Path) -> tuple[int, str] | None:
    """The last row seen at the end of a session, or None. Raises ValueError if the file is unreadable."""
    try:
        text = anchor_path(db_path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        data = json.loads(text)
        audit_id = int(data["audit_id"])
        if not 0 < audit_id < 2**63:
            raise ValueError("unreadable anchor: row number out of range")
        return audit_id, str(data["row_hash"])
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError(f"unreadable anchor: {error}") from error


def write_anchor(db_path: Path, audit_id: int, last_hash: str) -> None:
    target = anchor_path(db_path)
    temporary = Path(f"{target}.{os.getpid()}.tmp")
    temporary.unlink(missing_ok=True)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    try:
        os.write(fd, json.dumps({"audit_id": audit_id, "row_hash": last_hash}).encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temporary, target)


def remove_anchor(db_path: Path) -> None:
    anchor_path(db_path).unlink(missing_ok=True)
