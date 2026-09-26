"""ai_data_worker: the document-processing component of eq-self-awareness."""

import sys

from ai_data_worker.cli import main as _cli_main


def main() -> None:
    sys.exit(_cli_main())
