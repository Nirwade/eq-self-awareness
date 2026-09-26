"""Command-line entry point: `uv run ai-data-worker ingest <file>`."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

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
    ingest.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="where originals and the registry are kept (default: ./data)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "ingest":
        try:
            record = ingest_file(args.file, args.data_dir, license=args.license)
        except IngestError as error:
            print(f"ingest failed: {error}", file=sys.stderr)
            return 1
        print(json.dumps(asdict(record), indent=2, sort_keys=True))
        print(f"stored under: {args.data_dir.resolve()}", file=sys.stderr)
    return 0
