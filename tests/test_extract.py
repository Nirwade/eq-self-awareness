"""Tests for the extract stage. All files here are synthetic and temporary."""

import hashlib
import json

import pytest

from ai_data_worker.extract import ExtractError, extract_document
from ai_data_worker.ingest import ingest_file, sha256_of_file


def _ingest(tmp_path, name, content):
    source = tmp_path / name
    source.write_bytes(content)
    return ingest_file(source, tmp_path / "data")


def _registry(tmp_path):
    path = tmp_path / "data" / "registry" / "extractions.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_utf8_text_is_extracted_exactly(tmp_path):
    doc = _ingest(tmp_path, "a.txt", "Café notes\nline two\n".encode())

    record = extract_document(doc.document_id, tmp_path / "data")

    extracted = tmp_path / "data" / record.extracted_path
    assert record.extraction_status == "success"
    assert record.failure_reason is None
    assert extracted.read_text(encoding="utf-8") == "Café notes\nline two\n"
    assert record.char_count == len("Café notes\nline two\n")
    expected = hashlib.sha256("Café notes\nline two\n".encode()).hexdigest()
    assert record.extracted_text_sha256 == expected


def test_byte_order_mark_is_dropped(tmp_path):
    doc = _ingest(tmp_path, "bom.txt", b"\xef\xbb\xbfhello")

    record = extract_document(doc.document_id, tmp_path / "data")

    assert (tmp_path / "data" / record.extracted_path).read_text() == "hello"


def test_invalid_utf8_is_recorded_as_failed(tmp_path):
    doc = _ingest(tmp_path, "bad.txt", b"ok \xff\xfe not utf8")

    record = extract_document(doc.document_id, tmp_path / "data")

    assert record.extraction_status == "failed"
    assert record.failure_reason.startswith("not_valid_utf8")
    assert record.extracted_path is None
    assert not (tmp_path / "data" / "extracted").exists()
    assert _registry(tmp_path)[0]["extraction_status"] == "failed"


def test_unsupported_format_is_recorded_as_failed(tmp_path):
    doc = _ingest(tmp_path, "paper.pdf", b"%PDF-1.7 fake")

    record = extract_document(doc.document_id, tmp_path / "data")

    assert record.extraction_status == "failed"
    assert record.failure_reason == "unsupported_format: .pdf"


def test_empty_file_extracts_to_empty_text(tmp_path):
    doc = _ingest(tmp_path, "empty.txt", b"")

    record = extract_document(doc.document_id, tmp_path / "data")

    assert record.extraction_status == "success"
    assert record.char_count == 0


def test_unknown_document_raises_and_records_nothing(tmp_path):
    (tmp_path / "data" / "raw").mkdir(parents=True)

    with pytest.raises(ExtractError):
        extract_document("0" * 64, tmp_path / "data")

    assert not (tmp_path / "data" / "registry" / "extractions.jsonl").exists()


def test_altered_original_is_refused(tmp_path):
    doc = _ingest(tmp_path, "a.txt", b"content")
    raw = tmp_path / "data" / doc.storage_path
    raw.chmod(0o644)
    raw.write_bytes(b"changed")

    with pytest.raises(ExtractError):
        extract_document(doc.document_id, tmp_path / "data")


def test_preserved_original_is_untouched(tmp_path):
    doc = _ingest(tmp_path, "a.txt", b"content")
    raw = tmp_path / "data" / doc.storage_path
    before = raw.stat()

    extract_document(doc.document_id, tmp_path / "data")

    assert sha256_of_file(raw) == doc.document_id
    assert raw.stat().st_mode == before.st_mode
    assert raw.stat().st_mtime_ns == before.st_mtime_ns


def test_each_attempt_is_recorded(tmp_path):
    doc = _ingest(tmp_path, "a.txt", b"content")

    first = extract_document(doc.document_id, tmp_path / "data")
    second = extract_document(doc.document_id, tmp_path / "data")

    assert first.extraction_id != second.extraction_id
    assert first.extracted_text_sha256 == second.extracted_text_sha256
    assert len(_registry(tmp_path)) == 2
