> **Status note, 2026-11-30 (task T-S0-10):** this document is historical. Its figures below were true when it was written and are not kept up to date.
> Current status is generated from the task records and shown on the shared dashboard (see `docs/process/DASHBOARD_SYNC.md`); the approved plan and design are in `docs/design/00_READ_ME_FIRST.md`.

# AI Data Worker — Master Roadmap

## Purpose

This document is the master implementation roadmap for the Personal AI Data Worker.

The project must be developed incrementally.

Do not skip prerequisites.

Do not mark a phase complete merely because code exists.

A phase is complete only when its acceptance criteria have been tested and verified.

---

# PROJECT STATUS

Overall Status: NOT STARTED

Current Phase: Phase 0 — Requirements and Architecture

Current Milestone: Project initialization

Last Verified Milestone: None

Blocked Items: None

---

# STATUS DEFINITIONS

## NOT STARTED

The phase has not begun.

## IN PROGRESS

Implementation or investigation is currently underway.

## BLOCKED

Progress cannot continue because a dependency, decision, technical issue, or missing requirement is unresolved.

## NEEDS REVIEW

Implementation exists but requires human review or validation.

## VERIFIED

The required functionality has been tested and evidence confirms that it works.

## COMPLETE

All acceptance criteria for the phase have been verified and documentation has been updated.

---

# PHASE 0 — REQUIREMENTS AND ARCHITECTURE

Status: NOT STARTED

## Objective

Define exactly what the AI Data Worker should do, how it should work, what its boundaries are, and what the initial MVP will contain.

## Tasks

- [ ] Review project requirements
- [ ] Identify missing requirements
- [ ] Identify conflicting requirements
- [ ] Define MVP
- [ ] Define supported input types
- [ ] Define output states
- [ ] Define data lifecycle
- [ ] Define provenance requirements
- [ ] Define source/license policy
- [ ] Define privacy requirements
- [ ] Define quality requirements
- [ ] Define deduplication requirements
- [ ] Define human-review requirements
- [ ] Define RAG boundary
- [ ] Define training-data boundary
- [ ] Define evaluation requirements
- [ ] Define architecture
- [ ] Record architectural decisions

## Acceptance Criteria

- [ ] Requirements reviewed
- [ ] MVP clearly defined
- [ ] Architecture documented
- [ ] Major design decisions documented
- [ ] Open questions identified
- [ ] No critical architectural ambiguity remains

---

# PHASE 1 — DEVELOPMENT ENVIRONMENT

Status: NOT STARTED

## Objective

Create a reproducible local development environment.

## Tasks

- [ ] Verify Python version
- [ ] Decide environment manager
- [ ] Create isolated environment
- [ ] Initialize project
- [ ] Configure dependency management
- [ ] Configure Git
- [ ] Configure environment variables
- [ ] Create `.env.example`
- [ ] Create `.gitignore`
- [ ] Install initial dependencies
- [ ] Run basic project test

## Acceptance Criteria

A clean environment can be created and the initial project test passes.

---

# PHASE 2 — REPOSITORY AND PROJECT STRUCTURE

Status: NOT STARTED

## Objective

Create a clean modular repository.

## Planned Areas

- source code
- configuration
- tests
- data
- metadata
- scripts
- documentation
- experiments
- logs

## Tasks

- [ ] Create repository
- [ ] Create source structure
- [ ] Create test structure
- [ ] Create configuration structure
- [ ] Create documentation structure
- [ ] Create data directories
- [ ] Add README
- [ ] Add project metadata
- [ ] Verify structure

## Acceptance Criteria

Repository structure exists and basic tests execute successfully.

---

# PHASE 3 — INGESTION

Status: NOT STARTED

## Objective

Safely receive supported documents and sources.

## Initial Inputs

- PDF
- TXT
- DOCX

## Later Inputs

- HTML
- URLs
- CSV
- JSON
- EPUB
- additional formats

## Tasks

- [ ] File detection
- [ ] File type validation
- [ ] File size validation
- [ ] Unique document ID
- [ ] Original-file preservation
- [ ] Ingestion metadata
- [ ] Input validation
- [ ] Error handling
- [ ] Ingestion logging

## Acceptance Criteria

A valid test document can be ingested without modifying the original.

---

# PHASE 4 — DOCUMENT EXTRACTION

Status: NOT STARTED

## Objective

Convert supported documents into structured text while preserving useful document metadata.

## Tasks

- [ ] PDF extraction
- [ ] DOCX extraction
- [ ] TXT extraction
- [ ] Page/section information where available
- [ ] Metadata extraction
- [ ] Extraction error handling
- [ ] Extraction validation
- [ ] Extraction logging

## Acceptance Criteria

Known test documents produce usable extracted text and extraction metadata.

---

# PHASE 5 — NORMALIZATION AND CLEANING

Status: NOT STARTED

## Objective

Convert extracted content into a consistent canonical representation.

## Tasks

- [ ] Encoding normalization
- [ ] Whitespace normalization
- [ ] Line-break handling
- [ ] Boilerplate handling
- [ ] Character cleanup
- [ ] Structural preservation
- [ ] Canonical text format
- [ ] Cleaning tests

