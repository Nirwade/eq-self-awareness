> **Status note, 2026-11-30 (task T-S0-10):** this document is historical. Its figures below were true when it was written and are not kept up to date.
> Current status is generated from the task records and shown on the shared dashboard (see `docs/process/DASHBOARD_SYNC.md`); the approved plan and design are in `docs/design/00_READ_ME_FIRST.md`.

# AI Data Worker — Progress Checklist

This document tracks implementation progress.

Do not check an item merely because code was written.

An item should be checked only when the required verification has been completed.

---

# 1. PROJECT FOUNDATION

- [ ] Project requirements finalized
- [ ] MVP defined
- [ ] Architecture reviewed
- [ ] Architecture verified
- [ ] Open questions identified
- [ ] Initial technology choices documented
- [ ] Development constraints documented

---

# 2. DEVELOPMENT ENVIRONMENT

- [ ] Python version verified
- [ ] Environment manager selected
- [ ] Virtual environment created
- [ ] Dependency management configured
- [ ] Git configured
- [ ] `.gitignore` created
- [ ] `.env.example` created
- [ ] Secrets policy configured
- [ ] Basic test passes

---

# 3. REPOSITORY

- [ ] Repository initialized
- [ ] README created
- [ ] Source structure created
- [ ] Test structure created
- [ ] Configuration structure created
- [ ] Data structure created
- [ ] Documentation structure created
- [ ] Initial repository test passes

---

# 4. INGESTION

- [ ] PDF ingestion
- [ ] DOCX ingestion
- [ ] TXT ingestion
- [ ] File validation
- [ ] File size validation
- [ ] Document ID generation
- [ ] Original file preservation
- [ ] Ingestion metadata
- [ ] Ingestion logging
- [ ] Ingestion error handling

---

# 5. EXTRACTION

- [ ] PDF extraction
- [ ] DOCX extraction
- [ ] TXT extraction
- [ ] Metadata extraction
- [ ] Page/section tracking where applicable
- [ ] Extraction validation
- [ ] Extraction error handling
- [ ] Extraction tests

---

# 6. NORMALIZATION

- [ ] Encoding normalization
- [ ] Whitespace normalization
- [ ] Line-break normalization
- [ ] Formatting cleanup
- [ ] Boilerplate handling
- [ ] Canonical text representation
- [ ] Normalization tests

---

# 7. PROVENANCE

- [ ] Source metadata
- [ ] Document IDs
- [ ] Content hashes
- [ ] Processing version
- [ ] Dataset version
- [ ] Processing history
- [ ] Provenance tests

---

# 8. SOURCE / LICENSE POLICY

- [ ] Source categories defined
- [ ] License metadata schema
- [ ] REVIEW state
- [ ] Restricted-source handling
- [ ] Source evidence tracking
- [ ] Policy documentation

---

# 9. LANGUAGE / QUALITY

- [ ] Language detection
- [ ] Empty-document detection
- [ ] Short-document detection
- [ ] Repetition detection
- [ ] Encoding checks
- [ ] OCR-quality handling
- [ ] Boilerplate detection
- [ ] Spam/low-quality handling
- [ ] Quality tests

---

# 10. RELEVANCE

- [ ] Corpus objective defined
- [ ] Relevance criteria defined
- [ ] Classification implemented
- [ ] Confidence handling
- [ ] REVIEW state
- [ ] Relevance tests

---

# 11. PRIVACY / PII

- [ ] PII categories defined
- [ ] Detection approach selected
- [ ] PII status field implemented
- [ ] Review workflow
- [ ] Redaction policy
- [ ] PII test cases
- [ ] Audit logging

---

# 12. EXACT DEDUPLICATION

- [ ] Hashing implemented
- [ ] Hash index
- [ ] Duplicate detection
- [ ] Duplicate status
- [ ] Duplicate audit record
- [ ] Tests

---

# 13. NEAR DEDUPLICATION

- [ ] Method selected
- [ ] Similarity representation selected
- [ ] Threshold defined
- [ ] False-positive testing
- [ ] False-negative testing
- [ ] Duplicate relationship tracking

---

# 14. QUALITY SCORING

- [ ] Quality signals defined
- [ ] Scoring approach selected
- [ ] Score stored
- [ ] Reason stored
- [ ] Thresholds defined
- [ ] Tests completed

---

# 15. HUMAN REVIEW

