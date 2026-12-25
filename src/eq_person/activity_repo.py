"""SQL for ongoing activities (tables from migration 0010). No rules live here."""

from __future__ import annotations

import sqlite3

LIVE = "forgotten_at IS NULL"


def insert_activity(db: sqlite3.Connection, activity_id: str, name: str, project: str, status: str,
                    stopped_at: str, now: int) -> None:
    db.execute("INSERT INTO activities (activity_id, name, project, status, stopped_at, created_at, updated_at) "
               "VALUES (?, ?, ?, ?, ?, ?, ?)", (activity_id, name, project, status, stopped_at, now, now))


def update_activity(db: sqlite3.Connection, activity_id: str, project: str, status: str, stopped_at: str,
                    now: int) -> None:
    db.execute("UPDATE activities SET project = ?, status = ?, stopped_at = ?, updated_at = ? WHERE activity_id = ?",
               (project, status, stopped_at, now, activity_id))


def get_activity(db: sqlite3.Connection, activity_id: str):
    return db.execute(f"SELECT activity_id, name, project, status, stopped_at, created_at, updated_at "
                      f"FROM activities WHERE activity_id = ? AND {LIVE}", (activity_id,)).fetchone()


def all_activities(db: sqlite3.Connection) -> list:
    return db.execute(f"SELECT activity_id, name, project, status, stopped_at, created_at, updated_at "
                      f"FROM activities WHERE {LIVE} ORDER BY updated_at DESC, activity_id").fetchall()


def items(db: sqlite3.Connection, activity_id: str) -> list:
    return db.execute("SELECT item_id, text, state FROM activity_items WHERE activity_id = ? ORDER BY item_id",
                      (activity_id,)).fetchall()


def add_item(db: sqlite3.Connection, activity_id: str, text: str, state: str, now: int) -> int:
    return db.execute("INSERT INTO activity_items (activity_id, text, state, updated_at) VALUES (?, ?, ?, ?)",
               (activity_id, text, state, now)).lastrowid


def set_item(db: sqlite3.Connection, item_id: int, state: str, now: int) -> None:
    db.execute("UPDATE activity_items SET state = ?, updated_at = ? WHERE item_id = ?", (state, now, item_id))


def add_mention(db: sqlite3.Connection, activity_id: str | None, reading: str, status_after: str, at: int,
                turn_id: str | None, memory_id: str | None) -> int:
    return db.execute("INSERT INTO activity_mentions (activity_id, reading, status_after, at, turn_id, memory_id) "
                      "VALUES (?, ?, ?, ?, ?, ?)", (activity_id, reading, status_after, at, turn_id, memory_id)).lastrowid


def pending_mention(db: sqlite3.Connection, mention_id: int):
    return db.execute("SELECT mention_id, reading, at, turn_id, memory_id FROM activity_mentions "
                      "WHERE mention_id = ? AND activity_id IS NULL AND reading <> ''", (mention_id,)).fetchone()


def attach_mention(db: sqlite3.Connection, mention_id: int, activity_id: str, status_after: str) -> None:
    db.execute("UPDATE activity_mentions SET activity_id = ?, status_after = ? WHERE mention_id = ?",
               (activity_id, status_after, mention_id))


def history(db: sqlite3.Connection, activity_id: str) -> list:
    return db.execute("SELECT mention_id, reading, status_after, at, turn_id, memory_id FROM activity_mentions "
                      "WHERE activity_id = ? ORDER BY at, mention_id", (activity_id,)).fetchall()
