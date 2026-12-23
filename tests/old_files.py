"""Helper for tests that fake a database written by an older release: take away what newer migrations added."""

NEWER_TABLES = ("activity_checks", "activity_projects", "activity_mentions", "activity_items", "activities", "deletion_journal", "claim_history", "claim_evidence", "person_claims", "turns", "settings", "pinned_conversations")


def drop_newer_tables(db) -> None:
    """Dropping a table also drops its triggers and indexes. Children first, because of the foreign keys."""
    for table in NEWER_TABLES:
        db.execute(f"DROP TABLE {table}")
