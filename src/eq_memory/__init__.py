"""eq_memory: the memory system of eq-self-awareness (separate from ai_data_worker, D-058)."""

from __future__ import annotations

from pathlib import Path

from eq_memory.model import Namespace
from eq_memory.service import MemoryService
from eq_memory.sqlite_store import SqliteMemoryStore


def open_memory(base_dir: Path, namespace: Namespace) -> MemoryService:
    """Open (or create) the memory for one namespace, backed by SQLite."""
    return MemoryService(SqliteMemoryStore.open(base_dir, namespace))
