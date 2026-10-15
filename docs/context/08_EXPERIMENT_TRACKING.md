# AI Data Worker — Experiment Tracking

## Purpose

This document defines how experiments involving datasets, models, training, fine-tuning, RAG, and evaluation should be recorded.

The goal is reproducibility.

An experiment should be understandable and repeatable later.

---

# Experiment Template

## Experiment ID

Example:

EXP-001

## Date

YYYY-MM-DD

## Objective

What question are we trying to answer?

---

## Hypothesis

What do we expect to happen?

---

## Dataset

### Dataset Name

Name of dataset.

### Dataset Version

Example:

v1.0

### Dataset Size

Record:

- document count
- token count
- approximate size

### Dataset Composition

Describe important sources/categories.

---

## Data Processing

Record:

- processing version
- filtering configuration
- deduplication method
- quality thresholds
- relevance criteria
- split strategy

---

## Model

### Model Name

Exact model identifier.

### Model Version

When applicable.

### Model License

Record relevant licensing information.

---

## Tokenizer

Record:

- tokenizer name
- tokenizer version
- configuration

---

## Training Method

Possible values:

- Continued Pretraining
- LoRA
- QLoRA
- Instruction Tuning
- Other

---

## Quantization

Record:

- none
- 4-bit
- 8-bit
- other

When applicable.

---

## Hardware

Record:

- machine
- CPU
- GPU
- memory
- storage
- cloud provider when applicable

---

## Software Environment

Record:

- Python version
- framework versions
- key dependency versions
- operating system

---

## Hyperparameters

Record relevant parameters.

Examples:

- learning rate
- batch size
- gradient accumulation
- epochs
- steps
- warmup
- optimizer
- scheduler
- sequence length
- LoRA rank
- LoRA alpha
- dropout

Only record parameters actually used.

---

## Random Seed

Record when applicable.

---

## Training Duration

Record:

- start time
- end time
- duration

---

# Evaluation

## Evaluation Dataset

Identify exact evaluation dataset/version.

## Metrics

Record all relevant metrics.

## Baseline

Record baseline model and results.

## Experimental Model

Record experimental results.

## Comparison

Describe the observed difference without overstating conclusions.

---

# Results

Record:

- successful/failed
- metrics
- qualitative observations
- failure cases
- unexpected behavior

---

# Analysis

Explain:

- what happened
- possible reasons
- limitations
- evidence
- uncertainty

Do not present speculation as established fact.

---

# Decision

Possible decisions:

- continue
- repeat
- modify dataset
- modify training
- reject experiment
- promote model
- investigate further

---

# Reproducibility

An experiment should provide enough information to reproduce it.

Required information:

- code version
- dataset version
- model
- tokenizer
- configuration
- environment
- hardware
- random seed
- training parameters

---

# Experiment Records

No experiments have been completed yet.

---

# Important Rule

Do not compare experiments unless differences in:

- dataset
- model
- tokenizer
- training configuration
- evaluation set

are known.

If multiple variables changed simultaneously, explicitly state that causal attribution is limited.
