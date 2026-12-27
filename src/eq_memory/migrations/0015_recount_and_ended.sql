-- Version 15: ended facts, recounting without erased support, and the history of support links
-- (design 27 sections 6, 8 and 8a, D-106, task T-S2-16). Ids, codes and times only.
-- foreign-keys: off
-- may-change-rows: claim_history
--
-- The two claim tables are rebuilt to allow the state "ended". Foreign keys are off for this one upgrade, so the
-- tables that point at claims keep their rows; every reference is checked again before the upgrade is saved.

DROP VIEW lineage;

CREATE TABLE person_claims_new (
    claim_id TEXT PRIMARY KEY,
    key TEXT NOT NULL CHECK (key <> ''),
    value TEXT NOT NULL CHECK (value <> ''),
    context TEXT NOT NULL DEFAULT '',
    transient INTEGER NOT NULL DEFAULT 0 CHECK (transient IN (0, 1)),  -- a passing state: expires after 48 hours
    exclusive INTEGER NOT NULL DEFAULT 0 CHECK (exclusive IN (0, 1)),  -- a one-value slot (employer): one active claim
    layer TEXT NOT NULL CHECK (layer IN ('current', 'evolving', 'stable')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'ended', 'superseded', 'expired', 'retracted')),
    alpha REAL NOT NULL CHECK (alpha > 0),
    beta REAL NOT NULL CHECK (beta > 0),
    user_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (user_confirmed IN (0, 1)),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    expires_at INTEGER,
    replaced_by TEXT REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    forgotten_at INTEGER,
    ends_at INTEGER CHECK (ends_at >= 0),  -- when it stops, or stopped, being true
    -- the AI alone cannot make a claim stable
    CHECK (layer <> 'stable' OR user_confirmed = 1),
    -- only a transient state has a timer (48 hours unless supported again); lasting facts stay until changed or removed
    CHECK ((transient = 1) = (expires_at IS NOT NULL)),
    -- a passing state is never promoted to a lasting layer
    CHECK (transient = 0 OR layer = 'current'),
    CHECK (status <> 'ended' OR ends_at IS NOT NULL)
);
INSERT INTO person_claims_new (claim_id, key, value, context, transient, exclusive, layer, status, alpha, beta,
    user_confirmed, created_at, updated_at, expires_at, replaced_by, forgotten_at)
SELECT claim_id, key, value, context, transient, exclusive, layer, status, alpha, beta,
    user_confirmed, created_at, updated_at, expires_at, replaced_by, forgotten_at FROM person_claims;
DROP TABLE person_claims;
ALTER TABLE person_claims_new RENAME TO person_claims;

CREATE UNIQUE INDEX person_claims_one_active ON person_claims (key, value, context) WHERE status = 'active';
CREATE UNIQUE INDEX person_claims_one_active_slot ON person_claims (key, context) WHERE status = 'active' AND exclusive = 1;
CREATE INDEX person_claims_key ON person_claims (key, status);
CREATE TRIGGER person_claims_no_delete BEFORE DELETE ON person_claims
BEGIN SELECT RAISE(ABORT, 'claims are never deleted'); END;
CREATE TRIGGER person_claims_confirmation_stays BEFORE UPDATE ON person_claims
WHEN OLD.user_confirmed = 1 AND NEW.user_confirmed = 0
BEGIN SELECT RAISE(ABORT, 'a confirmation is not taken back; retract the claim instead'); END;
CREATE TRIGGER person_claims_no_overwrite BEFORE INSERT ON person_claims
WHEN EXISTS (SELECT 1 FROM person_claims WHERE claim_id = NEW.claim_id)
BEGIN SELECT RAISE(ABORT, 'a claim is never overwritten'); END;
CREATE TRIGGER person_claims_identity_fixed BEFORE UPDATE ON person_claims
WHEN NEW.claim_id <> OLD.claim_id OR NEW.created_at <> OLD.created_at
  OR NEW.transient <> OLD.transient OR NEW.exclusive <> OLD.exclusive
  OR ((NEW.key <> OLD.key OR NEW.value <> OLD.value OR NEW.context <> OLD.context)
      AND NOT (OLD.forgotten_at IS NULL AND NEW.forgotten_at IS NOT NULL))
BEGIN SELECT RAISE(ABORT, 'a claim keeps its id, key, value, context and creation time'); END;
CREATE TRIGGER person_claims_closed_stays BEFORE UPDATE ON person_claims
WHEN OLD.status <> 'active'
  AND NOT (OLD.forgotten_at IS NULL AND NEW.forgotten_at IS NOT NULL AND NEW.status = OLD.status
           AND NEW.layer = OLD.layer AND NEW.alpha = OLD.alpha AND NEW.beta = OLD.beta
           AND NEW.updated_at = OLD.updated_at AND NEW.replaced_by IS OLD.replaced_by
           AND NEW.expires_at IS OLD.expires_at AND NEW.ends_at IS OLD.ends_at
           AND NEW.user_confirmed = OLD.user_confirmed)
