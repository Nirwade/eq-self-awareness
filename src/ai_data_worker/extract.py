"""Extract stage: read a preserved original and produce its text.

Design (D-022, D-023):
- The original in raw/ is only read, never changed.
- Extraction methods are pluggable. Each one is an entry in EXTRACTORS with a
  name, a version, the file types it handles and a function. A file type has
  a default method, and any compatible method can be chosen explicitly, so a
  later quality stage can send a document to a different method.
- Each method's output is kept separately:
  extracted/<document_id>/<method>-v<version>.txt
- "failed" means no text could be produced at all. Text that was produced but
  is empty or poor is a success here; judging it is the quality stage's job.
- Every attempt is appended to registry/extractions.jsonl with the method,
  extractor version, library version and any warnings. Downstream stages
  refer to the extraction_id they used.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import uuid
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ai_data_worker.ingest import sha256_of_file


class ExtractError(Exception):
    """Raised when extraction cannot even be attempted safely."""


class ExtractionFailed(Exception):
    """Raised by an extractor when it cannot produce any text."""

    def __init__(self, reason: str, messages: list[str] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.warnings = messages if messages is not None else []


@dataclass
class ExtractorOutput:
    text: str
    page_count: int | None = None
    pages_with_text: int | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Extractor:
    name: str
    version: str
    extensions: frozenset[str]
    library_version: Callable[[], str | None]
    run: Callable[[Path], ExtractorOutput]


@dataclass(frozen=True)
class ExtractionRecord:
    """One extraction attempt. Written as one line of registry/extractions.jsonl."""

    extraction_id: str
    document_id: str
    extraction_method: str
    extractor_version: str | None
    library_version: str | None
    extraction_status: str  # "success" or "failed"
    failure_reason: str | None
    char_count: int | None
    page_count: int | None
    pages_with_text: int | None
    warnings: list[str]
    extracted_text_sha256: str | None  # hash of the extracted text, not the file
    extracted_path: str | None  # relative to the data directory
    extracted_at: str


# --- Extractors -------------------------------------------------------------


def _extract_txt(path: Path) -> ExtractorOutput:
    try:
        text = path.read_bytes().decode("utf-8-sig")  # strict; drops a BOM
    except UnicodeDecodeError as error:
        raise ExtractionFailed(f"not_valid_utf8: byte {error.start}") from error
    return ExtractorOutput(text=text)


def _pypdf_version() -> str:
    import pypdf

    return f"pypdf {pypdf.__version__}"


def _extract_pdf_with_pypdf(path: Path) -> ExtractorOutput:
    import pypdf

    with _captured_pypdf_warnings() as captured:
        try:
            reader = pypdf.PdfReader(path)
            if reader.is_encrypted:
                raise ExtractionFailed("encrypted_pdf", captured)
            pages = [page.extract_text() or "" for page in reader.pages]
        except ExtractionFailed:
            raise
        except Exception as error:  # pypdf raises many types on bad input
            reason = f"unreadable_pdf: {type(error).__name__}"
            raise ExtractionFailed(reason, captured) from error
    return ExtractorOutput(
        text="\f".join(pages),  # form feed marks page boundaries
        page_count=len(pages),
        pages_with_text=sum(1 for page in pages if page.strip()),
        warnings=captured,
    )


@contextmanager
def _captured_pypdf_warnings() -> Iterator[list[str]]:
    """Collect pypdf's log warnings and Python warnings instead of printing."""
    captured: list[str] = []
    handler = _ListHandler(captured)
    logger = logging.getLogger("pypdf")
    logger.addHandler(handler)
    old_propagate, logger.propagate = logger.propagate, False
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                yield captured
            finally:
                captured.extend(str(w.message) for w in caught)
    finally:
        logger.removeHandler(handler)
        logger.propagate = old_propagate


class _ListHandler(logging.Handler):
    def __init__(self, sink: list[str]) -> None:
        super().__init__(level=logging.WARNING)
        self.sink = sink

    def emit(self, record: logging.LogRecord) -> None:
        self.sink.append(record.getMessage())


EXTRACTORS: dict[str, Extractor] = {
    "txt_utf8": Extractor(
        "txt_utf8", "1", frozenset({".txt"}), lambda: None, _extract_txt
    ),
    "pypdf": Extractor(
        "pypdf", "1", frozenset({".pdf"}), _pypdf_version, _extract_pdf_with_pypdf
    ),
}
DEFAULT_METHOD = {".txt": "txt_utf8", ".pdf": "pypdf"}


# --- Stage ------------------------------------------------------------------


def extract_document(
    document_id: str, data_dir: Path, method: str | None = None
) -> ExtractionRecord:
    """Extract text from the preserved original identified by `document_id`.

    `method` selects a specific extractor; by default the file type's default
    method is used.
    """
    data_dir = Path(data_dir)
    raw_path = _find_raw_file(document_id, data_dir)
    if sha256_of_file(raw_path) != document_id:
        raise ExtractError(f"Preserved original does not match its id: {raw_path}")

    extension = raw_path.suffix.lower()
    if method is None:
        method = DEFAULT_METHOD.get(extension)
        if method is None:
            reason = f"unsupported_format: {extension or 'no extension'}"
            return _record(document_id, data_dir, None, failure=reason)
    extractor = EXTRACTORS.get(method)
    if extractor is None:
        raise ExtractError(f"Unknown extraction method: {method}")
    if extension not in extractor.extensions:
        raise ExtractError(f"Method {method} does not handle {extension} files")

    try:
        output = extractor.run(raw_path)
    except ExtractionFailed as failure:
        return _record(document_id, data_dir, extractor,
                       failure=failure.reason, messages=failure.warnings)

    relative = (
        Path("extracted") / document_id / f"{extractor.name}-v{extractor.version}.txt"
    )
    _write_text(data_dir / relative, output.text)
    return _record(document_id, data_dir, extractor, output=output, path=relative)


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


def _record(
    document_id: str,
    data_dir: Path,
    extractor: Extractor | None,
    *,
    output: ExtractorOutput | None = None,
    path: Path | None = None,
    failure: str | None = None,
    messages: list[str] | None = None,
) -> ExtractionRecord:
    text = output.text if output else None
    record = ExtractionRecord(
        extraction_id=f"ext_{uuid.uuid4().hex}",
        document_id=document_id,
        extraction_method=extractor.name if extractor else "none",
        extractor_version=extractor.version if extractor else None,
        library_version=extractor.library_version() if extractor else None,
        extraction_status="failed" if failure else "success",
        failure_reason=failure,
        char_count=None if text is None else len(text),
        page_count=output.page_count if output else None,
        pages_with_text=output.pages_with_text if output else None,
        warnings=output.warnings if output else (messages or []),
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
