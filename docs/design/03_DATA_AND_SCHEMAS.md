> **Revision note (2026-11-26):** `08_DB_INTEGRITY_REVIEW.md` overrides this file where they differ (foreign keys, namespace isolation, audit protection, deletion, migrations).

# Level 3a: Data structures and database schemas

Existing tables (built, schema v3, do not change): `memories`, `memory_versions`, `memory_uses`, `evidence_links`, `label_history`, `audit_log`, `idempotency`, `embeddings`, `meta`. Fields worth knowing: `kind` (ten values incl. the eight in the plan), `lifetime`, `expires_at`, `start_time`, `confidence_band`, `support_count`, `contradict_count`, `accessibility`, `protected`, `dont_raise`, `restricted`, `emotional_label`.

New tables below are added by numbered migrations (task T-S2-1) to the same SQLite file. Every table has `ns` (namespace = user and memory space), so one user's data can be exported or deleted without touching another's. Time columns are integer milliseconds from the injectable clock.

## 3.1 Conversation and interaction
```sql
CREATE TABLE turns (
  turn_id TEXT PRIMARY KEY, conv_id TEXT NOT NULL, ns TEXT NOT NULL,
  ts INTEGER NOT NULL, day INTEGER NOT NULL,           -- day = local calendar day number
  role TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
  modality TEXT NOT NULL DEFAULT 'text',
  text TEXT NOT NULL, safety_flags TEXT NOT NULL DEFAULT '[]',
  deleted_at INTEGER
);
CREATE INDEX turns_conv ON turns(conv_id, ts);
```
Why: evidence links must point to the exact words the user said. Deleting a memory can also delete the turn text.

## 3.2 Affect (M13)
```sql
CREATE TABLE affect_estimates (
  est_id TEXT PRIMARY KEY, ns TEXT NOT NULL, turn_id TEXT NOT NULL REFERENCES turns(turn_id),
  label TEXT NOT NULL,                                -- leading state or 'unknown'
  band TEXT NOT NULL CHECK (band IN ('unknown','low','medium','high')),
  probs_json TEXT NOT NULL,                           -- {"stress":0.55,"unknown":0.35,...}
  source TEXT NOT NULL CHECK (source IN ('user_reported','ai_inferred','none')),
  evidence_json TEXT NOT NULL,                        -- words or ids that led to it
  method TEXT NOT NULL,                               -- 'lexicon_v1','llm_json_v1',...
  created_at INTEGER NOT NULL,
  corrected_label TEXT, corrected_at INTEGER          -- user correction, never overwrites label
);
```

## 3.3 Person model (M11)
A claim is one statement about the person with its own evidence, in one of three layers.
```sql
CREATE TABLE person_claims (
  claim_id TEXT PRIMARY KEY, ns TEXT NOT NULL,
  layer TEXT NOT NULL CHECK (layer IN ('stable','evolving','current')),
  key TEXT NOT NULL,                                  -- 'prefers:morning_work', 'goal:learn_piano'
  value TEXT NOT NULL, polarity INTEGER NOT NULL DEFAULT 1 CHECK (polarity IN (-1,1)),
  alpha REAL NOT NULL DEFAULT 1.0, beta REAL NOT NULL DEFAULT 1.0,  -- Beta posterior counts
  first_seen INTEGER NOT NULL, last_confirmed INTEGER NOT NULL,
  distinct_days INTEGER NOT NULL DEFAULT 1,
  context_json TEXT NOT NULL DEFAULT '{}',            -- when it holds, exceptions
  status TEXT NOT NULL CHECK (status IN ('active','superseded','retracted')),
  supersedes TEXT REFERENCES person_claims(claim_id),
  source TEXT NOT NULL CHECK (source IN ('user_stated','observed','ai_inferred')),
  user_confirmed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX claims_key ON person_claims(ns, key, status);
CREATE TABLE claim_evidence (
  claim_id TEXT NOT NULL, evidence_id TEXT NOT NULL,  -- a turn_id or memory_id
  role TEXT NOT NULL CHECK (role IN ('supports','contradicts')), day INTEGER NOT NULL, at INTEGER NOT NULL,
  PRIMARY KEY (claim_id, evidence_id)
);
```
Confidence is the posterior mean `alpha/(alpha+beta)`, shown to the user as a band (below 0.4 low, 0.4 to 0.65 medium, above 0.65 high; same bands as `eq_core.band_for`). A claim is never edited in place: a changed claim becomes a new row with `supersedes`.

