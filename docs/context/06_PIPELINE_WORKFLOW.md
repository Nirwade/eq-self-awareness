# 06 — PIPELINE WORKFLOW

## 1. Purpose

This document defines the complete workflow of the Personal AI Data Worker.

It describes how the system moves data from an initial input such as a PDF, document, or permitted URL through extraction, cleaning, validation, filtering, deduplication, review, dataset versioning, and preparation for downstream use.

The workflow must be reproducible, observable, versioned, and safe.

The system must preserve the original source and maintain lineage from the original input to every derived dataset or training artifact.

---

## 2. Core Workflow

The overall workflow is:

```text
INPUT
  ↓
SOURCE REGISTRATION
  ↓
RAW DATA PRESERVATION
  ↓
VALIDATION
  ↓
EXTRACTION
  ↓
NORMALIZATION
  ↓
LANGUAGE DETECTION
  ↓
QUALITY FILTERING
  ↓
RELEVANCE FILTERING
  ↓
LICENSE / PROVENANCE CHECK
  ↓
PII / SENSITIVE-DATA CHECK
  ↓
EXACT DEDUPLICATION
  ↓
NEAR-DUPLICATE DETECTION
  ↓
CONTENT UNIT CREATION / CHUNKING
  ↓
AI + RULE-BASED ASSESSMENT
  ↓
HUMAN REVIEW WHEN REQUIRED
  ↓
APPROVAL / REJECTION
  ↓
CORPUS VERSION
  ↓
   ┌─────────────────────┬────────────────────────┐
   ↓                     ↓                        ↓
  RAG              TRAINING DATA             EVALUATION
   ↓                     ↓                        ↓
Chunks + metadata   Train/Val/Test          Evaluation sets
   ↓                 preparation                 ↓
Embeddings              ↓                        ↓
Vector store       Tokenization/shards           ↓
   ↓                     ↓                        ↓
RAG evaluation      Training candidate       Model evaluation
   └─────────────────────┴────────────────────────┘
                         ↓
                  VERIFIED RELEASE
```

The system must not automatically treat every uploaded source as training data.

---

## 3. Pipeline Principles

The workflow follows these principles:

1. Preserve the original source.
2. Never overwrite raw source data.
3. Keep raw, extracted, cleaned, approved, and derived data separate.
4. Record provenance for every important transformation.
5. Separate deterministic processing from AI-based decisions.
6. Make AI decisions traceable and reviewable.
7. Use human review for ambiguous or high-impact decisions.
8. Make every stage retryable and preferably idempotent.
9. Never silently delete source material.
10. Never silently change an approved corpus.
11. Version datasets and corpus releases.
12. Record failures instead of hiding them.
13. Do not claim a stage is complete without verification.
14. Do not automatically release a newly trained model.
15. Keep the RAG and training-data branches separate even when they use the same approved source.

---

# 4. Stage 1 — Input Intake

The system accepts permitted inputs such as:

- PDF files
- DOCX files
- TXT files
- Markdown files
- HTML files
- permitted URLs
- future supported source types

Each input receives a unique source identifier.

The system must immediately record:

- source ID
- source type
- original filename when applicable
- source URL when applicable
- ingestion timestamp
- file size when applicable
- content hash when applicable
- user/source metadata
- initial processing status

The input should not move directly into the approved corpus.

---

# 5. Stage 2 — Source Registration

Before processing the content, create a source record.

The source record connects the original input to everything created later.

Example lineage:

```text
source_id
   ↓
raw_document_id
   ↓
extracted_document_id
   ↓
content_unit_id
   ↓
curation_decision
   ↓
corpus_version
   ↓
RAG/training artifact
```

This lineage must remain available after downstream processing.

---

# 6. Stage 3 — Raw Data Preservation

The original source must be stored before transformation.

For example:

```text
raw/
├── pdf/
├── docx/
├── txt/
└── web/
```

For URLs, preserve the fetched raw representation when permitted and technically possible.

The system should record:

- original content
- retrieval timestamp
- source URL
- HTTP-related metadata when available
- content hash
- retrieval status
- extraction status
- provenance information

Raw data is immutable.

If processing fails later, the raw source must still be available for retry.

---

# 7. Stage 4 — Validation

