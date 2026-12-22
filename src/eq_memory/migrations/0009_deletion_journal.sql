-- Version 9: the deletion journal (file 08 section 7, task T-S2-09) and forgetting person claims.
-- The journal lets a deletion that was cut short (a crash) be finished at the next start.

CREATE TABLE deletion_journal (
    journal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT NOT NULL REFERENCES memories (memory_id) ON DELETE RESTRICT,
    reason TEXT NOT NULL CHECK (reason IN ('user_requested', 'outdated', 'incorrect', 'expired')),
    state TEXT NOT NULL DEFAULT 'started' CHECK (state IN ('started', 'done', 'needs_review')),
    step INTEGER NOT NULL DEFAULT 0 CHECK (step >= 0),
    -- salted hashes of short word groups of the deleted text, so a sweep can look for it after a restart;
    -- emptied when the deletion finishes
    fingerprints TEXT NOT NULL DEFAULT '[]',
    forgot_claims INTEGER NOT NULL DEFAULT 0 CHECK (forgot_claims IN (0, 1)),
    sweep TEXT NOT NULL DEFAULT '',
    started_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX deletion_journal_open ON deletion_journal (state);

CREATE TRIGGER deletion_journal_no_delete BEFORE DELETE ON deletion_journal
BEGIN SELECT RAISE(ABORT, 'the deletion journal is never deleted from'); END;
CREATE TRIGGER deletion_journal_identity_fixed BEFORE UPDATE ON deletion_journal
WHEN NEW.journal_id <> OLD.journal_id OR NEW.memory_id <> OLD.memory_id OR NEW.reason <> OLD.reason
  OR NEW.started_at <> OLD.started_at OR NEW.forgot_claims <> OLD.forgot_claims
BEGIN SELECT RAISE(ABORT, 'a journal row keeps its id, memory, reason and start time'); END;
CREATE TRIGGER deletion_journal_finished_stays BEFORE UPDATE ON deletion_journal
WHEN OLD.state <> 'started'
BEGIN SELECT RAISE(ABORT, 'a finished deletion does not change'); END;
CREATE TRIGGER deletion_journal_step_forward BEFORE UPDATE ON deletion_journal
WHEN NEW.step < OLD.step
BEGIN SELECT RAISE(ABORT, 'a deletion never goes back a step'); END;
CREATE TRIGGER deletion_journal_no_overwrite BEFORE INSERT ON deletion_journal
WHEN NEW.journal_id IS NOT NULL AND EXISTS (SELECT 1 FROM deletion_journal WHERE journal_id = NEW.journal_id)
BEGIN SELECT RAISE(ABORT, 'the deletion journal is never overwritten'); END;
-- Fingerprints must be gone once a deletion has finished.
CREATE TRIGGER deletion_journal_clean_when_done BEFORE UPDATE ON deletion_journal
WHEN NEW.state <> 'started' AND NEW.fingerprints <> '[]'
BEGIN SELECT RAISE(ABORT, 'fingerprints are removed when a deletion finishes'); END;

-- Forgetting a claim: its words are replaced by a marker, its id, evidence ids and history stay.
ALTER TABLE person_claims ADD COLUMN forgotten_at INTEGER;

DROP TRIGGER person_claims_identity_fixed;
CREATE TRIGGER person_claims_identity_fixed BEFORE UPDATE ON person_claims
WHEN NEW.claim_id <> OLD.claim_id OR NEW.created_at <> OLD.created_at
  OR NEW.transient <> OLD.transient OR NEW.exclusive <> OLD.exclusive
  OR ((NEW.key <> OLD.key OR NEW.value <> OLD.value OR NEW.context <> OLD.context)
      AND NOT (OLD.forgotten_at IS NULL AND NEW.forgotten_at IS NOT NULL))
BEGIN SELECT RAISE(ABORT, 'a claim keeps its id, key, value, context and creation time'); END;

DROP TRIGGER person_claims_closed_stays;
CREATE TRIGGER person_claims_closed_stays BEFORE UPDATE ON person_claims
WHEN OLD.status <> 'active'
  AND NOT (OLD.forgotten_at IS NULL AND NEW.forgotten_at IS NOT NULL AND NEW.status = OLD.status
           AND NEW.layer = OLD.layer AND NEW.alpha = OLD.alpha AND NEW.beta = OLD.beta
           AND NEW.updated_at = OLD.updated_at AND NEW.replaced_by IS OLD.replaced_by
           AND NEW.expires_at IS OLD.expires_at AND NEW.user_confirmed = OLD.user_confirmed)
BEGIN SELECT RAISE(ABORT, 'a closed claim does not change'); END;

-- A forgotten claim holds only the marker, is closed, and is never un-forgotten.
CREATE TRIGGER person_claims_forgotten_is_blank BEFORE UPDATE ON person_claims
WHEN NEW.forgotten_at IS NOT NULL
  AND (NEW.key <> 'forgotten' OR NEW.value <> 'forgotten' OR NEW.context <> '' OR NEW.status = 'active')
BEGIN SELECT RAISE(ABORT, 'a forgotten claim holds no words and is closed'); END;
CREATE TRIGGER person_claims_forgotten_stays BEFORE UPDATE ON person_claims
WHEN OLD.forgotten_at IS NOT NULL AND NEW.forgotten_at IS NOT OLD.forgotten_at
BEGIN SELECT RAISE(ABORT, 'a forgotten claim stays forgotten'); END;