## 3.4 Recommendations, outcomes, learning (M18, M19)
```sql
CREATE TABLE recommendations (
  rec_id TEXT PRIMARY KEY, ns TEXT NOT NULL, turn_id TEXT NOT NULL,
  context_key TEXT NOT NULL,                          -- e.g. 'deadline_stress'
  action_type TEXT NOT NULL, text TEXT NOT NULL,
  expected_value REAL NOT NULL, uncertainty TEXT NOT NULL, created_at INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed','expired'))
);
CREATE TABLE action_taken (
  rec_id TEXT PRIMARY KEY REFERENCES recommendations(rec_id),
  taken TEXT NOT NULL CHECK (taken IN ('yes','no','partial','unknown')), at INTEGER, source TEXT NOT NULL
);
CREATE TABLE feedback_subjective (                    -- how the person felt about the answer
  rec_id TEXT PRIMARY KEY, rating INTEGER CHECK (rating BETWEEN 1 AND 5),   -- NULL = unknown
  signals_json TEXT NOT NULL DEFAULT '[]',            -- 'thanks', 'this helped', as signals not numbers
  at INTEGER NOT NULL
);
CREATE TABLE outcomes_objective (                     -- what actually happened
  outcome_id TEXT PRIMARY KEY, rec_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('task_completed','goal_progress','problem_recurred')),
  result TEXT NOT NULL CHECK (result IN ('success','partial','failure','unknown')),
  evidence_id TEXT, at INTEGER NOT NULL
);
CREATE TABLE learning_signals (
  rec_id TEXT PRIMARY KEY, expected REAL NOT NULL, actual REAL NOT NULL,
  delta REAL NOT NULL, alpha_used REAL NOT NULL, at INTEGER NOT NULL
);
CREATE TABLE action_values (                          -- what the delta rule updates
  ns TEXT NOT NULL, context_key TEXT NOT NULL, action_type TEXT NOT NULL,
  v_objective REAL NOT NULL DEFAULT 0.5, v_subjective REAL NOT NULL DEFAULT 0.5,
  n_objective INTEGER NOT NULL DEFAULT 0, n_subjective INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL,
  PRIMARY KEY (ns, context_key, action_type)
);
```
Rating and outcome are separate tables so one can never be mistaken for the other. `unknown` rows exist only when something asserts unknown; a missing row also means unknown. Neither counts as success or failure.

## 3.5 Personal knowledge graph (M21)
```sql
CREATE TABLE graph_nodes (
  node_id TEXT PRIMARY KEY, ns TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('person','goal','event','emotion','behavior','place','topic','belief','organization')),
  label TEXT NOT NULL, label_norm TEXT NOT NULL, memory_id TEXT,      -- link to the memory that created it
  attrs_json TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','merged','deleted'))
);
CREATE INDEX nodes_norm ON graph_nodes(ns, type, label_norm);
CREATE TABLE node_aliases (node_id TEXT NOT NULL, alias_norm TEXT NOT NULL, PRIMARY KEY(node_id, alias_norm));
CREATE TABLE graph_edges (
  edge_id TEXT PRIMARY KEY, ns TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('knows','supports','hinders','caused_by','co_occurs','followed_by','part_of','mentioned_with','feels_about')),
  role TEXT,                                           -- 'manager','partner' for knows
  weight REAL NOT NULL CHECK (weight BETWEEN 0 AND 1), polarity INTEGER NOT NULL DEFAULT 1,
  evidence_count INTEGER NOT NULL DEFAULT 1,
  first_seen INTEGER NOT NULL, last_reinforced INTEGER NOT NULL,
  valid_from INTEGER NOT NULL, valid_to INTEGER,        -- NULL = still true
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','superseded','conflicted','deleted'))
);
CREATE INDEX edges_src ON graph_edges(ns, src, status);
CREATE INDEX edges_dst ON graph_edges(ns, dst, status);
CREATE TABLE edge_events (                             -- why a weight changed, for traceability
  edge_id TEXT NOT NULL, at INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('create','reinforce','weaken','contradict','decay','merge','delete')),
  delta REAL NOT NULL, reason TEXT NOT NULL, evidence_id TEXT
);
```
Delete rule: deleting a memory removes the node or edge only if no other active memory supports it; otherwise only that evidence link goes (task T-S5-3).

