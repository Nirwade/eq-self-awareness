-- The Forget control (design 27 section 6, task T-S2-17). Ids, codes and times only, except the two fingerprint
-- columns: salted hashes of words, emptied when the work is finished.

CREATE TABLE forget_requests (
    request_id TEXT PRIMARY KEY,
    target_kind TEXT NOT NULL,
    target_id TEXT NOT NULL,
    fingerprints TEXT NOT NULL,  -- JSON: hashes of the words that make another item "mention" the fact
    state TEXT NOT NULL CHECK (state IN ('open', 'done')),
    confirmed INTEGER NOT NULL DEFAULT 0 CHECK (confirmed IN (0, 1)),
    started_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

-- What happened to an item in a request: still to decide, chosen for erasing, kept, the copy made by keeping,
-- rewritten, or erased.
CREATE TABLE forget_items (
    request_id TEXT NOT NULL REFERENCES forget_requests (request_id),
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    choice TEXT NOT NULL CHECK (choice IN ('mention', 'chosen', 'kept', 'copy', 'rewritten', 'erased')),
    PRIMARY KEY (request_id, kind, id)
);

-- One journal for the whole set of one confirmation: finished at the next start if a stop interrupted it.
CREATE TABLE forget_journals (
    journal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL REFERENCES forget_requests (request_id),
    memory_ids TEXT NOT NULL,  -- JSON
    claim_ids TEXT NOT NULL,  -- JSON
    fingerprints TEXT NOT NULL,  -- JSON: for the sweep
    state TEXT NOT NULL CHECK (state IN ('started', 'done', 'needs_review')),
    sweep TEXT NOT NULL DEFAULT '',
    started_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
