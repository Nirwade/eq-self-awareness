# AI Data Worker --- Data Model and Schemas

## 1. Purpose

This document defines the canonical data structures used throughout the Personal AI Data Worker.

The purpose is to make the pipeline:

- consistent
- traceable
- reproducible
- testable
- versionable
- easy to debug
- safe to extend

Every major pipeline stage should exchange well-defined data rather than relying on undocumented assumptions.

This document should be treated as the source of truth for the project's core data contracts.

---

## 2. Core Design Principle

The system must distinguish between:

```text
SOURCE DATA
    ↓
EXTRACTED DATA
    ↓
CURATION DATA
    ↓
APPROVED DATA
    ↓
VERSIONED CORPUS
    ↓
RAG DATA
    ↓
TRAINING DATA
    ↓
EVALUATION DATA
```

Do not overwrite one stage with another.

Each stage should preserve enough information to trace the final training or retrieval data back to its original source.

---

## 3. Document Identity

Every ingested document must receive a stable internal identifier.

Example:

```text
document_id = doc_000001
```

The ID should not depend only on the filename because filenames can change.

Recommended fields:

```text
document_id
source_id
content_hash
created_at
updated_at
```

The system must define which identifiers remain stable when a document is reprocessed.

---

## 4. Source Record

A source represents where the original information came from.

Examples:

- uploaded PDF
- DOCX
- TXT
- web page
- permitted public dataset
- approved external source

Conceptual schema:

```json
{
  "source_id": "src_000001",
  "source_type": "uploaded_file",
  "source_name": "example.pdf",
  "source_uri": null,
  "origin": "local_upload",
  "license": "unknown",
  "accessed_at": "2026-01-01T00:00:00Z",
  "metadata": {}
}
```

Required behavior:

- preserve original source information
- record acquisition/access information where available
- record licensing information when known
- distinguish `unknown` from verified licensing
- never invent licensing information

---

## 5. Raw Document Record

The raw document represents the original input before transformation.

Conceptual schema:

```json
{
  "document_id": "doc_000001",
  "source_id": "src_000001",
  "filename": "example.pdf",
  "file_type": "pdf",
  "file_size_bytes": 1234567,
  "content_hash": "sha256...",
  "storage_path": "data/raw/...",
  "ingested_at": "2026-01-01T00:00:00Z"
}
```

The raw document must remain unchanged.

If processing fails, the original input must still be available for reprocessing.

---

## 6. Extracted Document Record

The extracted document represents information obtained from the raw source.

Possible fields:

```json
{
  "document_id": "doc_000001",
  "extraction_id": "ext_000001",
  "text": "...",
  "title": "...",
  "author": "...",
  "language": "en",
  "page_count": 25,
  "extraction_method": "pdf_text_extraction",
  "extraction_status": "success",
  "extracted_at": "2026-01-01T00:00:00Z"
}
```

The extraction stage should preserve useful structural information where possible.

Examples:

- page numbers
- headings
- paragraphs
- tables
- captions
- source metadata

If extraction is incomplete, the record must indicate that rather than silently treating it as complete.

---

## 7. Content Unit

The system may need to divide a document into smaller content units.

A content unit can represent:

- paragraph
- section
- page
- chunk
- table
- code block
- other meaningful unit

Conceptual schema:

```json
{
  "content_unit_id": "unit_000001",
  "document_id": "doc_000001",
  "unit_type": "paragraph",
  "text": "...",
  "page_number": 4,
  "section": "Introduction",
  "sequence": 18
}
```

Content units must retain their parent document ID.

This allows the system to trace:

```text
chunk
  ↓
section
  ↓
document
  ↓
original source
```

---

## 8. Curation Record

The curation stage records decisions made about a document or content unit.

Conceptual schema:

```json
{
  "curation_id": "cur_000001",
  "document_id": "doc_000001",
  "relevance_status": "accepted",
  "quality_status": "accepted",
  "language_status": "accepted",
  "pii_status": "review",
  "license_status": "unknown",
  "dedup_status": "unique",
  "overall_status": "review",
  "review_required": true,
  "reason": "License information requires verification"
}
```

Do not store only a final Boolean such as:

```text
accepted = true
```

The system should retain the individual decision dimensions.

---

## 9. Quality Assessment

Quality evaluation should be represented separately from relevance.