Validate the input before expensive processing.

Validation may include:

- file exists
- file can be opened
- supported format
- file is not corrupted
- reasonable file size
- URL is syntactically valid
- permitted source
- content is actually retrievable
- encoding can be interpreted

Invalid inputs should receive an explicit failure or rejection status.

Example:

```text
RECEIVED
  ↓
VALIDATED
```

or:

```text
RECEIVED
  ↓
VALIDATION_FAILED
```

A validation failure must include a reason.

---

# 8. Stage 5 — Extraction

Convert the source into machine-processable content.

Examples:

### PDF

```text
PDF
 ↓
text extraction
 ↓
page-aware extracted document
```

If normal extraction fails and OCR is appropriate:

```text
PDF
 ↓
extraction failure
 ↓
OCR
 ↓
OCR text
```

The system must record the extraction method.

For PDFs, preserve useful structural information such as:

- page number
- headings when detectable
- paragraphs
- tables when possible
- extraction confidence/status

### DOCX

Extract:

- paragraphs
- headings
- lists
- tables
- useful document metadata

### TXT / Markdown

Preserve the original text and normalize it into the canonical representation.

### URL

A permitted URL should follow:

```text
URL
 ↓
source/provenance check
 ↓
fetch
 ↓
raw HTML
 ↓
main-content extraction
 ↓
clean document
```

Do not treat navigation menus, advertisements, repeated site elements, or unrelated page content as primary document content.

---

# 9. Stage 6 — Normalization

Normalize extracted content without destroying meaning.

Typical operations:

- normalize line endings
- normalize whitespace
- remove extraction artifacts
- normalize obvious encoding issues
- remove repeated headers/footers when confidently identified
- preserve meaningful paragraph boundaries
- preserve headings where possible

Do not aggressively rewrite content during normalization.

The canonical cleaned content should remain traceable to the extracted source.

---

# 10. Stage 7 — Language Detection

Determine the language of the extracted content.

Record:

- detected language
- detection confidence when available
- language-processing status

Possible outcomes:

```text
LANGUAGE_ACCEPTED
LANGUAGE_REJECTED
LANGUAGE_UNCERTAIN
```

Uncertain language cases may be routed to human review depending on project rules.

Do not silently discard uncertain content.

---

# 11. Stage 8 — Quality Filtering

Evaluate whether the content is technically usable.

Possible checks include:

- minimum meaningful text length
- excessive repetition
- malformed extraction
- OCR corruption
- extremely high symbol/noise ratio
- spam-like content
- boilerplate-heavy content
- broken encoding
- duplicate pages
- incomplete documents

Quality filtering should produce a structured assessment rather than simply deleting content.

Example:

```text
quality_score
quality_flags
quality_decision
quality_reason
```

---

# 12. Stage 9 — Relevance Filtering

Determine whether the content belongs in the intended corpus.

Relevance can be evaluated using:

- deterministic rules
- metadata
- keyword/topic rules
- embeddings
- an LLM
- a combination of these methods

The system must record:

- relevance decision
- score/confidence when applicable
- reason
- evaluator/version
- timestamp

AI relevance decisions must be distinguishable from deterministic rules.

---

# 13. Stage 10 — License and Provenance Check

Before approving content for downstream use, record its provenance.

Important fields may include:

- source URL
- author/publisher when available
- retrieval date
- license information when available
- usage restrictions
- provenance status
- notes
- review status

The system must not assume that content found online is automatically permitted for model training.

If licensing or usage rights are unclear and the decision matters, route the item to human review rather than inventing a conclusion.

---

# 14. Stage 11 — PII and Sensitive-Data Check

Evaluate content for personally identifiable or sensitive information according to the project's defined policy.

Possible outcomes:

```text
CLEAR
FLAGGED
REDACTION_REQUIRED
REVIEW_REQUIRED
REJECTED
```

The system should record:

- detection method
- detected category
- confidence
- location when safely recordable
- action taken
- reviewer/agent
- timestamp

Do not expose sensitive content unnecessarily in logs.

---

# 15. Stage 12 — Exact Deduplication

Exact duplicates should be detected deterministically.

A normalized content hash can be used to identify identical content.

Example:

```text
normalized_content
       ↓
SHA-256
       ↓
content_hash
```

