# EQ project specification

Named by the EQ plan ("docs/PROJECT_SPECIFICATION.md: complete system purpose, architecture, mechanisms, memory lifecycle, identity, relationships, reasoning, emotional understanding, learning, forgetting, safety, integrations and evaluation"). This page states each topic briefly and links to the design pack, which holds the detail. The original plan (`docs/source/EQ_PLAN_ORIGINAL.md`) remains the source of truth; every requirement is traced in `docs/design/07_REQUIREMENTS_REGISTER.md`. Approved by Shashi: pending (task T-S0-11).

## Purpose
A layer between a person and a local language model: it remembers one person with evidence, understands the moment with stated uncertainty, knows its own limits, learns from what actually happens, and acts only with permission. Success is measured by the same model with and without the layer (`docs/design/01_VISION.md`, EXP-13).

## Architecture
Two planes: the EQ product (modules M01 to M36) and the project execution system that builds it. Layers, modules, messages and walkthroughs: `docs/design/02_ARCHITECTURE.md`. Data and database integrity: `03_DATA_AND_SCHEMAS.md`, `08_DB_INTEGRITY_REVIEW.md`.

## Mechanisms
Typed signals on a bus, independent modules, explicit message contracts, weighted graph activation, delta-rule outcome learning, evidence-checked replies. Executable algorithm specifications with worked examples: `docs/design/09_ALGORITHM_SPECS.md`.

## Memory lifecycle
Create, retrieve, reinforce or update, weaken, expire, archive, delete; ACT-R based ranking; expiry checked at read time; original conversation text kept for a limited, changeable period (default 90 days) while memories keep their own lifecycle (D-076): `04_TECHNICAL_DESIGN_TIER1.md` (M06 to M10), `08_DB_INTEGRITY_REVIEW.md` section 6.

## Identity
Three layers (stable, evolving, current), every claim versioned with evidence and confidence, never overwritten; a temporary state never becomes identity without sustained evidence: M11 in `04_TECHNICAL_DESIGN_TIER1.md`, `09_ALGORITHM_SPECS.md` section 9.

## Relationships
A personal graph of people, goals, events, emotions and behaviours with independent-evidence rules so a guess cannot strengthen itself: M21 in `04b_TECHNICAL_DESIGN_TIER2_3.md`, `09_ALGORITHM_SPECS.md` section 8.

## Reasoning
Decision engine over outcome-learned action values with bounded exploration; verification with five separate checks; a local second model that can only flag: M19, M20, `09_ALGORITHM_SPECS.md` sections 5 and 6.

## Emotional understanding
Evidence-based affect estimates in plain bands, user-reported kept apart from AI-inferred, always correctable; self-awareness as five connected steps (Observe, Recognize, Analyze, Evaluate, Adjust): M12, M13.

## Learning
Memory learning now, behavioural profile as patterns emerge, model training last and only locally on approved data (D-079); experiments decide every harder method: `06_EXPERIMENTS.md`, `11_EXPERIMENT_PROTOCOL.md`.

## Forgetting
Deletion reaches every system-managed layer, survives a crash, and is swept; the limits of what can be proven are stated: M09, M10, `08_DB_INTEGRITY_REVIEW.md` sections 7 to 10.

## Safety
Gate on every input and output, human-reviewed crisis wording, independent review before any public use (D-087), crisis resources verified and never invented (D-077, D-082): `09_ALGORITHM_SPECS.md` section 7, `13_CRISIS_RESOURCE_SERVICE.md`.

## Integrations
Connectors start at no access with separate permissions, exact preview and confirmation before anything goes to an external AI service (D-080, D-083); data never leaves the Mac by default (D-074): `10_SECURITY_PRIVACY.md`.

## Evaluation
Ablation on synthetic scenarios, then a local real-data track run by Shashi; sample-size reasoning, split rules, blind scoring and reproducibility: `11_EXPERIMENT_PROTOCOL.md`; progress and evidence are on the shared dashboard (`docs/process/DASHBOARD_SYNC.md`).
