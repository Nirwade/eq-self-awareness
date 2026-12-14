-- Version 4: keep a record of every migration applied to this file (file 08 section 8).
CREATE TABLE IF NOT EXISTS migrations_applied (
    number INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    checksum TEXT NOT NULL,
    applied_at INTEGER NOT NULL
);