## 3.6 Consent, permissions, connectors (M03, M28)
```sql
CREATE TABLE consent (ns TEXT, scope TEXT, granted INTEGER NOT NULL, at INTEGER NOT NULL, expires_at INTEGER, revoked_at INTEGER, PRIMARY KEY(ns, scope));
-- scopes: 'store_memory','use_in_training','connect:gmail','connect:calendar','desktop_control', ...
CREATE TABLE permissions (ns TEXT, app TEXT, action TEXT,
  level TEXT NOT NULL CHECK (level IN ('none','read','suggest','execute')),
  confirm_required INTEGER NOT NULL DEFAULT 1, at INTEGER NOT NULL, PRIMARY KEY(ns, app, action));
CREATE TABLE connector_calls (call_id TEXT PRIMARY KEY, ns TEXT, app TEXT, action TEXT, args_hash TEXT,
  status TEXT NOT NULL, confirmed_by TEXT, at INTEGER NOT NULL);   -- args are hashed, not stored
```

## 3.7 State, summaries, training (M25, M30)
```sql
CREATE TABLE checkpoints (conv_id TEXT, step TEXT, state_json TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY(conv_id, step));
CREATE TABLE conversation_summaries (conv_id TEXT, upto_turn TEXT, summary_json TEXT NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0, stale INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL, PRIMARY KEY(conv_id, upto_turn));
CREATE TABLE training_manifest (
  example_id TEXT PRIMARY KEY, source_memory_id TEXT, consent_scope TEXT NOT NULL,
  eligible INTEGER NOT NULL DEFAULT 0, approved_by TEXT, approved_at INTEGER,
  dataset_version TEXT, used_in_model TEXT, deleted INTEGER NOT NULL DEFAULT 0);
```
`eligible` is 0 until a human approves in writing (D4/D31). Nothing is added by default.

## 3.8 Psychology knowledge base (M22, separate file `knowledge.db`)
```sql
CREATE TABLE sources (source_id TEXT PRIMARY KEY, title TEXT, licence TEXT NOT NULL, raw_sha256 TEXT NOT NULL);
CREATE TABLE concepts (concept_id TEXT PRIMARY KEY,
  level TEXT NOT NULL CHECK (level IN ('biological','developmental','cognitive','social')),
  name TEXT NOT NULL, definition TEXT NOT NULL, source_id TEXT NOT NULL, evidence_label TEXT NOT NULL
  CHECK (evidence_label IN ('research','textbook','traditional_belief')));
CREATE TABLE relations (src TEXT, dst TEXT, type TEXT NOT NULL CHECK (type IN ('causes','moderates','part_of','contrasts','example_of')),
  weight REAL NOT NULL DEFAULT 0.5, source_id TEXT NOT NULL, PRIMARY KEY(src,dst,type));
CREATE TABLE chunks (chunk_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, text TEXT NOT NULL, concept_ids TEXT NOT NULL);
```
`evidence_label` keeps belief practices (astrology, yoga) apart from research findings.

## 3.9 Control plane records (files in git, JSON lines)
`project/tasks.jsonl` (append-only; the latest row per `task_id` is current):
```json
{"task_id":"T-S2-3","title":"Expiry enforced at retrieval","stage":"S2","status":"awaiting_verification",
 "assigned_agent":"developer","dependencies":["T-S2-1"],"requirements":["R-MEM-4"],
 "acceptance_criteria":["expired memory never returned","test fails if check removed"],
 "artifacts":["src/eq_memory/retrieval.py"],"evidence":["ev/T-S2-3/pytest.txt"],
 "attempts":1,"approval_required":false,"next_action":"run independent review","at":1764200000000}
```
`project/evidence/<task>/*` hold test output, metric JSON and review notes. `project/approvals.jsonl` holds `{task_id, approver, decision, at, note}`. Tasks can reach `completed` only when `evidence` is non-empty and every acceptance criterion has a linked check (rule enforced by the task manager, T-S0-4).

## 3.10 Data structures in code (names only; defined in task T-S1-2)
`Signal`, `Link` (eq_core, prototype exists); message dataclasses from file 02; `Distribution` (probabilities with an unknown share); `Claim`; `Edge`/`Node`; `ActionValue`; `ResponsePlan`. All frozen dataclasses; validation in `__post_init__`; no hidden defaults for time.