## Important Rule

Never modify the original source.

Cleaning operates on derived data.

## Acceptance Criteria

Clean text is reproducible from the extracted source.

---

# PHASE 6 — PROVENANCE

Status: NOT STARTED

## Objective

Make every processed document traceable to its original source.

## Tasks

- [ ] Document ID
- [ ] Source information
- [ ] Ingestion timestamp
- [ ] Content hash
- [ ] Processing version
- [ ] Extraction method
- [ ] Dataset version
- [ ] Decision history

## Acceptance Criteria

Any approved document can be traced back to its original source and processing history.

---

# PHASE 7 — LICENSE / SOURCE POLICY

Status: NOT STARTED

## Objective

Track whether source material is appropriate for the intended use.

## Tasks

- [ ] Define source categories
- [ ] Define permitted sources
- [ ] Define unclear sources
- [ ] Define restricted sources
- [ ] Store license information
- [ ] Store source terms evidence
- [ ] Implement REVIEW state
- [ ] Document limitations

## Acceptance Criteria

The system does not automatically treat every publicly accessible source as training-permitted.

---

# PHASE 8 — LANGUAGE AND QUALITY FILTERING

Status: NOT STARTED

## Objective

Identify documents that are unsuitable because of language, formatting, corruption, or poor quality.

## Checks

- [ ] Empty content
- [ ] Very short content
- [ ] Language
- [ ] Encoding
- [ ] Character distribution
- [ ] Repetition
- [ ] Boilerplate
- [ ] Spam
- [ ] OCR quality
- [ ] Formatting quality

## Acceptance Criteria

Known good and bad test documents are handled correctly.

---

# PHASE 9 — RELEVANCE CLASSIFICATION

Status: NOT STARTED

## Objective

Determine whether content belongs to the intended corpus.

## Tasks

- [ ] Define corpus topics
- [ ] Define relevance criteria
- [ ] Create classification approach
- [ ] Create confidence levels
- [ ] Create REVIEW state
- [ ] Test classification
- [ ] Record decisions

## Acceptance Criteria

Relevant, irrelevant, and ambiguous documents can be distinguished and audited.

---

# PHASE 10 — PII / SENSITIVE-DATA HANDLING

Status: NOT STARTED

## Objective

Detect potentially sensitive information and apply project policy.

## Tasks

- [ ] Define categories
- [ ] Define detection approach
- [ ] Define actions
- [ ] Define REVIEW state
- [ ] Record detected categories
- [ ] Test known examples

## Acceptance Criteria

Potentially sensitive content is detected and handled according to documented policy.

---

# PHASE 11 — EXACT DEDUPLICATION

Status: NOT STARTED

## Objective

Remove exact duplicate content deterministically.

## Tasks

- [ ] Content hashing
- [ ] Hash index
- [ ] Duplicate detection
- [ ] Retained-document policy
- [ ] Duplicate audit record

## Acceptance Criteria

Identical test documents are detected consistently.

---

# PHASE 12 — NEAR-DUPLICATE DETECTION

Status: NOT STARTED

## Objective

Identify substantially similar documents that are not byte-for-byte identical.

## Tasks

- [ ] Select method
- [ ] Define similarity threshold
- [ ] Evaluate false positives
- [ ] Evaluate false negatives
- [ ] Record duplicate relationships
- [ ] Test representative data

## Acceptance Criteria

Near duplicates are identified with documented behavior and acceptable accuracy.

---

# PHASE 13 — QUALITY SCORING

Status: NOT STARTED

## Objective

Create a consistent quality assessment for candidate documents.

## Potential Signals

- readability
- length
- repetition
- structure
- language confidence
- content density
- boilerplate
- extraction quality
- relevance

## Acceptance Criteria

Quality scoring is explainable and reproducible.

---

# PHASE 14 — HUMAN REVIEW AND APPROVAL

Status: NOT STARTED

## Objective

Provide a controlled mechanism for ambiguous cases.

## Tasks

- [ ] Review queue
- [ ] Review status
- [ ] Review reason
- [ ] Human decision
- [ ] Decision timestamp
- [ ] Audit history

## Acceptance Criteria

Ambiguous documents can be reviewed without modifying the original source.

---

# PHASE 15 — DATASET VERSIONING

Status: NOT STARTED

## Objective

Create reproducible dataset versions.

Example:

v0.1
v0.2
v1.0
v1.1

## Tasks

- [ ] Dataset manifest
- [ ] Version identifier
- [ ] Source list
- [ ] Processing version
- [ ] Dataset statistics
- [ ] Change log
- [ ] Reproducibility metadata

## Acceptance Criteria

A previous dataset version can be identified and reproduced.

---

# PHASE 16 — TRAIN / VALIDATION / TEST SPLITTING

Status: NOT STARTED

## Objective

Create evaluation-safe dataset splits.

## Tasks

- [ ] Define split strategy
- [ ] Prevent leakage
- [ ] Detect near duplicates across splits
- [ ] Generate splits
- [ ] Record split seed
- [ ] Record statistics

## Acceptance Criteria

