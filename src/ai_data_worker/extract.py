"""Extract stage: read a preserved original and produce its text.

Reads only from raw/ and never changes the preserved original. Every attempt,
successful or not, is appended to registry/extractions.jsonl. A failed
extraction is recorded with its reason; nothing is guessed or silently fixed.
MVP scope (D-022): TXT only, strict UTF-8.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from ai_data_worker.ingest import sha256_of_file

EXTRACTOR_VERSION = "1"
SUPPORTED_EXTENSIONS = {".txt"}


class ExtractError(Exception):
    """Raised when extraction cannot even be attempted safely."""


@dataclass(frozen=True)
class ExtractionRecord:
    """One extraction attempt. Written as one line of registry/extractions.jsonl."""

    extraction_id: str
    document_id: str
    extraction_method: str
    extractor_version: str
    extraction_status: str  # "success" or "failed"
    failure_reason: str | None
    char_count: int | None
    extracted_text_sha256: str | None  # hash of the extracted text, not the file
    extracted_path: str | None  # relative to the data directory
    extracted_at: str


def extract_document(document_id: str, data_dir: Path) -> ExtractionRecord:
    """Extract text from the preserved original identified by `document_id`."""
    data_dir = Path(data_dir)
    raw_path = _find_raw_file(document_id, data_dir)
    if sha256_of_file(raw_path) != document_id:
        raise ExtractError(f"Preserved original does not match its id: {raw_path}")

    extension = raw_path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        return _record(document_id, data_dir, "none", failure=(
            f"unsupported_format: {extension or 'no extension'}"))

    try:
        text = raw_path.read_bytes().decode("utf-8-sig")  # strict; drops a BOM
    except UnicodeDecodeError as error:
        return _record(document_id, data_dir, "txt_utf8",
                       failure=f"not_valid_utf8: byte {error.start}")

    relative = Path("extracted") / f"{document_id}.txt"
    _write_text(data_dir / relative, text)
    return _record(document_id, data_dir, "txt_utf8", text=text, path=relative)


def _find_raw_file(document_id: str, data_dir: Path) -> Path:
    matches = sorted((data_dir / "raw").glob(f"{document_id}*"))
    exact = [p for p in matches if p.stem == document_id]
    if len(exact) != 1:
        raise ExtractError(f"No single preserved original for id: {document_id}")
    return exact[0]


def _write_text(path: Path, text: str) -> None:
    """Write via a temporary file so a half-written result is never left."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".partial-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
            out.write(text)
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def _record(document_id, data_dir, method, *, text=None, path=None, failure=None):
    record = ExtractionRecord(
        extraction_id=f"ext_{uuid.uuid4().hex}",
        document_id=document_id,
        extraction_method=method,
        extractor_version=EXTRACTOR_VERSION,
        extraction_status="failed" if failure else "success",
        failure_reason=failure,
        char_count=None if text is None else len(text),
        extracted_text_sha256=(
            None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()
        ),
        extracted_path=None if path is None else str(path),
        extracted_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    )
    registry = data_dir / "registry" / "extractions.jsonl"
    registry.parent.mkdir(parents=True, exist_ok=True)
    with registry.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record), sort_keys=True) + "\n")
    return record
