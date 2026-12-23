"""SQL for project links and evidence checks (tables from migration 0011). No rules live here."""

from __future__ import annotations

import sqlite3


def set_link(db: sqlite3.Connection, activity_id: str, folder: str, github: str, rule: str, now: int) -> None:
    db.execute("INSERT INTO activity_projects (activity_id, folder, github, rule, linked_at) VALUES (?, ?, ?, ?, ?) "
               "ON CONFLICT(activity_id) DO UPDATE SET folder = excluded.folder, github = excluded.github, "
               "rule = excluded.rule, linked_at = excluded.linked_at", (activity_id, folder, github, rule, now))


def get_link(db: sqlite3.Connection, activity_id: str):
    return db.execute("SELECT folder, github, rule, linked_at FROM activity_projects "
                      "WHERE activity_id = ? AND folder <> ''", (activity_id,)).fetchone()


def clear_link(db: sqlite3.Connection, activity_id: str) -> None:
    db.execute("UPDATE activity_projects SET folder = '', github = '', rule = '' WHERE activity_id = ?", (activity_id,))


def add_check(db: sqlite3.Connection, activity_id: str, at: int, verdict: str, findings: str) -> int:
    return db.execute("INSERT INTO activity_checks (activity_id, at, verdict, findings) VALUES (?, ?, ?, ?)",
                      (activity_id, at, verdict, findings)).lastrowid


def latest_check(db: sqlite3.Connection, activity_id: str):
    return db.execute("SELECT check_id, at, verdict, findings FROM activity_checks WHERE activity_id = ? "
                      "ORDER BY check_id DESC LIMIT 1", (activity_id,)).fetchone()


def last_mention_id(db: sqlite3.Connection, activity_id: str) -> int:
    return db.execute("SELECT COALESCE(MAX(mention_id), 0) FROM activity_mentions WHERE activity_id = ?",
                      (activity_id,)).fetchone()[0]


def set_status(db: sqlite3.Connection, activity_id: str, status: str) -> None:
    """Change the status only: when the person last spoke about the activity stays as it was."""
    db.execute("UPDATE activities SET status = ? WHERE activity_id = ?", (status, activity_id))


def basis(db: sqlite3.Connection, activity_id: str) -> str:
    row = db.execute("SELECT verdict FROM activity_checks WHERE activity_id = ? AND verdict IN "
                     "('verified', 'confirmed') ORDER BY check_id DESC LIMIT 1", (activity_id,)).fetchone()
    return row[0] if row else ""