Example:

```json
{
  "quality_score": 0.91,
  "quality_signals": {
    "text_length": "pass",
    "repetition": "pass",
    "formatting": "pass",
    "language": "pass",
    "ocr_quality": "pass"
  },
  "quality_model": "quality-check-v1",
  "evaluated_at": "2026-01-01T00:00:00Z"
}
```

Do not treat an LLM-generated score as objective truth.

Scores should be considered an assessment produced by a particular method and version.

---

## 10. Relevance Assessment

Relevance should be based on the project's defined corpus goals.

Example:

```json
{
  "relevance_score": 0.87,
  "topics": [
    "machine learning",
    "transformers"
  ],
  "decision": "accepted",
  "method": "relevance-check-v1"
}
```

The system must retain enough information to understand why the content was accepted or rejected.

---

## 11. PII / Sensitive Data Assessment

The system should distinguish:

```text
no_issue_detected
review_required
redaction_required
rejected
```

Example:

```json
{
  "privacy_status": "review_required",
  "detected_types": [
    "email"
  ],
  "redaction_applied": false
}
```

Do not silently delete information without recording what happened.

If redaction occurs, preserve a safe audit record without retaining the sensitive value itself.

---

## 12. Deduplication Record

Deduplication should track both exact and semantic/near-duplicate decisions.

Example:

```json
{
  "content_hash": "sha256...",
  "exact_duplicate": false,
  "near_duplicate": true,
  "duplicate_of": "doc_000042",
  "method": "minhash",
  "decision": "excluded"
}
```

The original surviving document should remain identifiable.

---

## 13. Provenance Record

Every accepted piece of content must be traceable.

Minimum conceptual chain:

```text
training example
      ↓
content unit
      ↓
document
      ↓
source
```

The system should also retain:

```text
pipeline version
processing timestamp
processing configuration
model used for AI decisions
decision version
corpus version
```

This is required for reproducibility.

---

## 14. Dataset Record

A dataset represents a versioned collection of records.

Conceptual schema:

```json
{
  "dataset_id": "dataset_000001",
  "dataset_name": "technical-corpus",
  "version": "v1.0",
  "purpose": "continued_pretraining",
  "record_count": 10000,
  "token_count": 25000000,
  "created_at": "2026-01-01T00:00:00Z",
  "pipeline_version": "0.1.0",
  "status": "validated"
}
```

A dataset version must be immutable after release.

Changes should produce a new version.

---

## 15. Corpus Version

Corpus versions should follow a clear scheme.

Example:

```text
v1.0
v1.1
v1.2
v2.0
```

The project should document what causes:

### Patch-level change

Small correction or metadata-only change.

```text
v1.0 → v1.0.1
```

### Minor change

New approved data without changing the fundamental corpus purpose.

```text
v1.0 → v1.1
```

### Major change

Significant change to:

- corpus scope
- filtering methodology
- schema
- source policy
- preprocessing strategy

```text
v1.x → v2.0
```

The exact versioning convention may be adjusted during implementation.

---

## 16. RAG Record

RAG records should be derived from approved corpus content rather than directly from unreviewed raw inputs.

Conceptual schema:

```json
{
  "chunk_id": "chunk_000001",
  "document_id": "doc_000001",
  "text": "...",
  "embedding_model": "model-name",
  "embedding_version": "v1",
  "vector_store": "local",
  "metadata": {
    "title": "...",
    "section": "...",
    "source": "..."
  }
}
```

If the embedding model changes, the system should be able to regenerate embeddings from the canonical approved text.

Do not treat embeddings as the canonical source.

---

## 17. Continued Pretraining Record

Training data should retain a link to the corpus version that produced it.

Conceptual schema:

```json
{
  "training_dataset_id": "train_000001",
  "corpus_version": "v1.2",
  "tokenizer": "tokenizer-name",
  "tokenizer_version": "v1",
  "token_count": 50000000,
  "shard_count": 20,
  "created_at": "2026-01-01T00:00:00Z"
}
```

The training dataset should be reproducible from the corresponding corpus version and preprocessing configuration.

---

## 18. Instruction-Tuning Record

Instruction-tuning data has a different structure from raw continued-pretraining text.

Conceptual example:

