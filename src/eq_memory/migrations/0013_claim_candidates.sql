-- Version 13: pending candidate claims (spec 09 section 9b, task T-S2-14). A new value for a one-value slot that only
-- observed or AI-inferred evidence supports waits here for the person's answer. It is never a claim until then.

CREATE TABLE claim_candidates (
    candidate_id TEXT PRIMARY KEY,
    key TEXT NOT NULL CHECK (key <> ''),
    value TEXT NOT NULL CHECK (value <> ''),
    context TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'corrected', 'rejected', 'forgotten')),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    asked_at INTEGER,
    claim_id TEXT REFERENCES person_claims (claim_id) ON DELETE RESTRICT  -- the claim the answer led to
);
CREATE UNIQUE INDEX claim_candidates_one_pending ON claim_candidates (key, value, context) WHERE status = 'pending';

CREATE TABLE claim_candidate_evidence (
    evidence_id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id TEXT NOT NULL REFERENCES claim_candidates (candidate_id) ON DELETE RESTRICT,
    source_type TEXT NOT NULL CHECK (source_type IN ('observed', 'ai_inferred')),
    at INTEGER NOT NULL CHECK (at >= 0),
    turn_id TEXT REFERENCES turns (turn_id) ON DELETE RESTRICT,
    memory_id TEXT REFERENCES memories (memory_id) ON DELETE RESTRICT,
    CHECK ((turn_id IS NULL) <> (memory_id IS NULL))
);
CREATE INDEX claim_candidate_evidence_candidate ON claim_candidate_evidence (candidate_id);

CREATE TRIGGER claim_candidates_no_delete BEFORE DELETE ON claim_candidates
BEGIN SELECT RAISE(ABORT, 'candidates are never deleted'); END;
CREATE TRIGGER claim_candidates_no_overwrite BEFORE INSERT ON claim_candidates
WHEN EXISTS (SELECT 1 FROM claim_candidates WHERE candidate_id = NEW.candidate_id)
BEGIN SELECT RAISE(ABORT, 'a candidate is never overwritten'); END;
-- An answered candidate is not reopened; only its words can still be removed.
CREATE TRIGGER claim_candidates_answer_stays BEFORE UPDATE ON claim_candidates
WHEN OLD.status <> 'pending' AND NEW.status NOT IN (OLD.status, 'forgotten')
BEGIN SELECT RAISE(ABORT, 'an answered candidate stays answered'); END;
CREATE TRIGGER claim_candidate_evidence_no_update BEFORE UPDATE ON claim_candidate_evidence
BEGIN SELECT RAISE(ABORT, 'candidate evidence is append-only'); END;
CREATE TRIGGER claim_candidate_evidence_no_delete BEFORE DELETE ON claim_candidate_evidence
BEGIN SELECT RAISE(ABORT, 'candidate evidence is append-only'); END;
CREATE TRIGGER claim_candidate_evidence_no_overwrite BEFORE INSERT ON claim_candidate_evidence
WHEN NEW.evidence_id IS NOT NULL
 AND EXISTS (SELECT 1 FROM claim_candidate_evidence WHERE evidence_id = NEW.evidence_id)
BEGIN SELECT RAISE(ABORT, 'candidate evidence is append-only'); END;

-- A candidate is a derived item too: the lineage view learns where each one came from.
DROP VIEW lineage;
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
