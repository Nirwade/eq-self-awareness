-- Version 10: ongoing activities (spec 09 section 9a, task T-S2-12). Derived facts about what the person is working
-- on. The raw message is not stored here; a mention keeps only what was read from it and where it came from.
CREATE TABLE activities (
    activity_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    project TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('started', 'in_progress', 'nearly_done', 'completion_claimed',
                                           'completed', 'unknown')),
    stopped_at TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    forgotten_at INTEGER
);
CREATE TABLE activity_items (
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id TEXT NOT NULL REFERENCES activities (activity_id) ON DELETE RESTRICT,
    text TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('done', 'remaining')),
    updated_at INTEGER NOT NULL
);
CREATE TABLE activity_mentions (
    mention_id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id TEXT REFERENCES activities (activity_id) ON DELETE RESTRICT,  -- NULL while the person is asked
    reading TEXT NOT NULL,  -- JSON: what was read from the message
    status_after TEXT NOT NULL DEFAULT '',
    at INTEGER NOT NULL,
    turn_id TEXT,
    memory_id TEXT
);
CREATE INDEX activity_mentions_activity ON activity_mentions (activity_id, at);
CREATE TRIGGER activities_no_delete BEFORE DELETE ON activities
BEGIN SELECT RAISE(ABORT, 'activities are never deleted; their words are forgotten'); END;
CREATE TRIGGER activities_forgotten_stays BEFORE UPDATE ON activities
WHEN OLD.forgotten_at IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'a forgotten activity does not come back'); END;
CREATE TRIGGER activities_never_completed_by_insert BEFORE INSERT ON activities
WHEN NEW.status = 'completed'
BEGIN SELECT RAISE(ABORT, 'an activity is never created as completed'); END;
