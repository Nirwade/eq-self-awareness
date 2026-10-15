# AI Data Worker — Project Requirements

## 1. Project Goal

Build a personal AI Data Worker that converts permitted source material into clean, traceable, high-quality datasets for:

- RAG
- Continued pretraining
- Fine-tuning / instruction tuning
- Evaluation
- Future LLM experiments

## 2. Initial Inputs

The system should eventually support:

- PDF
- DOCX
- TXT
- HTML
- CSV
- JSON
- EPUB
- URLs
- Research papers
- Technical documentation
- Other explicitly supported formats

## 3. Initial Output

For every input, the system should produce:

- Preserved original
- Extracted content
- Metadata
- Provenance
- Quality assessment
- Relevance assessment
- Privacy assessment
- Duplicate status
- Processing status
- Audit record

## 4. Required Document States

Every document should eventually have one of:

- RECEIVED
- PROCESSING
- EXTRACTED
- REVIEW
- REJECTED
- APPROVED
- DUPLICATE
- FAILED

## 5. Core Requirements

The system must be:

- Reproducible
- Auditable
- Versioned
- Testable
- Modular
- Cost-aware
- Privacy-aware
- Source-aware
- Maintainable

## 6. Initial Scope

Do NOT begin with:

- Autonomous model retraining
- Automatic model deployment
- Large-scale web crawling
- Production cloud infrastructure

First prove the pipeline on a small controlled dataset.

## 7. Success Definition

The first usable version is complete when one permitted document can move through the complete pipeline and produce a verified, auditable result.
