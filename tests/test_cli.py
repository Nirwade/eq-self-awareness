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