If the same content appears multiple times:

- retain provenance for each source
- select one canonical content record
- link duplicate records to the canonical record
- do not destroy provenance

Example:

```text
Source A ─┐
          ├──> Canonical Content
Source B ─┘
```

---

# 16. Stage 13 — Near-Duplicate Detection

Near duplicates require a different process.

Potential methods:

- normalized similarity
- token-based similarity
- MinHash/LSH
- embeddings
- other similarity methods

Near-duplicate detection should not automatically delete content unless the rule is explicitly defined and verified.

Possible outcomes:

```text
NOT_DUPLICATE
POSSIBLE_DUPLICATE
DUPLICATE
REVIEW_REQUIRED
```

Keep the relationship between related documents.

---

# 17. Stage 14 — Content Units and Chunking

After content has passed the required filtering stages, convert documents into reusable content units.

A content unit may be:

- paragraph
- section
- page
- chunk
- structured record
- other project-defined unit

The canonical document should remain separate from downstream chunks.

Example:

```text
Document
   ↓
Section
   ↓
Chunk
```

Each chunk must preserve a reference to its parent document.

For RAG, chunking may be optimized for retrieval.

For training, chunking may follow different rules.

Do not assume the same chunking strategy is optimal for every downstream use.

---

# 18. Stage 15 — AI Assessment

AI-based workers may evaluate content for tasks such as:

- relevance
- quality
- classification
- topic labeling
- document summaries
- metadata enrichment
- duplicate suspicion
- training suitability

Every AI decision must record enough information to reproduce or audit the decision.

At minimum, record:

- decision
- reason
- model/provider
- model version when available
- prompt/version identifier when appropriate
- timestamp
- input record ID
- confidence when applicable

AI decisions are assessments, not unquestionable truth.

---

# 19. Stage 16 — Human Review

Human review is required when automated processing cannot safely make the decision.

Examples:

- unclear license
- ambiguous relevance
- uncertain PII handling
- suspicious duplicate
- unusual extraction
- conflicting AI assessments
- high-value content requiring confirmation
- policy-sensitive cases

Possible review states:

```text
REVIEW_REQUIRED
IN_REVIEW
APPROVED
REJECTED
APPROVED_WITH_CHANGES
```

Human decisions should be recorded separately from AI decisions.

---

# 20. Stage 17 — Final Approval

Only approved content can enter the approved corpus.

Example:

```text
candidate
   ↓
all required checks passed
   ↓
approved
```

or:

```text
candidate
   ↓
failed required check
   ↓
rejected
```

Rejected content should remain available for audit when appropriate.

Do not silently remove rejected records from the system.

---

# 21. Stage 18 — Corpus Versioning

Approved content is grouped into a versioned corpus.

Example:

```text
corpus/
├── v1.0/
├── v1.1/
├── v1.2/
└── v2.0/
```

Each corpus version should record:

- version ID
- creation timestamp
- source records included
- content records included
- processing pipeline version
- schema version
- filtering configuration
- model versions used for AI assessments
- changes from previous version
- approval status

A corpus version should be reproducible from its recorded inputs and configuration.

---

# 22. RAG Branch

Approved content can be prepared for retrieval-augmented generation.

Typical flow:

```text
Approved Corpus
      ↓
Document Selection
      ↓
Chunking
      ↓
Metadata Attachment
      ↓
Embedding Generation
      ↓
Vector Index
      ↓
Retrieval Evaluation
      ↓
RAG System
```

Each chunk should retain:

- source ID
- document ID
- chunk ID
- position/order
- metadata
- corpus version
- provenance

The vector index must be traceable back to the corpus version that produced it.

---

# 23. Training-Data Branch

Approved content may also be prepared for model training.

Possible flow:

```text
Approved Corpus
      ↓
Training Eligibility Check
      ↓
Dataset Construction
      ↓
Leakage / Contamination Checks
      ↓
Train / Validation / Test Split
      ↓
Tokenizer Processing
      ↓
Sharding
      ↓
Training Candidate
```

The training branch must not automatically include every approved document.

Training eligibility can depend on:

- intended training objective
- domain relevance
- quality
- licensing/provenance
- duplication
- evaluation requirements
- contamination/leakage risk

