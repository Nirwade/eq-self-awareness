-- Version 5: rules the database itself enforces (file 08 sections 1 and 2, task T-S2-02).
-- Rows that point at a memory that does not exist are moved to quarantine_<table> for review, never dropped.
-- audit_log.memory_id stays free text on purpose: audit rows must outlive deletion.

-- memory_versions
CREATE TABLE IF NOT EXISTS quarantine_memory_versions AS SELECT * FROM memory_versions WHERE 0;
INSERT INTO quarantine_memory_versions SELECT * FROM memory_versions
    WHERE memory_id NOT IN (SELECT memory_id FROM memories);
CREATE TABLE memory_versions_new (
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    version INTEGER NOT NULL,
    content TEXT NOT NULL,
    changed_at INTEGER NOT NULL,
    changed_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (memory_id, version)
);
INSERT INTO memory_versions_new SELECT * FROM memory_versions
    WHERE memory_id IN (SELECT memory_id FROM memories);
DROP TABLE memory_versions;
ALTER TABLE memory_versions_new RENAME TO memory_versions;

-- memory_uses
CREATE TABLE IF NOT EXISTS quarantine_memory_uses AS SELECT * FROM memory_uses WHERE 0;
INSERT INTO quarantine_memory_uses SELECT * FROM memory_uses
    WHERE memory_id NOT IN (SELECT memory_id FROM memories);
CREATE TABLE memory_uses_new (
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    used_at INTEGER NOT NULL,
    how TEXT NOT NULL
);
INSERT INTO memory_uses_new SELECT * FROM memory_uses WHERE memory_id IN (SELECT memory_id FROM memories);
DROP TABLE memory_uses;
ALTER TABLE memory_uses_new RENAME TO memory_uses;
CREATE INDEX memory_uses_id ON memory_uses (memory_id, used_at);

-- evidence_links: both ends are memories
CREATE TABLE IF NOT EXISTS quarantine_evidence_links AS SELECT * FROM evidence_links WHERE 0;
INSERT INTO quarantine_evidence_links SELECT * FROM evidence_links
    WHERE belief_id NOT IN (SELECT memory_id FROM memories)
       OR evidence_id NOT IN (SELECT memory_id FROM memories);
CREATE TABLE evidence_links_new (
    belief_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    evidence_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    role TEXT NOT NULL,
    evidence_kind TEXT NOT NULL,
    strength TEXT NOT NULL,
    active INTEGER NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (belief_id, evidence_id)
);
INSERT INTO evidence_links_new SELECT * FROM evidence_links
    WHERE belief_id IN (SELECT memory_id FROM memories)
      AND evidence_id IN (SELECT memory_id FROM memories);
DROP TABLE evidence_links;
ALTER TABLE evidence_links_new RENAME TO evidence_links;
CREATE INDEX evidence_by_evidence ON evidence_links (evidence_id);

-- label_history
CREATE TABLE IF NOT EXISTS quarantine_label_history AS SELECT * FROM label_history WHERE 0;
INSERT INTO quarantine_label_history SELECT * FROM label_history
    WHERE memory_id NOT IN (SELECT memory_id FROM memories);
CREATE TABLE label_history_new (
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    label TEXT,
    at INTEGER NOT NULL,
    by TEXT NOT NULL
);
INSERT INTO label_history_new SELECT * FROM label_history WHERE memory_id IN (SELECT memory_id FROM memories);
DROP TABLE label_history;
ALTER TABLE label_history_new RENAME TO label_history;

-- idempotency
CREATE TABLE IF NOT EXISTS quarantine_idempotency AS SELECT * FROM idempotency WHERE 0;
INSERT INTO quarantine_idempotency SELECT * FROM idempotency
    WHERE memory_id NOT IN (SELECT memory_id FROM memories);
CREATE TABLE idempotency_new (
    key TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    fingerprint TEXT NOT NULL,
    at INTEGER NOT NULL
);
INSERT INTO idempotency_new SELECT * FROM idempotency WHERE memory_id IN (SELECT memory_id FROM memories);
DROP TABLE idempotency;
ALTER TABLE idempotency_new RENAME TO idempotency;
CREATE INDEX idempotency_memory ON idempotency (memory_id);

-- embeddings
CREATE TABLE IF NOT EXISTS quarantine_embeddings AS SELECT * FROM embeddings WHERE 0;
INSERT INTO quarantine_embeddings SELECT * FROM embeddings
    WHERE slot_id NOT IN (SELECT slot_id FROM memories);
CREATE TABLE embeddings_new (
    slot_id INTEGER PRIMARY KEY REFERENCES memories (slot_id) ON DELETE RESTRICT,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL
);
INSERT INTO embeddings_new SELECT * FROM embeddings WHERE slot_id IN (SELECT slot_id FROM memories);
DROP TABLE embeddings;
ALTER TABLE embeddings_new RENAME TO embeddings;

-- One file holds one namespace, and a memory is tombstoned, never removed.
CREATE TRIGGER IF NOT EXISTS memories_namespace_insert BEFORE INSERT ON memories
WHEN NEW.namespace IS NOT (SELECT value FROM meta WHERE key = 'namespace')
BEGIN SELECT RAISE(ABORT, 'memory belongs to another namespace'); END;

CREATE TRIGGER IF NOT EXISTS memories_namespace_update BEFORE UPDATE OF namespace ON memories
WHEN NEW.namespace IS NOT (SELECT value FROM meta WHERE key = 'namespace')
BEGIN SELECT RAISE(ABORT, 'memory belongs to another namespace'); END;

CREATE TRIGGER IF NOT EXISTS meta_namespace_fixed BEFORE UPDATE ON meta
WHEN (OLD.key = 'namespace' AND (NEW.key IS NOT OLD.key OR NEW.value IS NOT OLD.value))
  OR (OLD.key IS NOT 'namespace' AND NEW.key = 'namespace')
BEGIN SELECT RAISE(ABORT, 'the namespace of a database cannot change'); END;

CREATE TRIGGER IF NOT EXISTS meta_namespace_once BEFORE INSERT ON meta
WHEN NEW.key = 'namespace' AND EXISTS (SELECT 1 FROM meta WHERE key = 'namespace')
BEGIN SELECT RAISE(ABORT, 'the namespace of a database cannot change'); END;

CREATE TRIGGER IF NOT EXISTS meta_namespace_kept BEFORE DELETE ON meta
WHEN OLD.key = 'namespace'
BEGIN SELECT RAISE(ABORT, 'the namespace of a database cannot change'); END;

CREATE TRIGGER IF NOT EXISTS memories_no_overwrite BEFORE INSERT ON memories
WHEN EXISTS (SELECT 1 FROM memories WHERE slot_id = NEW.slot_id OR memory_id = NEW.memory_id)
BEGIN SELECT RAISE(ABORT, 'memories are tombstoned, never deleted or replaced'); END;

CREATE TRIGGER IF NOT EXISTS memories_no_delete BEFORE DELETE ON memories
BEGIN SELECT RAISE(ABORT, 'memories are tombstoned, never deleted'); END;

-- Fails the whole upgrade if a row already breaks the namespace rule.
UPDATE memories SET namespace = namespace;
