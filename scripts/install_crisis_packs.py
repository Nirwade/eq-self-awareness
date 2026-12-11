"""Install the signed country packs that ship with EQ into a chat data folder (T-S1-15).

    uv run python scripts/install_crisis_packs.py

Safe to run again: a pack that is already installed is left alone. A pack whose signature does not match is refused,
and so is a changed pack whose version number is not higher than the installed one.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

from eq_core.clock import SystemClock
from eq_safety.resources import CrisisRegistry, PackError, SignatureError, load_pack
from eq_safety.resources.present import REGISTRY_FILE
from eq_ui.server import DEFAULT_DATA_DIR

PACKS = Path(__file__).resolve().parent.parent / "src" / "eq_safety" / "resources" / "packs"


def is_installed(registry: CrisisRegistry, path: Path) -> bool:
    """Whether the installed pack for this country is exactly this file."""
    with registry.transaction() as db:
        row = db.execute("SELECT content_hash FROM crisis_packs WHERE country_code = ?", (path.stem,)).fetchone()
    return row is not None and row["content_hash"] == hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="the chat data folder")
    parser.add_argument("--packs", type=Path, default=PACKS, help="the folder with the signed packs")
    args = parser.parse_args(argv)
    clock = SystemClock()
    registry = CrisisRegistry(args.data_dir / REGISTRY_FILE, clock=clock)
    failed = False
    try:
        for path in sorted(args.packs.glob("*.yaml")):
            try:
                installed = load_pack(registry, path, now_ms=clock.now_ms())
                print(f"installed {path.stem}: {installed.resources} entries")
            except PackError as error:
                if "is not newer than" in str(error) and is_installed(registry, path):
                    print(f"already installed: {path.stem}")
                else:
                    print(f"NOT UPDATED {path.stem}: {error}", file=sys.stderr)
                    failed = True
            except SignatureError as error:
                print(f"REFUSED {path.stem}: {error}", file=sys.stderr)
                failed = True
    finally:
        registry.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