- [ ] Review queue
- [ ] Review state
- [ ] Review reason
- [ ] Human decision
- [ ] Timestamp
- [ ] Audit trail
- [ ] Review tests

---

# 16. DATASET VERSIONING

- [ ] Dataset manifest
- [ ] Version identifier
- [ ] Dataset statistics
- [ ] Change tracking
- [ ] Reproducibility test
- [ ] Version documentation

---

# 17. DATA SPLITTING

- [ ] Split strategy defined
- [ ] Train split
- [ ] Validation split
- [ ] Test split
- [ ] Seed recorded
- [ ] Leakage checks
- [ ] Duplicate checks across splits

---

# 18. RAG

- [ ] Chunking strategy
- [ ] Metadata preservation
- [ ] Embedding model selected
- [ ] Vector storage selected
- [ ] Retrieval implemented
- [ ] Source attribution
- [ ] Retrieval evaluation
- [ ] RAG end-to-end test

---

# 19. TOKENIZATION

- [ ] Base model selected
- [ ] Tokenizer selected
- [ ] Token statistics
- [ ] Tokenization pipeline
- [ ] Tokenized-data validation
- [ ] Reproducibility test

---

# 20. TRAINING SHARDS

- [ ] Format selected
- [ ] Shard strategy selected
- [ ] Shards generated
- [ ] Shards validated
- [ ] Statistics recorded

---

# 21. CONTINUED PRETRAINING

- [ ] Model selected
- [ ] Model license checked
- [ ] Hardware requirements checked
- [ ] Dataset prepared
- [ ] Evaluation set prepared
- [ ] Small experiment completed
- [ ] Results recorded

---

# 22. INSTRUCTION TUNING

- [ ] Task defined
- [ ] Dataset schema defined
- [ ] Examples created
- [ ] Examples validated
- [ ] Train/validation/test split
- [ ] Leakage checks
- [ ] Evaluation

---

# 23. QLORA / FINE-TUNING

- [ ] Model selected
- [ ] Training method selected
- [ ] Hardware checked
- [ ] Baseline established
- [ ] Training configuration
- [ ] Training completed
- [ ] Evaluation completed
- [ ] Results documented

---

# 24. EVALUATION

- [ ] Evaluation objectives
- [ ] Metrics
- [ ] Evaluation dataset
- [ ] Baseline
- [ ] Trained model
- [ ] Comparison
- [ ] Failure analysis

---

# 25. EXPERIMENT TRACKING

- [ ] Dataset versions recorded
- [ ] Model versions recorded
- [ ] Tokenizer versions recorded
- [ ] Hyperparameters recorded
- [ ] Hardware recorded
- [ ] Seeds recorded
- [ ] Metrics recorded
- [ ] Results reproducible

---

# 26. AUTOMATION

- [ ] Pipeline orchestration
- [ ] File watching or trigger mechanism
- [ ] Automated processing
- [ ] Review queue automation
- [ ] Scheduled operations
- [ ] Error recovery
- [ ] Automation tests

---

# 27. LOGGING / MONITORING

- [ ] Structured logging
- [ ] Error logging
- [ ] Processing statistics
- [ ] Pipeline status
- [ ] Failure reporting
- [ ] Monitoring strategy

---

# 28. DOCUMENTATION

- [ ] README
- [ ] Setup guide
- [ ] Architecture
- [ ] Data policy
- [ ] Schema
- [ ] Usage guide
- [ ] Troubleshooting
- [ ] Decision log
- [ ] Changelog
- [ ] Experiment documentation

---

# 29. END-TO-END TEST

- [ ] Good document
- [ ] Invalid document
- [ ] Duplicate document
- [ ] Near duplicate
- [ ] Irrelevant document
- [ ] Low-quality document
- [ ] Potentially sensitive document
- [ ] Ambiguous document
- [ ] Full pipeline execution
- [ ] Audit record verification
- [ ] Dataset output verification

---

# 30. FINAL RELEASE

- [ ] All critical tests pass
- [ ] Documentation updated
- [ ] Architecture matches implementation
- [ ] Configuration documented
- [ ] Reproducibility verified
- [ ] No known critical errors
- [ ] Final end-to-end test passes

---

# CURRENT STATUS

Current Phase:

Phase 0 — Requirements and Architecture

Current Task:

Project setup

Overall Completion:

0%

Last Verified Item:

None
