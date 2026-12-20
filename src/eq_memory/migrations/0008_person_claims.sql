-- Version 8: the person model v1 (spec 09 section 9, task T-S2-07): claims, their evidence and their history.
-- One database file per memory area (D-093), so no namespace column.
-- Evidence and history are append-only. A claim is never deleted; it becomes superseded, expired or retracted.

CREATE TABLE person_claims (
    claim_id TEXT PRIMARY KEY,
    key TEXT NOT NULL CHECK (key <> ''),
    value TEXT NOT NULL CHECK (value <> ''),
    context TEXT NOT NULL DEFAULT '',
    transient INTEGER NOT NULL DEFAULT 0 CHECK (transient IN (0, 1)),  -- a passing state: expires after 48 hours
    exclusive INTEGER NOT NULL DEFAULT 0 CHECK (exclusive IN (0, 1)),  -- a one-value slot (employer): one active claim
    layer TEXT NOT NULL CHECK (layer IN ('current', 'evolving', 'stable')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded', 'expired', 'retracted')),
    alpha REAL NOT NULL CHECK (alpha > 0),
    beta REAL NOT NULL CHECK (beta > 0),
    user_confirmed INTEGER NOT NULL DEFAULT 0 CHECK (user_confirmed IN (0, 1)),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    expires_at INTEGER,
    replaced_by TEXT REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    -- the AI alone cannot make a claim stable
    CHECK (layer <> 'stable' OR user_confirmed = 1),
    -- only a transient state has a timer (48 hours unless supported again); lasting facts stay until changed or removed
    CHECK ((transient = 1) = (expires_at IS NOT NULL)),
    -- a passing state is never promoted to a lasting layer
    CHECK (transient = 0 OR layer = 'current')
);
CREATE UNIQUE INDEX person_claims_one_active ON person_claims (key, value, context) WHERE status = 'active';
-- A one-value slot never holds two active facts at once (a new employer replaces the old one).
CREATE UNIQUE INDEX person_claims_one_active_slot ON person_claims (key, context) WHERE status = 'active' AND exclusive = 1;
CREATE INDEX person_claims_key ON person_claims (key, status);

CREATE TABLE claim_evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    source_type TEXT NOT NULL CHECK (source_type IN ('user_stated', 'observed', 'ai_inferred')),
    polarity TEXT NOT NULL CHECK (polarity IN ('support', 'contradict')),
    weight REAL NOT NULL CHECK (weight > 0),
    day TEXT NOT NULL CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    at INTEGER NOT NULL CHECK (at >= 0),
    counted INTEGER NOT NULL CHECK (counted IN (0, 1)),
    turn_id TEXT REFERENCES turns (turn_id) ON DELETE RESTRICT,
    memory_id TEXT REFERENCES memories (memory_id) ON DELETE RESTRICT,
    CHECK ((turn_id IS NULL) <> (memory_id IS NULL))
);
CREATE INDEX claim_evidence_claim ON claim_evidence (claim_id, day);
-- One count per source type, polarity and day: repeats on the same day add nothing.
CREATE UNIQUE INDEX claim_evidence_one_count_a_day ON claim_evidence (claim_id, source_type, polarity, day)
    WHERE counted = 1;

CREATE TABLE claim_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    event TEXT NOT NULL CHECK (event IN
        ('created', 'support', 'contradict', 'promoted', 'confirmed', 'demoted', 'expired', 'retracted', 'superseded')),
    at INTEGER NOT NULL,
    layer TEXT NOT NULL,
    alpha REAL NOT NULL,
    beta REAL NOT NULL,
    replaced_by TEXT REFERENCES person_claims (claim_id) ON DELETE RESTRICT
);
CREATE INDEX claim_history_claim ON claim_history (claim_id, history_id);

CREATE TRIGGER claim_evidence_no_update BEFORE UPDATE ON claim_evidence
BEGIN SELECT RAISE(ABORT, 'claim evidence is append-only'); END;
CREATE TRIGGER claim_evidence_no_delete BEFORE DELETE ON claim_evidence
BEGIN SELECT RAISE(ABORT, 'claim evidence is append-only'); END;
CREATE TRIGGER claim_history_no_update BEFORE UPDATE ON claim_history
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;
CREATE TRIGGER claim_history_no_delete BEFORE DELETE ON claim_history
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;
CREATE TRIGGER person_claims_no_delete BEFORE DELETE ON person_claims
BEGIN SELECT RAISE(ABORT, 'claims are never deleted'); END;

-- Also covers INSERT OR REPLACE from a connection without recursive triggers.
CREATE TRIGGER claim_evidence_no_overwrite BEFORE INSERT ON claim_evidence
WHEN NEW.evidence_id IS NOT NULL AND EXISTS (SELECT 1 FROM claim_evidence WHERE evidence_id = NEW.evidence_id)
BEGIN SELECT RAISE(ABORT, 'claim evidence is append-only'); END;
CREATE TRIGGER claim_history_no_overwrite BEFORE INSERT ON claim_history
WHEN NEW.history_id IS NOT NULL AND EXISTS (SELECT 1 FROM claim_history WHERE history_id = NEW.history_id)
BEGIN SELECT RAISE(ABORT, 'claim history is append-only'); END;

-- What a claim is about never changes; a confirmation is not taken back; a closed claim stays closed.
CREATE TRIGGER person_claims_identity_fixed BEFORE UPDATE ON person_claims
WHEN NEW.claim_id <> OLD.claim_id OR NEW.key <> OLD.key OR NEW.value <> OLD.value
  OR NEW.context <> OLD.context OR NEW.created_at <> OLD.created_at
  OR NEW.transient <> OLD.transient OR NEW.exclusive <> OLD.exclusive
BEGIN SELECT RAISE(ABORT, 'a claim keeps its id, key, value, context and creation time'); END;
CREATE TRIGGER person_claims_confirmation_stays BEFORE UPDATE ON person_claims
WHEN OLD.user_confirmed = 1 AND NEW.user_confirmed = 0
BEGIN SELECT RAISE(ABORT, 'a confirmation is not taken back; retract the claim instead'); END;
CREATE TRIGGER person_claims_closed_stays BEFORE UPDATE ON person_claims
WHEN OLD.status <> 'active'
BEGIN SELECT RAISE(ABORT, 'a closed claim does not change'); END;
-- Also covers INSERT OR REPLACE from a connection without recursive triggers.
CREATE TRIGGER person_claims_no_overwrite BEFORE INSERT ON person_claims
WHEN EXISTS (SELECT 1 FROM person_claims WHERE claim_id = NEW.claim_id)
BEGIN SELECT RAISE(ABORT, 'a claim is never overwritten'); END;
