-- Version 14: asking before calling something a pattern (D-104, task T-S2-18). One row each time EQ asks about a
-- claim, or the person says no. Ids and times only, no words. A yes is the claim's user_confirmed flag.

CREATE TABLE claim_pattern_questions (
    question_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES person_claims (claim_id) ON DELETE RESTRICT,
    asked_at INTEGER NOT NULL CHECK (asked_at >= 0),
    declined_at INTEGER CHECK (declined_at >= 0)
);
CREATE INDEX claim_pattern_questions_claim ON claim_pattern_questions (claim_id, question_id);

CREATE TRIGGER claim_pattern_questions_no_delete BEFORE DELETE ON claim_pattern_questions
BEGIN SELECT RAISE(ABORT, 'pattern questions are never deleted'); END;
CREATE TRIGGER claim_pattern_questions_no_overwrite BEFORE INSERT ON claim_pattern_questions
WHEN NEW.question_id IS NOT NULL
 AND EXISTS (SELECT 1 FROM claim_pattern_questions WHERE question_id = NEW.question_id)
BEGIN SELECT RAISE(ABORT, 'a pattern question is never overwritten'); END;
-- The only change allowed is adding the answer "no", once.
CREATE TRIGGER claim_pattern_questions_answer_stays BEFORE UPDATE ON claim_pattern_questions
WHEN OLD.declined_at IS NOT NULL OR NEW.question_id <> OLD.question_id OR NEW.claim_id <> OLD.claim_id
  OR NEW.asked_at <> OLD.asked_at
BEGIN SELECT RAISE(ABORT, 'a pattern question keeps what was asked and answered'); END;
