-- Consolidation (design 29, task T-S2-08). Which memories were merged, summed up or refused as a pair. Ids, codes
-- and times only. An undone merge stops counting as support: the view below leaves its link out.

CREATE TABLE memory_merges (
    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    merge_id INTEGER NOT NULL,  -- one for all the rows of a summary
    kind TEXT NOT NULL CHECK (kind IN ('merged', 'summary', 'refused')),
    kept_id TEXT NOT NULL,  -- the kept memory, or the summary
    other_id TEXT NOT NULL,  -- the copy, or one original
    group_id TEXT,  -- the lineage group this merge added
    was_status TEXT,  -- the copy or original before, so undo can put it back
    was_dont_raise INTEGER CHECK (was_dont_raise IN (0, 1)),
    at INTEGER NOT NULL,
    undone_at INTEGER
);
CREATE INDEX memory_merges_other ON memory_merges (other_id);

DROP VIEW lineage;
CREATE VIEW lineage AS
SELECT output_kind, output_id, input_kind, input_id, group_id, method FROM lineage_links l
WHERE NOT EXISTS (SELECT 1 FROM memory_merges m
                  WHERE m.kind = 'merged' AND m.undone_at IS NOT NULL AND m.group_id = l.group_id)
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