---

# 24. Evaluation Branch

Evaluation data should be managed separately from training data when appropriate.

Avoid accidental overlap between:

```text
training
validation
test
evaluation
```

Evaluation sets should be protected from unintended training contamination.

Evaluation records should include:

- dataset version
- task
- expected behavior
- metrics
- model/version
- evaluation configuration
- results
- timestamp

---

# 25. Training and Model Release

Training is a downstream process.

The workflow is:

```text
Corpus Version
      ↓
Training Dataset
      ↓
Training Configuration
      ↓
Training Run
      ↓
Model Artifact
      ↓
Evaluation
      ↓
Release Decision
```

The system must never assume that a successful training run means the model is ready for release.

Model release requires explicit evaluation and verification.

---

# 26. State Machine

The system should use explicit processing states.

A simplified state model:

```text
RECEIVED
   ↓
VALIDATED
   ↓
EXTRACTED
   ↓
NORMALIZED
   ↓
ASSESSED
   ↓
REVIEW_REQUIRED ──→ IN_REVIEW
   ↓                    ↓
FILTERED            APPROVED
   ↓                    ↓
DEDUPLICATED       CORPUS_VERSION
   ↓                    ↓
READY              RAG / TRAINING / EVALUATION
```

Failure states can occur at any stage:

```text
FAILED
RETRY_PENDING
PERMANENTLY_FAILED
```

Every transition should have a recorded reason.

---

# 27. Deterministic vs AI Processing

The system must clearly separate these categories.

## Deterministic processing

Prefer code for:

- file copying
- hashing
- file validation
- schema validation
- exact deduplication
- version creation
- dataset splitting
- metadata storage
- status transitions
- logging
- reproducibility checks

## AI-assisted processing

Use AI where it provides useful judgment, such as:

- semantic relevance
- topic classification
- quality assessment
- ambiguous document interpretation
- metadata enrichment
- semantic duplicate detection

The system should not use an LLM when a simple deterministic rule is sufficient.

---

# 28. Idempotency and Retry

Pipeline stages should be safe to retry.

For example:

```text
source_id + stage + configuration_version
```

can identify a processing attempt.

If a stage has already completed successfully with the same inputs and configuration, the system should avoid unnecessary duplicate work.

Failures should include:

- stage
- error type
- message
- input ID
- timestamp
- retry count
- stack trace/log reference when appropriate

---

# 29. Observability

The system must provide visibility into pipeline behavior.

Track at least:

- number of sources received
- number successfully extracted
- extraction failures
- quality rejection rate
- relevance rejection rate
- PII flags
- exact duplicates
- near duplicates
- human-review count
- approval count
- rejection count
- corpus version size
- processing time
- AI API usage/cost when applicable
- failures by stage

These metrics should help identify pipeline problems and unexpected dataset changes.

---

# 30. Security and Privacy

The pipeline must protect:

- source files
- API keys
- credentials
- private documents
- PII
- logs containing sensitive information
- model artifacts when private

Secrets must not be stored directly in source code or committed to Git.

Logs should avoid unnecessarily reproducing sensitive document content.

---

# 31. Resource-Aware Execution

The pipeline should support local development first and allow heavier workloads to move to cloud resources later.

Local processing is preferred for:

- development
- schema validation
- small files
- deterministic processing
- lightweight extraction
- small-model experiments

Cloud resources may be used for:

- large-scale processing
- large embedding jobs
- large model inference
- model training
- long-running workloads

Moving a workload to the cloud must not break provenance or reproducibility.

---

# 32. Human Approval Gates

The system should use explicit approval gates.

Recommended gates:

### Gate 1 — Source approval

Is the source permitted and traceable?

### Gate 2 — Content approval

Is the extracted content usable and relevant?

### Gate 3 — Corpus approval

Is the candidate corpus version ready for downstream use?

### Gate 4 — Training approval

Is the training dataset appropriate for the intended training run?

### Gate 5 — Model release approval

Did the resulting model pass required evaluation?

No gate should be bypassed silently.

---

# 33. MVP Workflow

The first implementation should be intentionally small.

The MVP should support:

