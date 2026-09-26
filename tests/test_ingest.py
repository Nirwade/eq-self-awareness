"""Tests for the ingest stage. All files here are synthetic and temporary."""

import hashlib
import json
import stat

import pytest

from ai_data_worker.ingest import IngestError, ingest_file


def _read_registry(data_dir):
    path = data_dir / "registry" / "sources.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_preserves_exact_bytes_under_content_hash(tmp_path):
    source = tmp_path / "Notes.TXT"
    source.write_bytes(b"hello data worker\n")
    expected = hashlib.sha256(b"hello data worker\n").hexdigest()

    record = ingest_file(source, tmp_path / "data")

    stored = tmp_path / "data" / "raw" / f"{expected}.txt"
    assert record.document_id == expected
    assert record.raw_sha256 == expected
    assert record.storage_path == f"raw/{expected}.txt"
    assert stored.read_bytes() == b"hello data worker\n"


def test_stored_copy_is_read_only(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")

    record = ingest_file(source, tmp_path / "data")

    mode = (tmp_path / "data" / record.storage_path).stat().st_mode
    assert not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)


def test_source_file_is_not_modified(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"original")
    before = source.stat()

    ingest_file(source, tmp_path / "data")

    after = source.stat()
    assert source.read_bytes() == b"original"
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_mode == before.st_mode


def test_registry_records_the_event_with_unknown_license(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")

    record = ingest_file(source, tmp_path / "data")

    [entry] = _read_registry(tmp_path / "data")
    assert entry["source_id"] == record.source_id
    assert entry["original_filename"] == "a.txt"
    assert entry["file_size_bytes"] == 7
    assert entry["license"] == "unknown"
    assert entry["already_stored"] is False
    assert entry["ingested_at"].endswith("Z")


def test_license_is_recorded_as_given(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")

    ingest_file(source, tmp_path / "data", license="CC-BY-4.0")

    [entry] = _read_registry(tmp_path / "data")
    assert entry["license"] == "CC-BY-4.0"


def test_same_bytes_are_stored_once_but_recorded_twice(tmp_path):
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first.write_bytes(b"same bytes")
    second.write_bytes(b"same bytes")

    r1 = ingest_file(first, tmp_path / "data")
    r2 = ingest_file(second, tmp_path / "data")

    assert r1.document_id == r2.document_id
    assert r1.source_id != r2.source_id
    assert r2.already_stored is True
    assert len(list((tmp_path / "data" / "raw").iterdir())) == 1
    entries = _read_registry(tmp_path / "data")
    assert [e["original_filename"] for e in entries] == ["one.txt", "two.txt"]


def test_missing_file_fails_and_records_nothing(tmp_path):
    with pytest.raises(IngestError):
        ingest_file(tmp_path / "does-not-exist.pdf", tmp_path / "data")

    assert not (tmp_path / "data" / "registry" / "sources.jsonl").exists()


def test_directory_is_rejected(tmp_path):
    with pytest.raises(IngestError):
        ingest_file(tmp_path, tmp_path / "data")


def test_altered_preserved_original_is_detected(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")
    record = ingest_file(source, tmp_path / "data")
    stored = tmp_path / "data" / record.storage_path
    stored.chmod(0o644)
    stored.write_bytes(b"tampered")

    with pytest.raises(IngestError):
        ingest_file(source, tmp_path / "data")

    assert len(_read_registry(tmp_path / "data")) == 1


def test_no_partial_files_left_behind(tmp_path):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")

    ingest_file(source, tmp_path / "data")

    leftovers = list((tmp_path / "data" / "raw").glob(".partial-*"))
    assert leftovers == []
