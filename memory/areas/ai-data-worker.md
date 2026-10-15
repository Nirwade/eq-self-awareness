---
name: ai-data-worker
description: Personal AI Data Worker project — domain-agnostic corpus/LLM data pipeline; Phase 0 decisions, MVP scope, Phase 1 tools
sources: [chat]
aliases: [Personal AI Data Worker, AI Data Worker, corpus pipeline, eq-self-awareness]
---

- [stated] Building a Personal AI Data Worker: pipeline turning permitted documents into traceable datasets for RAG, pretraining, fine-tuning and evaluation
- [stated] Pipeline code stays general, but the project's purpose is now Human Behavior AI (previously fully domain-agnostic); dataset format, model, tokenizer and training method not finalized
- [stated] Document precedence: Project Instructions > 01 > 03 > 04 > 05 > 06 > 02 > 07 > 08; precedence never silently resolves conflicts, each contradiction goes to him before files change
- [stated] MVP follows the Project Instructions' MVP, ending at decision → audit record; human approval step and versioned corpus are post-MVP
- [stated] Phase order is a build order; cross-cutting concerns introduced early, hardened later
- [stated] Phase 1 tools: Python 3.12, uv, Git, pytest, ruff; changes need a new recorded decision
- [stated] Decisions are recorded in the Project doc claude/DECISION_LOG.md
- [stated] Uses VS Code as main editor; Homebrew installed; wants a clean project-specific environment, not his existing (venv)/(base) conda environments
- [stated] Data worker is only the first part of a larger long-term project: a personal AI assistant with multi-agent and eventually EQ/self-awareness capabilities
- [stated] Working (not permanent) repo name `eq-self-awareness` at ~/Projects/eq-self-awareness; doesn't want the temporary ai-data-worker name baked into the architecture
- [stated] Python package is `ai_data_worker`, the first component inside the larger eq-self-awareness repo
- [stated] From Phase 1 onward wants "decision just in time": only raise a decision when the next concrete implementation step needs it, fewest options, leave safe items OPEN; priority is building the actual worker, not more setup
- [stated] Repo organization: create folders only when a phase needs them; README.md at root, project docs in docs/ keeping numbered filenames
- [stated] .gitignore ignores root /data/ (private docs) and .env/.env.* (with !.env.example) before any data or secrets exist
- [stated] The pipeline was never the end goal; it is infrastructure for his larger Human Behavior AI project. He is returning to that plan, using a Master Research Specification to define what the pipeline must eventually produce, and wants the research spec finalized before the dataset schema

## Human Behavior AI direction (2026-10-03)
- [stated] Core research question: can an AI build and keep a structured understanding of a person from their experiences and behavior, and use it when reasoning about a new situation; long-term version could move toward AGI
- [stated] Aim: AI that models an individual's behavior, context, history, goals, cognitive/emotional patterns to help with everyday decisions and tasks; targets everyday struggles incl. ADHD, anxiety, overthinking, depression as use-case areas (not diagnosis); possibly useful for older people
- [stated] Idea: transformers mimic outcomes of human intelligence like language; wants them to mimic outcomes of emotional intelligence and predict behavior from experience
- [stated] Knowledge areas: biology/brain, development/evolution, individual mind, social life, EQ (self-awareness, self-regulation, motivation, empathy, social skills, social-emotional learning), decision-making, plus traditional practices like Indian astrology, yoga, mindfulness
- [stated] Wants a dynamic user schema: some fixed fields plus empty/extensible ones the AI fills per user; basic context like age, place, gender, income, status, family
- [stated] Wants connected apps (Gmail, calendar, DoorDash, files, computer, phone apps, AI's own internal computer) with per-action/category permissions under user control; small default model for chat, bigger models for tasks; reframe button; clone-like AI; multi-agent team structure
- [stated] Order of work: research first, then math, then Dataset 1 and schema; pipeline feature work paused except necessary general stages like normalize
- [stated] First user is himself; will go public if it succeeds
- [stated] Memory principle: continual memory consolidation and selective forgetting (Gmail-style junk cleanup); personal info not trained on by default; deletion requests propagate to raw history, memory/RAG, training data, and unlearning/retraining if already trained
- [stated] Filtering and dedup happen before approval
- [stated] Research docs (spec draft, direction draft, raw notes, memory note) are reference sources saved under claude/research/ in the Project; will merge into one final doc later
- [stated] Wants free cloud GPU compute (16–24+ GB VRAM, 32–64 GB RAM) via student or developer accounts for the full worker
- [stated] Mentioned open sources: Open Psychometrics raw data, Open Psychology Data, OpenStax, NOBA, Project Gutenberg, PMC, Wikibooks