```text
PDF / TXT
   ↓
Source Registration
   ↓
Raw Preservation
   ↓
Text Extraction
   ↓
Normalization
   ↓
Basic Quality Checks
   ↓
Basic Metadata
   ↓
Exact Deduplication
   ↓
Human Approval
   ↓
Versioned Corpus
```

The MVP does not need to implement every AI worker immediately.

The purpose of the MVP is to prove that the core data lineage and processing architecture work correctly.

---

# 34. Later Workflow Expansion

After the MVP is verified, add capabilities incrementally:

1. DOCX support
2. URL ingestion
3. stronger quality scoring
4. relevance worker
5. provenance/license workflow
6. PII detection
7. near-duplicate detection
8. automated human-review queue
9. RAG preparation
10. embeddings/vector database
11. training-data preparation
12. evaluation pipeline
13. model training
14. model registry/release workflow
15. monitoring and automated dataset updates

Each addition must be tested before moving to the next stage.

---

# 35. Testing Strategy

Each pipeline stage should have tests.

Examples:

### Intake tests

- valid file accepted
- unsupported file rejected
- duplicate source detected

### Extraction tests

- known PDF produces expected text
- corrupted file fails clearly
- extraction method recorded

### Normalization tests

- whitespace normalized
- meaningful structure preserved

### Deduplication tests

- identical content detected
- distinct content remains separate
- provenance preserved

### Versioning tests

- corpus version reproducible
- version changes recorded
- previous versions remain unchanged

### End-to-end test

Use a small known input set and verify:

```text
input
 ↓
raw
 ↓
extracted
 ↓
cleaned
 ↓
approved
 ↓
corpus version
```

Every stage should produce the expected records and lineage.

---

# 36. Reproducibility Requirements

A corpus or dataset should be reproducible from:

```text
source records
+
processing code version
+
schema version
+
configuration
+
AI model versions
+
prompts/configuration where relevant
+
filtering rules
```

If a result cannot be explained from recorded inputs and configuration, the pipeline is not considered fully reproducible.

---

# 37. Important Safety Rules

The system must never:

- automatically treat all web content as training-permitted
- overwrite raw sources
- silently discard failed documents
- silently remove duplicates without preserving provenance
- hide processing errors
- use an LLM as the only source of truth for critical decisions
- automatically release a trained model
- claim successful processing without verification
- mix evaluation data into training data without explicit approval
- destroy previous corpus versions

---

# 38. Completion Criteria for the Workflow Design

This document is complete when the implementation team can answer:

- What happens when a PDF arrives?
- What happens when a URL arrives?
- Where is the original source stored?
- How is provenance tracked?
- How is extraction handled?
- How is quality assessed?
- How is relevance assessed?
- How is PII handled?
- How are duplicates handled?
- When does human review happen?
- How is content approved?
- How is a corpus version created?
- How does approved data become RAG data?
- How does approved data become training data?
- How is evaluation data protected?
- How are failures retried?
- How are decisions audited?
- How is reproducibility maintained?
- How is model release separated from model training?

---

# 39. Claude Implementation Behavior

When implementing this workflow, Claude should:

1. Work through one stage at a time.
2. Explain what the stage does before implementing it.
3. Create or modify only the files required for the current stage.
4. Give one terminal command at a time when the user needs to run commands.
5. Wait for the result before giving the next command.
6. Verify each implementation step.
7. Stop when an error requires investigation.
8. Never assume a command succeeded.
9. Never claim a feature is complete without testing it.
10. Keep the architecture and data schemas consistent with the previous project documents.
11. Update documentation when implementation decisions change the design.
12. Preserve backward compatibility where practical.
13. Record important implementation decisions.

---

# 40. Final Workflow Rule

The complete system should follow:

```text
INGEST
  ↓
PRESERVE
  ↓
EXTRACT
  ↓
NORMALIZE
  ↓
VALIDATE
  ↓
FILTER
  ↓
ASSESS
  ↓
REVIEW
  ↓
APPROVE
  ↓
VERSION
  ↓
PREPARE
  ↓
EVALUATE
  ↓
TRAIN / USE
  ↓
VERIFY
  ↓
RELEASE
```

The central rule is:

> **Data must become more trustworthy at each stage, while its original source and complete lineage remain recoverable.**

The project should begin with a small verified MVP and expand only after each stage is tested.
