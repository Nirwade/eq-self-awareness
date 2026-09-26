"""Ingest stage: preserve an original file and record the intake event.

Decisions this code follows:
- D-021: a preserved original is named by the SHA-256 of its exact bytes,
  stored once and read-only under raw/, and every ingestion event is
  appended to registry/sources.jsonl.
- D-010: license information is captured at intake and never inferred.
  If nothing is supplied, it is recorded as "unknown".
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # read files 1 MB at a time, so large files never load fully into memory
UNKNOWN_LICENSE = "unknown"
READ_ONLY = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH  # r--r--r--


class IngestError(Exception):
    """Raised when a file cannot be ingested safely."""


@dataclass(frozen=True)
class IntakeRecord:
    """One ingestion event. Written as one line of registry/sources.jsonl."""

    source_id: str  # unique per ingestion event
    document_id: str  # SHA-256 of the bytes; same bytes -> same id
    source_type: str
    original_filename: str
    original_path: str
    file_size_bytes: int
    raw_sha256: str  # hash of the file bytes (not of extracted text)
    storage_path: str  # relative to the data directory
    license: str
    ingested_at: str  # UTC, ISO 8601
    already_stored: bool  # True if these exact bytes were preserved before


def sha256_of_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file's bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ingest_file(
    source: Path, data_dir: Path, license: str = UNKNOWN_LICENSE
) -> IntakeRecord:
    """Preserve `source` under `data_dir`/raw and append an intake record.

    The source file is only read, never modified. The stored copy is verified
    against the source hash before it is kept, and is made read-only.
    """
    source = Path(source)
    data_dir = Path(data_dir)
    if not source.is_file():
        raise IngestError(f"Not a regular file: {source}")

    source_hash = sha256_of_file(source)
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    stored_name = source_hash + source.suffix.lower()
    stored_path = raw_dir / stored_name

    already_stored = stored_path.exists()
    if already_stored:
        # Never overwrite a preserved original. Check it is still intact.
        if sha256_of_file(stored_path) != source_hash:
            raise IngestError(
                f"Preserved original has been altered: {stored_path}"
            )
    else:
        _copy_verified(source, stored_path, source_hash)

    record = IntakeRecord(
        source_id=f"src_{uuid.uuid4().hex}",
        document_id=source_hash,
        source_type="local_file",
        original_filename=source.name,
        original_path=str(source.resolve()),
        file_size_bytes=source.stat().st_size,
        raw_sha256=source_hash,
        storage_path=str(Path("raw") / stored_name),
        license=license,
        ingested_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        already_stored=already_stored,
    )
    _append_record(data_dir / "registry" / "sources.jsonl", record)
    return record


def _copy_verified(source: Path, destination: Path, expected_hash: str) -> None:
    """Copy to a temporary file, check its hash, then move it into place."""
    fd, temp_name = tempfile.mkstemp(dir=destination.parent, prefix=".partial-")
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as out, source.open("rb") as src:
            for chunk in iter(lambda: src.read(CHUNK_SIZE), b""):
                out.write(chunk)
        if sha256_of_file(temp_path) != expected_hash:
            raise IngestError(f"Copy did not match source hash: {source}")
        os.chmod(temp_path, READ_ONLY)
        os.replace(temp_path, destination)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def _append_record(registry_path: Path, record: IntakeRecord) -> None:
    """Append one record as one JSON line. Existing lines are never rewritten."""
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    with registry_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record), sort_keys=True) + "\n")