BEGIN SELECT RAISE(ABORT, 'a closed claim does not change'); END;
CREATE TRIGGER person_claims_forgotten_is_blank BEFORE UPDATE ON person_claims
WHEN NEW.forgotten_at IS NOT NULL
  AND (NEW.key <> 'forgotten' OR NEW.value <> 'forgotten' OR NEW.context <> '' OR NEW.status = 'active')
BEGIN SELECT RAISE(ABORT, 'a forgotten claim holds no words and is closed'); END;
CREATE TRIGGER person_claims_forgotten_stays BEFORE UPDATE ON person_claims
WHEN OLD.forgotten_at IS NOT NULL AND NEW.forgotten_at IS NOT OLD.forgotten_at
BEGIN SELECT RAISE(ABORT, 'a forgotten claim stays forgotten'); END;

CREATE TABLE claim_history_new (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    event TEXT NOT NULL CHECK (event IN ('created', 'support', 'contradict', 'promoted', 'confirmed', 'demoted',
                                         'expired', 'retracted', 'superseded', 'ended')),
    at INTEGER NOT NULL,
    layer TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    replaced_by TEXT REFERENCES person_claims (claim_id) ON DELETE RESTRICT
);
INSERT INTO claim_history_new SELECT history_id, claim_id, event, at, layer, alpha, beta, replaced_by FROM claim_history;
DROP TABLE claim_history;
ALTER TABLE claim_history_new RENAME TO claim_history;
CREATE INDEX claim_history_claim ON claim_history (claim_id, history_id);
CREATE TRIGGER claim_history_no_update BEFORE UPDATE ON claim_history
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;
CREATE TRIGGER claim_history_no_delete BEFORE DELETE ON claim_history
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;
CREATE TRIGGER claim_history_no_overwrite BEFORE INSERT ON claim_history
WHEN NEW.history_id IS NOT NULL AND EXISTS (SELECT 1 FROM claim_history WHERE history_id = NEW.history_id)
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;

-- Claim evidence cannot be edited, so support whose source was erased is listed here and skipped when counting.
CREATE TABLE no_longer_counts (
    evidence_id INTEGER PRIMARY KEY REFERENCES claim_evidence (evidence_id) ON DELETE RESTRICT,
    reason TEXT NOT NULL CHECK (reason IN ('memory_deleted', 'turn_erased')),
    at INTEGER NOT NULL
);
CREATE TRIGGER no_longer_counts_no_update BEFORE UPDATE ON no_longer_counts
BEGIN SELECT RAISE(ABORT, 'the list of erased support is append-only'); END;
CREATE TRIGGER no_longer_counts_no_delete BEFORE DELETE ON no_longer_counts
BEGIN SELECT RAISE(ABORT, 'the list of erased support is append-only'); END;

-- The person's own statement about a memory with no chat message behind it: they typed, edited or confirmed it.
CREATE TABLE memory_statements (
    statement_id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    kind TEXT NOT NULL CHECK (kind IN ('added', 'edited', 'confirmed')),
    at INTEGER NOT NULL
);
CREATE INDEX memory_statements_memory ON memory_statements (memory_id);
CREATE TRIGGER memory_statements_no_update BEFORE UPDATE ON memory_statements
BEGIN SELECT RAISE(ABORT, 'statements are append-only'); END;
CREATE TRIGGER memory_statements_no_delete BEFORE DELETE ON memory_statements
BEGIN SELECT RAISE(ABORT, 'statements are append-only'); END;

-- Every state a support link between memories has had. Written by the database itself, so no path can skip it.
CREATE TABLE evidence_link_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    belief_id TEXT NOT NULL,
    evidence_id TEXT NOT NULL,
    role TEXT NOT NULL,
    active INTEGER NOT NULL,
    at INTEGER NOT NULL
);
CREATE INDEX evidence_link_history_link ON evidence_link_history (belief_id, evidence_id, history_id);
INSERT INTO evidence_link_history (belief_id, evidence_id, role, active, at)
SELECT belief_id, evidence_id, role, active, added_at FROM evidence_links;
CREATE TRIGGER evidence_link_history_added AFTER INSERT ON evidence_links
BEGIN
    INSERT INTO evidence_link_history (belief_id, evidence_id, role, active, at)
    VALUES (NEW.belief_id, NEW.evidence_id, NEW.role, NEW.active,
            CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER));
END;
CREATE TRIGGER evidence_link_history_changed AFTER UPDATE ON evidence_links
BEGIN
    INSERT INTO evidence_link_history (belief_id, evidence_id, role, active, at)
    VALUES (NEW.belief_id, NEW.evidence_id, NEW.role, NEW.active,
            CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER));
