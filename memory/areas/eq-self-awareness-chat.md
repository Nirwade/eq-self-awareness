---
name: eq-self-awareness-chat
description: What the long eq-self-awareness working chat established (Oct 2026) — project direction, how Shashi wants Claude to work, decisions D-025 to D-051, research progress, repo state and open items. Read before continuing the research or the build.
sources: [cowork]
aliases: [Human Behavior AI, eq-self-awareness, AI Data Worker, Personal AI Data Worker]
---

# eq-self-awareness — memory rebuilt from the working chat

Written on 2026-10-15 from the chat in which this work happened. The claude.ai Project memory could not be read from the linked session, so this file was rebuilt from the conversation itself rather than copied. The full reasoning behind every decision is in `docs/context/claude/DECISION_LOG.md`; this file is the short version.

## What the project is

The repo `~/Projects/eq-self-awareness` (Python package `ai_data_worker`) started as a personal AI Data Worker: a pipeline that turns permitted documents into traceable datasets. The pipeline was never the end goal. It is infrastructure for a larger Human Behavior AI: a personal AI that models one person's behavior, history, goals, emotions and relationships and gives personalized, emotionally aware guidance. Shashi is the first user; it may go public later (D-025, D-027). The order of work is research first, then the math, then Dataset 1, then back to the pipeline (D-026). Pipeline work is paused except for general stages every dataset needs, such as normalize (D-028).

## How Shashi wants Claude to work

Lead rather than ask what to do next, but flag important decisions and uncertainties for his approval. Do tasks directly with the available tools (the linked Mac, Chrome) instead of asking him to run commands, unless it is genuinely impossible. Verify facts and never claim something is done without evidence. Use plain, simple English with confidence tags, challenge assumptions, and put the uncomfortable point first. Write notes as human paragraphs. Never use the phrases "Great question", "You're absolutely right", "That makes a lot of sense", "Absolutely" or "Definitely".

## Pipeline state

Ingest and extract work: content-addressed raw storage under `data/raw/<sha256><ext>` (read-only), append-only JSONL registries, a pluggable extractor table, per-method outputs under `data/extracted/<id>/<method>-v<version>.txt`, and an `extraction_id` for lineage. Tools are uv, Python 3.12, pytest, ruff and pypdf. 35 tests pass and ruff is clean (commit 69e46d2). The Robert Greene PDF in `data/` is copyrighted and is kept only as a local extraction test, never for any dataset (D-035). Normalize is the next pipeline stage when building resumes.

## Decisions taken in the chat (D-025 to D-051)

Research documents are reference sources, to be merged into one final document later (D-029). Filtering and deduplication happen before approval (D-030). Memory follows consolidation and selective forgetting, personal data is not used for training by default, and a deletion request reaches every layer, including retraining if needed (D-031). Copyrighted books are learned from through his own notes, not copied (D-032). Belief practices such as astrology, yoga and mindfulness are included as knowledge with evidence labels (D-033). "Consciousness" here means awareness of self and of others, not a fixed prompt (D-034).

The person model: a feedback loop with ratings (D-036), a social world of circles (D-037), memory types and time (D-038), emotion as an inference rather than a fact (D-039), the decision environment (D-040), silence meaning "unknown", never a signal (D-041), identity as a versioned model that changes over time (D-042), and other people handled through a relationship model with temporary inferences, two evidence labels, lifetimes and sensitivity rules (D-043).

From the research: every belief stays linked to its evidence and weakens or is flagged when that evidence goes (D-044). Facts and feelings are stored separately, and guidance draws on psychology, counseling and mindfulness (D-045). The AI may make internal, evidence-based assessments, but it does not reveal diagnoses, under four safeguards: they are temporary, restricted, inspectable on request and reviewed before any public release (D-045a, D-045b). A weak-evidence check exists but is off by default (D-046). Learning, forgetting, relearning and consolidation use fast memory, slow learning and a scheduled sleep step, with EWC to be considered (D-047). Five memory rules: recall never raises confidence, important memories have a floor, AI suggestions are not stored as the user's memories, a "don't bring this up" flag exists, and contradicted memories are updated with their history kept (D-048). Memories carry emotional labels (D-049). Memories he has moved past are archived, flagged "don't bring this up" and linked to the lesson learned (D-050). Reappraisal and acceptance come before pushing thoughts away (D-051).

## Research progress

The plan is in `docs/context/claude/research/RESEARCH_ROADMAP.md` (v0.3), with a six-stage build: (1) an evidence-linked memory store, (2) strength, fading and retrieval, (3) outcome learning, (4) a scheduled sleep consolidation, (5) slow learning with adapters, replay and EWC, which needs a GPU, and (6) the weak-evidence check plus guidance with a safety boundary. Deep dive 1 (impression formation) and deep dive 2 (memory over time) are done, with his own notes. Deep dive 14 (the math of learning and forgetting) is drafted. Its key proposal is two separate numbers per memory: accessibility, which changes with use and time, and confidence, which changes only with evidence. It is waiting on his approval of five decisions (two numbers per memory; fading in real hours with a floor; a daily idle-time sleep job plus a manual run; importance suggested by the AI, protected by rules and overridable by him; and starting values d = 0.5, equal weights, a small η and a floor, all tuned by testing) and on his notes for its three questions. After that come topics 3 to 13.

## Open items

Approve deep dive 14's decisions and write his notes for it. Review the roadmap's topic order (he deferred this). Research free GPU compute (16–24 GB VRAM) through student or developer accounts before stage 5. Design crisis and distress handling before any public release. Make the include/exclude list for belief practices. The Amodio paper is paywalled and was skipped. OpenStax is CC BY-NC-SA 4.0, not CC BY.

## Repo layout (as of 2026-10-15)

Project documents live in `docs/context/`: 01 to 08 (converted from RTF to Markdown) and `claude/` (the decision log and research notes, the only copies kept up to date). `memory/` holds this memory. `CLAUDE.md` at the root is his own file and is left untracked.
