-- Version 7: the turn log, settings and pinned conversations (file 08 section 6, D-076, task T-S2-04).
-- One database file per memory area (D-093), so these tables carry no namespace column.
-- A turn row is never deleted. When its text goes (erased by the person, or expired by the retention
-- setting) the text is emptied and the row stays, so ids, roles, times and ordering still hold.

CREATE TABLE turns (
    turn_id TEXT PRIMARY KEY,
    conv_id TEXT NOT NULL CHECK (conv_id <> ''),
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    text TEXT NOT NULL,
    at INTEGER NOT NULL CHECK (at >= 0),
    day TEXT NOT NULL,
    retention TEXT NOT NULL DEFAULT 'keep' CHECK (retention IN ('keep', 'redacted', 'erased', 'expired')),
    erased_at INTEGER,
    erased_reason TEXT CHECK (erased_reason IN ('user', 'retention', 'conversation_deleted')),
    CHECK (retention IN ('keep', 'redacted') OR (text = '' AND erased_at IS NOT NULL AND erased_reason IS NOT NULL)),
    CHECK (retention NOT IN ('keep', 'redacted') OR (erased_at IS NULL AND erased_reason IS NULL)),
    CHECK (retention <> 'expired' OR erased_reason = 'retention'),
    CHECK (retention <> 'erased' OR erased_reason IN ('user', 'conversation_deleted'))
);
CREATE INDEX turns_conversation ON turns (conv_id, at);
CREATE INDEX turns_age ON turns (at);

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE pinned_conversations (
    conv_id TEXT PRIMARY KEY CHECK (conv_id <> ''),
    pinned_at INTEGER NOT NULL
);

-- The retention setting is validated by the database too: a whole number of days, 7 to 365.
CREATE TRIGGER settings_retention_range_insert BEFORE INSERT ON settings
WHEN NEW.key = 'conversation_text_retention_days'
  AND (NEW.value = '' OR NEW.value GLOB '*[^0-9]*' OR LENGTH(NEW.value) > 3 OR CAST(NEW.value AS INTEGER) NOT BETWEEN 7 AND 365)
BEGIN SELECT RAISE(ABORT, 'retention must be a whole number of days from 7 to 365'); END;

CREATE TRIGGER settings_retention_range_update BEFORE UPDATE ON settings
WHEN NEW.key = 'conversation_text_retention_days'
  AND (NEW.value = '' OR NEW.value GLOB '*[^0-9]*' OR LENGTH(NEW.value) > 3 OR CAST(NEW.value AS INTEGER) NOT BETWEEN 7 AND 365)
BEGIN SELECT RAISE(ABORT, 'retention must be a whole number of days from 7 to 365'); END;

-- Who and when never change; erased text never comes back; rows are never deleted or replaced.
CREATE TRIGGER turns_identity_fixed BEFORE UPDATE ON turns
WHEN NEW.turn_id <> OLD.turn_id OR NEW.conv_id <> OLD.conv_id OR NEW.role <> OLD.role
  OR NEW.at <> OLD.at OR NEW.day <> OLD.day
BEGIN SELECT RAISE(ABORT, 'a turn keeps its id, conversation, role and time'); END;

CREATE TRIGGER turns_erased_stays BEFORE UPDATE ON turns
WHEN OLD.retention IN ('erased', 'expired')
BEGIN SELECT RAISE(ABORT, 'erased turn text does not come back'); END;

CREATE TRIGGER turns_no_delete BEFORE DELETE ON turns
BEGIN SELECT RAISE(ABORT, 'turns are never deleted; their text is erased'); END;

-- Also covers INSERT OR REPLACE from a connection without recursive triggers.
CREATE TRIGGER turns_no_overwrite BEFORE INSERT ON turns
WHEN EXISTS (SELECT 1 FROM turns WHERE turn_id = NEW.turn_id)
BEGIN SELECT RAISE(ABORT, 'a turn is never overwritten'); END;
