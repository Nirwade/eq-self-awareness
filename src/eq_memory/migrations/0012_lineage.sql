-- Version 12: memory lineage (design 27 section 5, task T-S2-15). Which thing was built from which. IDs and codes
-- only, never words. Links are added, never changed or deleted. Links that the older link tables already hold are
-- read through the view below; lineage_links holds the rest. Inputs of one item with the same group_id were needed
-- together, different groups support it on their own, and group_id NULL is not support (a contradiction).

CREATE TABLE lineage_links (
    link_id INTEGER PRIMARY KEY AUTOINCREMENT,
    output_kind TEXT NOT NULL CHECK (output_kind IN ('turn', 'memory', 'claim', 'activity', 'activity_item')),
    output_id TEXT NOT NULL CHECK (output_id <> '' AND output_id NOT GLOB '*[^A-Za-z0-9._:-]*'),
    input_kind TEXT NOT NULL CHECK (input_kind IN ('turn', 'memory', 'claim', 'activity', 'activity_item')),
    input_id TEXT NOT NULL CHECK (input_id <> '' AND input_id NOT GLOB '*[^A-Za-z0-9._:-]*'),
    group_id TEXT CHECK (group_id <> '' AND group_id NOT GLOB '*[^A-Za-z0-9._:-]*'),
    method TEXT NOT NULL CHECK (method IN ('said', 'observed', 'inferred', 'merged', 'corrected', 'copied')),
    maker TEXT NOT NULL CHECK (maker <> '' AND maker NOT GLOB '*[^A-Za-z0-9._:-]*'),
    maker_version TEXT NOT NULL CHECK (maker_version <> '' AND maker_version NOT GLOB '*[^A-Za-z0-9._:-]*'),
    at INTEGER NOT NULL
);
CREATE INDEX lineage_links_output ON lineage_links (output_kind, output_id);
CREATE INDEX lineage_links_input ON lineage_links (input_kind, input_id);

CREATE TRIGGER lineage_links_no_update BEFORE UPDATE ON lineage_links
BEGIN SELECT RAISE(ABORT, 'lineage links are never edited'); END;
CREATE TRIGGER lineage_links_no_delete BEFORE DELETE ON lineage_links
BEGIN SELECT RAISE(ABORT, 'lineage links are never deleted'); END;
-- Also covers INSERT OR REPLACE from a connection without recursive triggers.
CREATE TRIGGER lineage_links_no_overwrite BEFORE INSERT ON lineage_links
WHEN EXISTS (SELECT 1 FROM lineage_links WHERE link_id = NEW.link_id)
BEGIN SELECT RAISE(ABORT, 'lineage links are never overwritten'); END;

-- "Origin unknown": the item was made with no source that can be named. A mark, not a link.
CREATE TABLE lineage_unknown (
    kind TEXT NOT NULL CHECK (kind IN ('memory', 'claim', 'activity', 'activity_item')),
    id TEXT NOT NULL CHECK (id <> '' AND id NOT GLOB '*[^A-Za-z0-9._:-]*'),
    at INTEGER NOT NULL,
    PRIMARY KEY (kind, id)
);
CREATE TRIGGER lineage_unknown_no_update BEFORE UPDATE ON lineage_unknown
BEGIN SELECT RAISE(ABORT, 'lineage marks are never edited'); END;
CREATE TRIGGER lineage_unknown_no_delete BEFORE DELETE ON lineage_unknown
BEGIN SELECT RAISE(ABORT, 'lineage marks are never deleted'); END;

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
FROM activity_mentions m JOIN memories s ON s.memory_id = m.memory_id WHERE m.activity_id IS NOT NULL;

-- Items made before this version. They are linked here, in the same transaction, so nothing can be deleted first.
INSERT INTO lineage_links (output_kind, output_id, input_kind, input_id, group_id, method, maker, maker_version, at)
SELECT 'memory', m.memory_id, 'turn', t.turn_id, 'backfill:m:' || m.slot_id,
       CASE m.source_type WHEN 'user' THEN 'said' WHEN 'ai_inference' THEN 'inferred' ELSE 'observed' END,
       'backfill', '1', m.created_at
FROM memories m JOIN turns t ON t.turn_id = m.source_ref;

-- An old activity item is linked only to a message whose own reading names it.
INSERT INTO lineage_links (output_kind, output_id, input_kind, input_id, group_id, method, maker, maker_version, at)
SELECT 'activity_item', CAST(i.item_id AS TEXT),
       CASE WHEN t.turn_id IS NOT NULL THEN 'turn' ELSE 'memory' END, COALESCE(t.turn_id, s.memory_id),
       'backfill:i:' || i.item_id || ':' || m.mention_id, 'inferred', 'backfill', '1', m.at
FROM activity_items i
JOIN activity_mentions m ON m.activity_id = i.activity_id
LEFT JOIN turns t ON t.turn_id = m.turn_id
LEFT JOIN memories s ON s.memory_id = m.memory_id
WHERE (t.turn_id IS NOT NULL OR s.memory_id IS NOT NULL)
  AND EXISTS (
    SELECT 1 FROM (
        SELECT value FROM json_each(CASE WHEN json_valid(m.reading) THEN m.reading ELSE '{}' END, '$.done')
        UNION ALL
        SELECT value FROM json_each(CASE WHEN json_valid(m.reading) THEN m.reading ELSE '{}' END, '$.remaining')
    ) AS said WHERE lower(trim(said.value)) = lower(trim(i.text)));

INSERT INTO lineage_unknown (kind, id, at)
SELECT 'memory', memory_id, updated_at FROM memories
WHERE status <> 'deleted' AND NOT EXISTS (
    SELECT 1 FROM lineage l WHERE l.output_kind = 'memory' AND l.output_id = memories.memory_id AND l.group_id IS NOT NULL);
INSERT INTO lineage_unknown (kind, id, at)
SELECT 'claim', claim_id, updated_at FROM person_claims
WHERE forgotten_at IS NULL AND NOT EXISTS (
    SELECT 1 FROM lineage l WHERE l.output_kind = 'claim' AND l.output_id = person_claims.claim_id AND l.group_id IS NOT NULL);
INSERT INTO lineage_unknown (kind, id, at)
SELECT 'activity', activity_id, updated_at FROM activities
WHERE forgotten_at IS NULL AND NOT EXISTS (
    SELECT 1 FROM lineage l WHERE l.output_kind = 'activity' AND l.output_id = activities.activity_id AND l.group_id IS NOT NULL);
INSERT INTO lineage_unknown (kind, id, at)
SELECT 'activity_item', CAST(item_id AS TEXT), updated_at FROM activity_items
WHERE NOT EXISTS (
    SELECT 1 FROM lineage l WHERE l.output_kind = 'activity_item' AND l.output_id = CAST(activity_items.item_id AS TEXT)
    AND l.group_id IS NOT NULL);
