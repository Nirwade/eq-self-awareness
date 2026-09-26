"""Command-line entry point: `uv run ai-data-worker <command> ...`."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from ai_data_worker.extract import ExtractError, extract_document
from ai_data_worker.ingest import UNKNOWN_LICENSE, IngestError, ingest_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-data-worker")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest", help="preserve one file and record it")
    ingest.add_argument("file", type=Path, help="path to the file to ingest")
    ingest.add_argument(
        "--license",
        default=UNKNOWN_LICENSE,
        help='license or usage basis, if known (default: "unknown")',
    )
    _add_data_dir(ingest)

    extract = commands.add_parser("extract", help="extract text from a preserved file")
    extract.add_argument("document_id", help="the document_id printed by ingest")
    extract.add_argument(
        "--method",
        default=None,
        help="extraction method to use (default: chosen by file type)",
    )
    _add_data_dir(extract)
    return parser


def _add_data_dir(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="where originals and the registry are kept (default: ./data)",
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "ingest":
            record = ingest_file(args.file, args.data_dir, license=args.license)
        else:
            record = extract_document(
                args.document_id, args.data_dir, method=args.method
            )
    except (IngestError, ExtractError) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(record), indent=2, sort_keys=True))
    print(f"data directory: {args.data_dir.resolve()}", file=sys.stderr)
    if getattr(record, "extraction_status", "success") == "failed":
        return 1
    return 0
