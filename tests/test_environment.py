"""Phase 1 smoke test: proves the project environment is wired correctly.

It does not test any pipeline behavior. It only checks that the project
runs on the pinned Python version and that the package can be imported
from the project's own environment.
"""

import sys


def test_runs_on_python_3_12() -> None:
    assert sys.version_info[:2] == (3, 12)


def test_package_is_importable() -> None:
    import ai_data_worker

    assert ai_data_worker.__name__ == "ai_data_worker"
