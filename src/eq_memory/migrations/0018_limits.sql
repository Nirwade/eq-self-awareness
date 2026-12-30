-- Limits on how memories are used (design 31, task T-S3-09). A limit is a standing rule on a subject. `subject` and
-- `vector` are content. `use_limit_items` keeps a limit on one memory by id only, with none of the words.
-- IF NOT EXISTS: restoring an older backup creates these tables early, to carry newer limits into it.

CREATE TABLE IF NOT EXISTS use_limits (
    limit_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    vector BLOB NOT NULL,
    uses TEXT NOT NULL,
    source_memory TEXT,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS use_limit_items (
    memory_id TEXT PRIMARY KEY,
    uses TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