```json
{
  "example_id": "inst_000001",
  "instruction": "...",
  "input": "...",
  "output": "...",
  "source": "approved_source",
  "quality_status": "accepted"
}
```

Do not mix instruction-tuning records with raw pretraining text without explicitly defining the transformation.

---

## 19. Evaluation Record

Every evaluation should identify exactly what was evaluated.

Conceptual schema:

```json
{
  "evaluation_id": "eval_000001",
  "model_id": "model_000001",
  "dataset_version": "v1.2",
  "evaluation_suite": "baseline-v1",
  "metrics": {},
  "results_path": "evaluation/...",
  "created_at": "2026-01-01T00:00:00Z"
}
```

Evaluation results must identify:

- model
- dataset
- evaluation version
- metrics
- configuration
- date
- relevant code/pipeline version

---

## 20. Model Record

Model records should connect a model or adapter to the exact training conditions.

Conceptual schema:

```json
{
  "model_id": "model_000001",
  "base_model": "base-model-name",
  "training_dataset": "train_000001",
  "corpus_version": "v1.2",
  "training_method": "qlora",
  "training_config": "config/...",
  "created_at": "2026-01-01T00:00:00Z",
  "evaluation_id": "eval_000001"
}
```

Never describe a model as successfully trained merely because a training command completed.

Training completion and evaluation completion are separate states.

---

## 21. Processing Status

Pipeline records should use explicit states.

Recommended initial states:

```text
RECEIVED
EXTRACTING
EXTRACTED
CURATING
REVIEW_REQUIRED
APPROVED
REJECTED
DEDUPLICATED
VERSIONED
FAILED
```

The exact state machine should be finalized during implementation.

Invalid state transitions should be rejected.

---

## 22. Error Record

Failures must be recorded in a structured way.

Example:

```json
{
  "error_id": "err_000001",
  "document_id": "doc_000001",
  "stage": "extraction",
  "error_type": "ExtractionError",
  "message": "Unable to extract text",
  "retryable": true,
  "timestamp": "2026-01-01T00:00:00Z"
}
```

Do not expose secrets or sensitive document contents in error messages.

---

## 23. Audit Record

Important automated decisions should be auditable.

Example:

```json
{
  "audit_id": "audit_000001",
  "entity_id": "doc_000001",
  "action": "approved",
  "actor_type": "human",
  "actor": "user",
  "reason": "License verified",
  "timestamp": "2026-01-01T00:00:00Z"
}
```

Possible actor types:

```text
system
llm
human
pipeline
```

This helps distinguish:

```text
AI decision
vs
deterministic rule
vs
human decision
```

---

## 24. AI Decision Record

Whenever an LLM is used to make a curation decision, record the decision method.

Conceptual schema:

```json
{
  "decision_id": "dec_000001",
  "entity_id": "doc_000001",
  "task": "relevance_classification",
  "model": "model-name",
  "prompt_version": "relevance-v1",
  "decision": "accepted",
  "confidence": 0.88,
  "created_at": "2026-01-01T00:00:00Z"
}
```

Do not treat model confidence as guaranteed correctness.

The system should allow the same decision to be reproduced or re-evaluated with a newer decision version.

---

## 25. Canonical Data vs Derived Data

The project must clearly distinguish canonical data from derived data.

### Canonical

Examples:

```text
original PDF
original HTML
approved clean text
source metadata
provenance
```

### Derived

Examples:

```text
chunks
embeddings
tokenized shards
quality scores
LLM classifications
training datasets
evaluation outputs
```

Derived data can be regenerated when the relevant pipeline changes.

Do not unnecessarily duplicate canonical data.

---

## 26. Storage Formats

The project may use different formats for different stages.

Potential formats include:

```text
JSONL
Parquet
CSV
TXT
SQLite
```

Selection should be based on the requirements of each stage.

Recommended principle:

```text
Human-readable metadata
        +
Efficient machine-readable datasets
```

Do not choose a storage format only because it is popular.

Document the reason for each important format decision.

---

## 27. JSONL as an Initial Interchange Format

JSONL is a useful initial format for document-level and record-level pipeline outputs.

Example:

```json
{"document_id":"doc_000001","text":"...","status":"approved"}
{"document_id":"doc_000002","text":"...","status":"approved"}
```

Each line should represent one independent record.

Schemas should be documented so that downstream components know what fields are required.

---

## 28. Schema Validation

