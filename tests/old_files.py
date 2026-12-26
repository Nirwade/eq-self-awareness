"""Helper for tests that fake a database written by an older release: take away what newer migrations added."""

from eq_memory import lineage

NEWER_TABLES = ("claim_pattern_questions", "claim_candidate_evidence", "claim_candidates", "lineage_links", "lineage_unknown", "activity_checks", "activity_projects", "activity_mentions", "activity_items", "activities", "deletion_journal", "claim_history", "claim_evidence", "person_claims", "turns", "settings", "pinned_conversations")


def write_no_lineage(patch) -> None:
    """While today's code builds a database with only older migrations: that release kept no lineage."""
    patch.setattr(lineage, "record", lambda *a, **k: None)
    patch.setattr(lineage, "mark_unknown", lambda *a, **k: None)


def drop_newer_tables(db) -> None:
    """Dropping a table also drops its triggers and indexes. Children first, because of the foreign keys."""
    db.execute("DROP VIEW lineage")
    for table in NEWER_TABLES:
        db.execute(f"DROP TABLE {table}")
