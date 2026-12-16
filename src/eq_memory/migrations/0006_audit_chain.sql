-- Version 6: the audit log is append-only and hash chained (file 08 section 5, task T-S2-03).
-- edge_events does not exist yet; the task that creates it must add the same triggers.

ALTER TABLE audit_log ADD COLUMN prev_hash TEXT;
ALTER TABLE audit_log ADD COLUMN row_hash TEXT;

-- Chain the rows that are already there, oldest first.
WITH RECURSIVE
ordered AS MATERIALIZED (
    SELECT ROW_NUMBER() OVER (ORDER BY audit_id) AS n, audit_id, memory_id, action, actor, reason, at FROM audit_log
),
chain (n, audit_id, prev, hash) AS (
    SELECT n, audit_id, '', audit_hash('', audit_id, memory_id, action, actor, reason, at) FROM ordered WHERE n = 1
    UNION ALL
    SELECT o.n, o.audit_id, c.hash, audit_hash(c.hash, o.audit_id, o.memory_id, o.action, o.actor, o.reason, o.at)
    FROM chain AS c JOIN ordered AS o ON o.n = c.n + 1
)
UPDATE audit_log SET prev_hash = chain.prev, row_hash = chain.hash FROM chain WHERE audit_log.audit_id = chain.audit_id;

CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;

-- Also refuses REPLACE from a connection without recursive triggers, and rows outside the chain.
CREATE TRIGGER IF NOT EXISTS audit_append_only BEFORE INSERT ON audit_log
WHEN NEW.row_hash IS NULL OR NEW.prev_hash IS NULL
  OR NEW.audit_id <= (SELECT IFNULL(MAX(audit_id), 0) FROM audit_log)
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
