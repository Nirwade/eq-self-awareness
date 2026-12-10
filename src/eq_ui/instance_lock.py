"""Only one chat app may use a data folder at a time.

Two apps on one folder would overwrite each other's safety state (the gate's own lock works inside one process only).
The operating system holds this lock for as long as the process lives and frees it when the process ends, however it
ends, so a crash never leaves the folder stuck. The lock file itself stays in the folder; it holds no data.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".eq-chat.lock"


class DataFolderInUse(RuntimeError):
    """Another running chat app holds this data folder."""


@contextmanager
def only_one_app(data_dir: Path) -> Iterator[None]:
    """Hold the data folder for the length of the `with` block, or raise `DataFolderInUse` at once."""
    folder = Path(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    handle = os.open(folder / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise DataFolderInUse(f"Another eq-chat is already using {folder}. Close it first, "
                                  "or start this one with a different --data-dir.") from None
        yield
    finally:
        os.close(handle)  # closing the file releases the lock
