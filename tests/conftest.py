"""Keeps tests away from this computer's own files."""

import pytest

from eq_memory import delete

_REAL_OUTSIDE_LOCATIONS = delete.outside_locations


@pytest.fixture(autouse=True)
def _no_outside_locations(monkeypatch):
    """A deletion's sweep would otherwise read the real diagnostics file and model server logs."""
    monkeypatch.setattr(delete, "outside_locations", list)


@pytest.fixture
def real_outside_locations():
    return _REAL_OUTSIDE_LOCATIONS
