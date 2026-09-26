"""Tests for the command-line entry point. Synthetic, temporary files only."""

import json

from ai_data_worker.cli import main


def test_ingest_command_prints_record_and_returns_zero(tmp_path, capsys):
    source = tmp_path / "doc.txt"
    source.write_bytes(b"cli test")

    exit_code = main(["ingest", str(source), "--data-dir", str(tmp_path / "data")])

    record = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert record["original_filename"] == "doc.txt"
    assert record["license"] == "unknown"
    assert (tmp_path / "data" / record["storage_path"]).exists()


def test_ingest_command_passes_license(tmp_path, capsys):
    source = tmp_path / "doc.txt"
    source.write_bytes(b"cli test")

    main(["ingest", str(source), "--data-dir", str(tmp_path / "data"),
          "--license", "own-work"])

    assert json.loads(capsys.readouterr().out)["license"] == "own-work"


def test_ingest_command_reports_missing_file(tmp_path, capsys):
    exit_code = main(["ingest", str(tmp_path / "nope.pdf"),
                      "--data-dir", str(tmp_path / "data")])

    assert exit_code == 1
    assert "ingest failed" in capsys.readouterr().err


def test_extract_command_prints_record_and_returns_zero(tmp_path, capsys):
    source = tmp_path / "doc.txt"
    source.write_bytes(b"cli extract")
    main(["ingest", str(source), "--data-dir", str(tmp_path / "data")])
    document_id = json.loads(capsys.readouterr().out)["document_id"]

    exit_code = main(["extract", document_id, "--data-dir", str(tmp_path / "data")])

    record = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert record["extraction_status"] == "success"


def test_extract_command_reports_unknown_document(tmp_path, capsys):
    (tmp_path / "data" / "raw").mkdir(parents=True)

    exit_code = main(["extract", "0" * 64, "--data-dir", str(tmp_path / "data")])

    assert exit_code == 1
    assert "extract failed" in capsys.readouterr().err


def test_extract_command_accepts_method(tmp_path, capsys):
    source = tmp_path / "doc.txt"
    source.write_bytes(b"cli method")
    main(["ingest", str(source), "--data-dir", str(tmp_path / "data")])
    document_id = json.loads(capsys.readouterr().out)["document_id"]

    exit_code = main(["extract", document_id, "--method", "txt_utf8",
                      "--data-dir", str(tmp_path / "data")])

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["extraction_method"] == "txt_utf8"


def test_extract_command_rejects_wrong_method(tmp_path, capsys):
    source = tmp_path / "doc.txt"
    source.write_bytes(b"cli method")
    main(["ingest", str(source), "--data-dir", str(tmp_path / "data")])
    document_id = json.loads(capsys.readouterr().out)["document_id"]

    exit_code = main(["extract", document_id, "--method", "pypdf",
                      "--data-dir", str(tmp_path / "data")])

    assert exit_code == 1
    assert "does not handle" in capsys.readouterr().err
