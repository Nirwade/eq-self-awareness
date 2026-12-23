-- Version 11: project progress evidence (spec 09 section 9a, task T-S2-13). Which folder the person linked to an
-- activity, what "done" means there, and what each check found. Findings are codes and counts, never project text.
CREATE TABLE activity_projects (
    activity_id TEXT PRIMARY KEY REFERENCES activities (activity_id) ON DELETE RESTRICT,
    folder TEXT NOT NULL,  -- '' once unlinked or forgotten
    github TEXT NOT NULL DEFAULT '',  -- owner/repository, or ''
    rule TEXT NOT NULL,  -- JSON: the person's done-list
    linked_at INTEGER NOT NULL
);
CREATE TABLE activity_checks (
    check_id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE RESTRICT,
    at INTEGER NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('verified', 'gap', 'not_claimed', 'confirmed')),
    findings TEXT NOT NULL  -- JSON list of [code, state, count]
);
CREATE INDEX activity_checks_activity ON activity_checks (activity_id, check_id);
CREATE TRIGGER activities_completed_needs_basis BEFORE UPDATE OF status ON activities
WHEN NEW.status = 'completed' AND OLD.status <> 'completed' AND (
    OLD.status <> 'completion_claimed' OR NOT EXISTS (
        SELECT 1 FROM activity_checks c WHERE c.activity_id = NEW.activity_id AND c.verdict IN ('verified', 'confirmed')
        AND c.at >= OLD.updated_at
        AND c.check_id = (SELECT MAX(check_id) FROM activity_checks WHERE activity_id = NEW.activity_id)))
BEGIN SELECT RAISE(ABORT, 'completed needs a claim and either verified evidence or the person''s confirmation, both newer than the claim'); END;