Splits are reproducible and contamination is controlled.

---

# PHASE 17 — RAG PREPARATION

Status: NOT STARTED

## Objective

Prepare approved documents for retrieval-based use.

## Tasks

- [ ] Chunking
- [ ] Metadata preservation
- [ ] Embedding generation
- [ ] Vector storage
- [ ] Retrieval
- [ ] Retrieval evaluation

## Acceptance Criteria

Approved content can be retrieved accurately with source attribution.

---

# PHASE 18 — TOKENIZATION

Status: NOT STARTED

## Objective

Convert approved training text into model-specific tokens.

## Tasks

- [ ] Select model
- [ ] Select tokenizer
- [ ] Validate tokenizer
- [ ] Calculate token statistics
- [ ] Tokenize
- [ ] Validate output

## Important Rule

Keep clean text as the canonical corpus.

Do not make tokenized data the only copy.

---

# PHASE 19 — TRAINING SHARDS

Status: NOT STARTED

## Objective

Prepare training-efficient data shards.

## Tasks

- [ ] Select format
- [ ] Define shard size
- [ ] Generate shards
- [ ] Validate shards
- [ ] Record statistics

## Acceptance Criteria

Training shards can be loaded and validated reproducibly.

---

# PHASE 20 — CONTINUED PRETRAINING PREPARATION

Status: NOT STARTED

## Objective

Prepare corpus data for continued pretraining of an existing model.

## Tasks

- [ ] Select base model
- [ ] Check license
- [ ] Check tokenizer
- [ ] Determine hardware requirements
- [ ] Estimate compute
- [ ] Prepare dataset
- [ ] Define evaluation set
- [ ] Run small experiment

## Acceptance Criteria

A controlled small-scale continued-pretraining experiment can be executed and evaluated.

---

# PHASE 21 — INSTRUCTION-TUNING PREPARATION

Status: NOT STARTED

## Objective

Prepare instruction/input/output datasets where appropriate.

## Tasks

- [ ] Define task
- [ ] Define schema
- [ ] Create examples
- [ ] Validate examples
- [ ] Split dataset
- [ ] Check leakage
- [ ] Evaluate quality

---

# PHASE 22 — QLORA / FINE-TUNING

Status: NOT STARTED

## Objective

Run controlled parameter-efficient fine-tuning experiments.

## Tasks

- [ ] Select compatible model
- [ ] Select training method
- [ ] Configure LoRA/QLoRA
- [ ] Configure hardware
- [ ] Create baseline
- [ ] Train experiment
- [ ] Evaluate
- [ ] Record results

---

# PHASE 23 — EVALUATION

Status: NOT STARTED

## Objective

Evaluate both data and models.

## Tasks

- [ ] Define evaluation objectives
- [ ] Define metrics
- [ ] Create evaluation dataset
- [ ] Baseline model
- [ ] Trained model
- [ ] Compare results
- [ ] Analyze failures

---

# PHASE 24 — EXPERIMENT TRACKING

Status: NOT STARTED

## Objective

Make experiments reproducible.

Track:

- model
- dataset
- tokenizer
- configuration
- hardware
- seed
- hyperparameters
- metrics
- results
- notes

---

# PHASE 25 — RELEASE / VERSION MANAGEMENT

Status: NOT STARTED

## Objective

Control releases of datasets and models.

## Rule

No model becomes the active model merely because training completed.

Use:

TRAIN
→ EVALUATE
→ REVIEW
→ RELEASE

---

# PHASE 26 — AUTOMATION

Status: NOT STARTED

## Objective

Automate repetitive pipeline operations.

Possible automation:

- file watching
- ingestion
- processing
- validation
- review queue
- dataset updates
- scheduled evaluation

Automation must not bypass safety gates.

---

# PHASE 27 — LOGGING / ERROR HANDLING / MONITORING

Status: NOT STARTED

## Objective

Make failures visible and diagnosable.

Track:

- errors
- warnings
- processing time
- document counts
- rejection counts
- duplicate counts
- review counts
- pipeline status

---

# PHASE 28 — DOCUMENTATION

Status: NOT STARTED

## Objective

Keep the implementation understandable and reproducible.

Required documentation:

- README
- architecture
- setup
- usage
- configuration
- data policy
- schemas
- troubleshooting
- experiments
- decisions
- changelog

---

# PHASE 29 — FINAL END-TO-END TEST

Status: NOT STARTED

## Objective

Demonstrate that the complete pipeline works from input to final output.

Test:

- valid document
- invalid document
- duplicate
- near duplicate
- irrelevant document
- low-quality document
- potentially sensitive document
- ambiguous document

## Acceptance Criteria

The complete pipeline produces correct states, audit records, metadata, and dataset outputs.

---

# PHASE 30 — FUTURE IMPROVEMENTS

Status: NOT STARTED

Possible future areas:

- more input formats
- larger-scale web acquisition
- distributed processing
- cloud storage
- cloud GPU training
- advanced quality models
- active learning
- automatic review prioritization
- dataset analytics
- model monitoring
- continuous evaluation

Do not implement future improvements until the core system is stable.