END;
CREATE TRIGGER evidence_link_history_no_update BEFORE UPDATE ON evidence_link_history
BEGIN SELECT RAISE(ABORT, 'link history is append-only'); END;
CREATE TRIGGER evidence_link_history_no_delete BEFORE DELETE ON evidence_link_history
BEGIN SELECT RAISE(ABORT, 'link history is append-only'); END;
CREATE TRIGGER evidence_link_history_no_overwrite BEFORE INSERT ON evidence_link_history
WHEN NEW.history_id IS NOT NULL
 AND EXISTS (SELECT 1 FROM evidence_link_history WHERE history_id = NEW.history_id)
BEGIN SELECT RAISE(ABORT, 'link history is append-only'); END;

CREATE VIEW lineage AS
SELECT output_kind, output_id, input_kind, input_id, group_id, method FROM lineage_links
UNION ALL
SELECT 'memory', belief_id, 'memory', evidence_id,
       CASE WHEN role = 'supports' THEN 'ev:' || belief_id || ':' || evidence_id END, 'inferred'
FROM evidence_links
UNION ALL
SELECT 'claim', claim_id, CASE WHEN turn_id IS NULL THEN 'memory' ELSE 'turn' END, COALESCE(turn_id, memory_id),
       CASE WHEN polarity = 'support' THEN 'claim:' || evidence_id END,
       CASE source_type WHEN 'user_stated' THEN 'said' WHEN 'observed' THEN 'observed' ELSE 'inferred' END
FROM claim_evidence
UNION ALL
SELECT 'claim', replaced_by, 'claim', claim_id, NULL, 'corrected'
FROM person_claims WHERE replaced_by IS NOT NULL
UNION ALL
SELECT 'activity', m.activity_id, 'turn', m.turn_id, 'mention:' || m.mention_id, 'inferred'
FROM activity_mentions m JOIN turns t ON t.turn_id = m.turn_id WHERE m.activity_id IS NOT NULL
UNION ALL
SELECT 'activity', m.activity_id, 'memory', m.memory_id, 'mention:' || m.mention_id, 'inferred'
FROM activity_mentions m JOIN memories s ON s.memory_id = m.memory_id WHERE m.activity_id IS NOT NULL
UNION ALL
SELECT 'candidate', candidate_id, CASE WHEN turn_id IS NULL THEN 'memory' ELSE 'turn' END,
       COALESCE(turn_id, memory_id), 'candidate:' || evidence_id,
       CASE source_type WHEN 'observed' THEN 'observed' ELSE 'inferred' END
FROM claim_candidate_evidence;

-- Claims from before this version are recounted here, without what was already erased.
INSERT INTO no_longer_counts (evidence_id, reason, at)
SELECT e.evidence_id, CASE WHEN e.turn_id IS NULL THEN 'memory_deleted' ELSE 'turn_erased' END,
       CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)
FROM claim_evidence e
WHERE EXISTS (SELECT 1 FROM memories m WHERE m.memory_id = e.memory_id AND m.status = 'deleted')
   OR EXISTS (SELECT 1 FROM turns t WHERE t.turn_id = e.turn_id AND t.retention = 'erased');
UPDATE person_claims SET
    alpha = 1.0 + IFNULL((SELECT SUM(w) FROM (
        SELECT COALESCE(MAX(CASE WHEN counted = 1 THEN weight END), MAX(weight)) AS w FROM claim_evidence e
        WHERE e.claim_id = person_claims.claim_id AND e.polarity = 'support'
          AND e.evidence_id NOT IN (SELECT evidence_id FROM no_longer_counts)
        GROUP BY e.source_type, e.day)), 0),
    beta = 1.0 + IFNULL((SELECT SUM(w) FROM (
        SELECT COALESCE(MAX(CASE WHEN counted = 1 THEN weight END), MAX(weight)) AS w FROM claim_evidence e
        WHERE e.claim_id = person_claims.claim_id AND e.polarity = 'contradict'
          AND e.evidence_id NOT IN (SELECT evidence_id FROM no_longer_counts)
        GROUP BY e.source_type, e.day)), 0)
WHERE status = 'active' AND claim_id IN (
    SELECT e.claim_id FROM claim_evidence e JOIN no_longer_counts n ON n.evidence_id = e.evidence_id);
INSERT INTO claim_history (claim_id, event, at, layer, alpha, beta)
SELECT claim_id, 'demoted', CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER), layer, alpha, beta
FROM person_claims WHERE status = 'active' AND alpha / (alpha + beta) < 0.4 AND claim_id IN (
    SELECT e.claim_id FROM claim_evidence e JOIN no_longer_counts n ON n.evidence_id = e.evidence_id);
UPDATE person_claims SET status = 'superseded'
WHERE status = 'active' AND alpha / (alpha + beta) < 0.4 AND claim_id IN (
    SELECT e.claim_id FROM claim_evidence e JOIN no_longer_counts n ON n.evidence_id = e.evidence_id);