Important records should be validated before being passed to downstream stages.

Validation should check:

- required fields
- field types
- valid status values
- valid identifiers
- required provenance
- timestamps
- version information

Invalid records should not silently enter the next stage.

---

## 29. Schema Evolution

Schemas will change as the project grows.

When changing a schema:

1. Document the change.
2. Identify affected components.
3. Update validation.
4. Update tests.
5. Determine whether migration is required.
6. Preserve compatibility where practical.
7. Update the version.

Never silently change the meaning of an existing field.

---

## 30. Data Contract Rules

Every pipeline component should clearly define:

```text
INPUT
OUTPUT
REQUIRED FIELDS
OPTIONAL FIELDS
VALID STATES
ERROR STATES
VERSION
```

Example:

```text
Extraction Worker

INPUT:
Raw document

OUTPUT:
Extracted document

REQUIRED:
document_id
extraction_status
text

ERROR:
extraction_status = failed
error record created
```

This makes components independently testable.

---

## 31. Privacy and Security Rules

Schemas must not encourage storing sensitive information unnecessarily.

Do not store:

- API keys
- passwords
- authentication tokens
- unnecessary personal information
- raw sensitive values inside logs

If sensitive data is detected, the system should retain only what is necessary for safe auditing and remediation.

---

## 32. Testing Requirements

Every schema must have tests for:

### Valid data

```text
valid record → accepted
```

### Missing required fields

```text
missing field → rejected
```

### Invalid field types

```text
wrong type → rejected
```

### Invalid states

```text
invalid status → rejected
```

### Provenance

```text
approved record without provenance → rejected
```

### Versioning

```text
invalid version → rejected
```

---

## 33. Data Lineage Requirement

The system must eventually be able to answer:

Where did this training example come from?

The expected lineage is:

```text
Training Example
      ↓
Training Dataset
      ↓
Corpus Version
      ↓
Approved Content
      ↓
Content Unit
      ↓
Extracted Document
      ↓
Raw Document
      ↓
Source
```

If this chain cannot be reconstructed, the data pipeline is not considered fully traceable.

---

## 34. Implementation Rule

Do not implement every schema in this document at once.

Start with the minimum schemas required for the current MVP.

Add additional schemas only when the corresponding pipeline capability is implemented.

The implementation should evolve in this order:

```text
Source
  ↓
Raw Document
  ↓
Extracted Document
  ↓
Curation
  ↓
Approved Content
  ↓
Corpus Version
```

Then extend to:

```text
RAG
Training
Evaluation
Model tracking
```

---

## 35. Completion Criteria

This document is considered implemented only when:

```text
[ ] Core identifiers are defined
[ ] Source schema is defined
[ ] Raw document schema is defined
[ ] Extracted document schema is defined
[ ] Content unit schema is defined
[ ] Curation schema is defined
[ ] Provenance is defined
[ ] Deduplication metadata is defined
[ ] Dataset versioning is defined
[ ] RAG data contract is defined
[ ] Training data contract is defined
[ ] Evaluation record is defined
[ ] Error record is defined
[ ] Audit record is defined
[ ] AI decision record is defined
[ ] Schema validation strategy is defined
[ ] Data lineage is defined
[ ] Tests are planned
```

Do not mark a schema as implemented until code and tests verify it.

---

## 36. Claude's Role During Schema Implementation

Claude must:

1. Read `01_PROJECT_REQUIREMENTS.md`.
2. Read the existing architecture documentation.
3. Read this document before implementing schemas.
4. Identify contradictions between documents before coding.
5. Never silently resolve conflicting requirements.
6. Explain the conflict and ask for a decision when necessary.
7. Implement one logical schema at a time.
8. Create tests alongside schema implementation.
9. Verify each schema before moving forward.
10. Avoid creating unnecessary abstractions.
11. Preserve backward compatibility where practical.
12. Keep data lineage intact.
13. Never claim a schema is complete without tests.
14. Update documentation when implementation decisions differ from the planned design.

---

## 37. Stop Condition

Do not automatically continue to the next project stage.

After the data-model design is reviewed:

1. Summarize what was defined.
2. Identify unresolved schema decisions.
3. Identify any conflicts with the architecture.
4. Confirm the MVP schemas that will actually be implemented first.
5. Only then proceed to implementation.
