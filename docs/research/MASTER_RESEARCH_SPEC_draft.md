MASTER RESEARCH SPECIFICATION

Human-Behavior-Aware Personal AI + Continuous Data / Learning Pipeline

Working research specification — NOT the final dataset schema

0. Document Status and Rules

This document organizes the collected research/idea material and agreements. It is not the final dataset schema.

Do not give Claude the final schema until the research and design steps below have been reviewed.

Preserve important ideas; separate agreed principles, candidate directions, and unresolved questions.

Do not silently fill gaps or convert open research questions into implementation decisions.

Proceed one major design area at a time, with verification before implementation.

1. Core Vision

The intended system is an AI that models an individual user's behavior, context, history, goals, cognitive/emotional patterns, preferences, relationships, and changing circumstances to provide personalized assistance with everyday decisions and tasks.

The long-term vision is a highly capable personal AI whose behavior is informed by accumulated user history and a broad model of human behavior. The collected notes describe the ultimate version as potentially moving toward AGI-like generality; AGI itself remains a future research goal, not an assumed present capability.

2. Primary User Problem

Help people with everyday tasks, time management, organization, follow-through, overthinking, and related daily difficulties.

The system should understand the person before giving advice instead of responding only to the latest sentence.

Example: “I keep missing small tasks...” should be interpreted using relevant history, patterns, context, goals, and current state.

The notes identify ADHD, anxiety, chronic overthinking, depression, and ordinary day-to-day struggles as important use-case areas. These are research/use-case areas, not permission to diagnose.

Potential usefulness for older people who need guidance.

3. Core Requirement: Context + History Before Judgment

A major requirement is that the model should understand user history before making a recommendation or judgment.

Current request/event
      +
Relevant history
      +
Goals and constraints
      +
Past behavior patterns
      +
Current context
      +
Preferences
      +
Cognitive/emotional signals
      +
Recent outcomes
      ↓
Contextual interpretation
      ↓
Personalized response / recommendation / action

History is more than replaying the entire chat transcript; it should eventually become structured, retrievable knowledge about the individual.

History is needed to learn patterns/acquire knowledge, but unwanted or junk information should eventually be cleared.

Information that may be important to recollect should be retained in memory.

The exact memory formation, retention, retrieval, and forgetting algorithm remains open research.

4. Human-Behavior Research Framework

4.1 Biological / “Hardware”

Neuroscience and biology

Brain structures and neural mechanisms

Neurons, neurotransmitters, hormones

Brain/body relationships

Physiological reactions

Sleep and its relationship to behavior and memory

Computational neuroscience as a possible bridge to mathematical models

4.2 Developmental / Evolutionary “Operating System”

Evolutionary psychology

Development from infancy through old age

Survival-related behavior and adaptation

Developmental changes affecting cognition and behavior

4.3 Individual Cognitive / Personality “Software”

Attention

Memory

Learning

Reasoning and problem solving

Perception

Language

Cognitive biases

Cognitive dissonance

Defense mechanisms

Personality

Emotion

Decision-making

Motivation

Intelligence and creativity

Psychological disorders as a knowledge area

Behavioral psychology

4.4 Social / Behavioral Network

Social psychology

Relationships and interpersonal behavior

Family, friends, partners and other social relationships

Culture and social context

Different countries, religions, communities and norms

Group behavior, conformity, persuasion, authority, tribalism and incentives

Behavioral economics

5. Emotional Intelligence / EQ

Self-awareness — recognizing emotions, causes, effects on thoughts and behavior.

Self-regulation/self-management — managing impulses and reactive behavior and adapting to stress or changing circumstances.

Motivation — internal drive, persistence, optimism and resilience.

Empathy — sensing and understanding other people's emotions, needs and concerns.

Social skills/social awareness — communication, relationship management, conflict handling and social cues.

Social-emotional learning and self-management.

6. Capabilities the AI Should Eventually Model

Attention

Memory

Learning

Reasoning and problem solving

Decision-making

Emotion

Personality

Social psychology

Consciousness/awareness as a research question

Language and communication style

Intelligence and creativity

Behavioral psychology

Planning

Curiosity

Generalization

Self-monitoring

Adaptation

Continual learning

These are target research capabilities. The specification should not assume today's LLMs possess human-like consciousness or genuine introspection.

7. Dynamic User Representation

The user wants an extensible/dynamic schema. Initial parameters can be defined, but fields may remain empty, unknown, unavailable, or not yet inferred. The system should be able to discover additional patterns for each individual rather than forcing every person into one fixed personality structure.

Potential basic context mentioned: age, location, gender, income, status, family.

Empty/null/unknown must be distinguishable from false or negative values.

Stable attributes, temporary states, observed behaviors, inferred traits and hypotheses should be distinct.

New attributes should be addable without redesigning the entire system.

Inferred characteristics should retain evidence/provenance and remain revisable.

8. Memory and Forgetting

Short-term conversational context

Long-term user memory

Historical behavioral events

Patterns inferred from repeated events

Goals and preferences

Relationships and relevant people

Past outcomes of recommendations/actions

Explicitly remembered user facts

Stale/unwanted information

Retention and forgetting decisions

Memory confidence/evidence/recency

Distinguishing observed facts from model-generated inferences

9. Multimodal Input

Text

Speech/audio

Images

Video

Screen content

Code

Sensor or other structured data

The conceptual flow is multimodal input → AI interpretation → text/image/audio/action. Files may contain visual structure, tables, screenshots and page context that should not necessarily be flattened into plain text.

10. Tools, Applications and Permissions

Potential access to authorized email, calendar, delivery/order applications, files, folders and other systems.

Connected applications can provide contextual events such as appointments, cancellations, interview outcomes and other life events.

The AI may suggest alternatives/workarounds and hand control back to the user.

File/folder access should be permissioned.

Actions such as clicking, starting/stopping or modifying things should be individually or category-based permissioned.

The user retains control over allowed actions.

11. Interaction Model

Normal conversation and task execution should be treated as different workloads.

A smaller/default model may handle ordinary conversation when appropriate; heavier models can be reserved for tasks requiring tools or deeper computation.

A “reframe” capability was proposed.

A long-term concept is a personalized clone-like AI that knows the user's work, knowledge, relationships, preferences and history and can suggest what may work for that individual.

12. Continuous Learning Architecture

New information should not automatically trigger model retraining every time.

New information
      ↓
AI Data Worker
      ↓
Approved / versioned corpus
      ├──→ RAG / Memory → immediate use
      └──→ periodic training candidate
                    ↓
             continued training
                    ↓
                evaluation
                    ↓
             model/adaptor update

RAG/memory for fast-changing and user-specific information

Continued pretraining for deeper domain adaptation

Instruction/SFT for desired behavior from input→desired-output examples

LoRA/QLoRA/PEFT as candidate efficient adaptation methods

Catastrophic forgetting as a key continual-learning concern

Training completion and evaluation completion must remain separate

Model replacement/release requires explicit evaluation and approval

13. Self-Supervised Learning Direction

Continued language-model pretraining can use raw text because the next-token objective supplies the learning target.

Other capabilities may use self-supervised signals from sequences, context, outcomes, relationships, temporal patterns or multimodal correspondence.

The exact self-supervised objectives for human behavior are an open research task.

Therefore the pipeline should preserve rich structured evidence instead of flattening everything into plain text too early.

14. Different Learning Objectives Need Different Data

Continued-pretraining corpus: canonical cleaned text or model-compatible content.

Instruction/SFT data: instruction + input + desired output, with provenance and quality information.

Behavioral/user-history data: structured events, observations, context, outcomes and temporal relationships.

Evaluation data: protected from training contamination.

RAG data: approved chunks + metadata + provenance + embeddings derived from canonical content.

Future multimodal training data: aligned image/audio/video and structured annotations where appropriate.

The exact final dataset format is intentionally undecided.

15. Canonical vs Derived Data

Canonical: original PDF/HTML, approved clean text, source metadata and provenance.

Derived: chunks, embeddings, tokenized shards, quality scores, LLM classifications, training datasets and evaluation outputs.

Derived artifacts should be regenerable from canonical inputs when practical.

Do not overwrite one stage with another.

Every training example must remain traceable back to its source.

16. End-to-End Pipeline

INPUT
 ↓ SOURCE REGISTRATION
 ↓ RAW PRESERVATION
 ↓ VALIDATION
 ↓ EXTRACTION
 ↓ NORMALIZATION
 ↓ LANGUAGE DETECTION
 ↓ QUALITY FILTERING
 ↓ RELEVANCE FILTERING
 ↓ LICENSE / PROVENANCE CHECK
 ↓ PII / SENSITIVE-DATA CHECK
 ↓ EXACT DEDUPLICATION
 ↓ NEAR-DUPLICATE DETECTION
 ↓ CONTENT UNITS / CHUNKING
 ↓ AI + RULE-BASED ASSESSMENT
 ↓ HUMAN REVIEW WHEN REQUIRED
 ↓ APPROVAL / REJECTION
 ↓ CORPUS VERSION
 ├──→ RAG / MEMORY
 ├──→ TRAINING DATA
 └──→ EVALUATION

17. Extraction and Normalization

Preserve useful structure: pages, headings, paragraphs, tables, captions and metadata where possible.

Extraction and normalization are separate stages.

Extraction should not silently rewrite content.

Normalization can normalize line endings/whitespace and remove extraction artifacts without destroying meaning.

Meaningful paragraph and heading boundaries should be preserved.

Boilerplate removal should be conservative and traceable.

The PDF extractor is a current method, not a permanent identity of the pipeline.

Multiple extraction methods must coexist without overwriting each other.

Future methods may include ordinary text extraction, layout-oriented extraction, OCR for scanned PDFs and specialized table extraction.

The original source remains canonical.

18. Licensing / Provenance Boundary

Technical processability and downstream training permission are separate concepts.

Publicly accessible content is not automatically training-permitted.

Unknown licensing stays “unknown”; the system must not guess.

Track source URL, author/publisher, retrieval date, license/usage terms, provenance status, notes and review status when available.

Unclear or restrictive rights should route to review rather than silently enter training.

Local extraction can be useful for testing while downstream RAG/training eligibility is separately controlled.

Do not try to solve rights problems by finding loopholes; use permitted/licensed/open/user-owned sources and explicit review.

19. Privacy and Sensitive Data

Protect private documents, credentials, API keys, PII and sensitive logs.

Use structured privacy outcomes such as clear, flagged, review required, redaction required or rejected.

Do not reproduce sensitive values unnecessarily in logs.

User history requires explicit retention, deletion, access-control and consent rules.

20. Deterministic vs AI Processing

Prefer deterministic code for file handling, hashing, validation, schema validation, exact deduplication, versioning, splitting, metadata storage, status transitions, logging and reproducibility.

Use AI where semantic judgment is useful: relevance, topic classification, quality assessment, ambiguous interpretation, metadata enrichment, semantic duplicate detection and training suitability.

Do not use an LLM when a deterministic rule is sufficient.

AI decisions must record model/provider, version, prompt/configuration when relevant, input ID, decision, reason and confidence when applicable.

AI confidence is not guaranteed correctness.

21. Human-in-the-Loop and Cross-Model Verification

Human review for unclear licensing, ambiguous relevance, uncertain PII handling, suspicious duplicates, unusual extraction, conflicting AI assessments and major corpus changes.

Using two different LLMs to monitor each other was proposed as a verification pattern; it is not yet a finalized architecture.

A second model is not automatically correct because it disagrees with the first.

Build the smallest practical MVP, validate it, and use human-in-the-loop controls to reduce hallucination and silent errors.

22. Dynamic Schema — Working Direction

Stable profile
 + Current state
 + Historical events
 + Observed patterns
 + Inferred traits / hypotheses
 + Goals / preferences
 + Relationships
 + Environmental context
 + Outcome history
 + Memory metadata
 + Evidence / provenance / confidence
        ↓
Dynamic user representation

Some fields may be empty.

Some fields may be unknown.

Some attributes may only become available after repeated observations.

New pattern categories may be discovered later.

Model guesses must not become permanent user facts.

Schema evolution must be versioned.

23. Candidate Behavioral Dimensions — NOT FINAL SCHEMA

Identity/context

Goals and priorities

Time and schedule context

Task history

Task initiation

Task completion

Task delay/avoidance

Repeated missed tasks

Temporal patterns

Energy/sleep-related context

Explicit emotional state

Motivation

Attention/distraction context

Decision context

Past choices and outcomes

Preferences

Relationships/social context

Environmental constraints

Observed behavioral patterns

Inferred hypotheses

Confidence/evidence

Recency/persistence

User corrections

Successful vs unsuccessful recommendations

Memory retention/forgetting status

24. Mathematical / Algorithmic Research — Deferred

Mathematical derivations and algorithms are important, but they should be developed after the raw research material and target learning problem are organized.

User-state representation

Temporal behavior modeling

Memory formation/retrieval/forgetting

Pattern detection

Context weighting

Recency/importance weighting

Confidence and uncertainty

Behavior prediction

Goal/task prioritization

Recommendation selection

Outcome/reward modeling

Reinforcement learning where appropriate

Self-supervised objectives

Continual learning

Catastrophic-forgetting mitigation

Multimodal representation learning

Evaluation of personalized advice

Causal vs correlational reasoning

25. Human-Behavior Research Roadmap

Foundations: scientific method, conditioning, major frameworks and psychology vocabulary.

Biological foundations: behavioral neuroscience, brain/body connection, evolutionary psychology, stress and neuroplasticity.

Individual mind: cognitive psychology, memory, attention, biases, personality and abnormal psychology.

Social network: social psychology, group behavior, culture, persuasion and behavioral economics.

Use open educational and peer-reviewed/open literature where legally available.

26. Research Data Sources Mentioned

Open Psychometrics raw data: openpsychometrics.org/_rawdata/

Open Psychology Data: openpsychologydata.metajnl.com/

Other open-access psychology/neuroscience/behavioral sources to be evaluated later for license, quality, relevance and research value.

No source should be added to the training corpus merely because it is discoverable online.

27. Corpus Architecture

Sources → Raw → Extracted → Candidates → Approved → Corpus Versions
                                                ├→ RAG / Memory
                                                ├→ Training candidates
                                                └→ Evaluation

Keep source/license records.

Keep raw inputs immutable.

Keep extracted/cleaned content separate from originals.

Keep approved corpus versions immutable after release.

Keep tokenized/training artifacts derived from canonical corpus versions.

28. Versioning and Reproducibility

Dataset/corpus versions are immutable after release.

Corrections/new approved data create new versions.

Major scope/schema/filtering/source-policy/preprocessing changes create major versions.

Reproducibility requires source records, code version, schema version, configuration, AI model versions, relevant prompts and filtering rules.

Every important artifact retains enough lineage to reconstruct its origin.

29. Processing States

RECEIVED → VALIDATED → EXTRACTED → NORMALIZED → ASSESSED
                     ↓
             REVIEW_REQUIRED → IN_REVIEW → APPROVED
                     ↓
                 FILTERED → DEDUPLICATED → READY
                                      ↓
                              CORPUS_VERSION
                                      ↓
                              RAG / TRAINING / EVALUATION
Failure states: FAILED / RETRY_PENDING / PERMANENTLY_FAILED

Invalid transitions should be rejected and every transition should have a recorded reason.

30. Training / RAG / Evaluation Separation

RAG: approved content → chunks → metadata → embeddings → vector index → retrieval evaluation.

Training: approved content → eligibility → dataset construction → leakage/contamination checks → train/validation/test → tokenizer → shards → training candidate.

Evaluation data must be protected from unintended training contamination.

A successful training command is not proof of model quality.

Model release requires evaluation and verification.

31. Non-Goals at This Stage

Do not finalize the exact JSON schema yet.

Do not finalize the exact training objective yet.

Do not invent equations before reviewing the remaining raw material.

Do not assume one fixed personality taxonomy is sufficient.

Do not assume every user attribute should be inferred.

Do not automatically retrain on every new input.

Do not automatically release newly trained models.

Do not silently turn unclear-rights material into training data.

Do not treat model-generated psychological interpretations as diagnoses.

32. Agreed Next Steps

Organize the collected raw material into the master research specification.

Review the specification section by section.

Identify missing concepts, contradictions and unresolved questions.

Study relevant human-behavior, psychology, neuroscience, continual-learning, memory and multimodal literature.

Define what the model is actually expected to learn.

Design the user-history and behavior representation.

Design learning objectives and mathematical framework.

Only then finalize dataset schema(s).

Only then define exact pipeline transformations.

Only then give Claude the final implementation requirements.

Implement the smallest practical MVP and verify each stage.

33. Claude Implementation Contract — Later

Read project requirements, architecture, current data model and this specification before changing the pipeline.

Identify contradictions instead of silently resolving them.

Work one logical stage at a time.

Explain the stage before implementation.

Give one terminal command at a time and wait for its result.

Never claim sandbox verification as Mac verification.

Never claim completion without tests.

Create tests alongside implementation.

Preserve backward compatibility and lineage where practical.

Record important implementation decisions.

Stop when an error needs investigation.

Do not automatically continue after a design change.

When the final schema is approved, modify the pipeline to fit it rather than forcing the research concept into the existing schema.

34. Open Research Questions

What exactly should the model learn: knowledge, behavior, reasoning patterns, user adaptation, or multiple objectives?

What belongs in model parameters versus RAG/memory?

What is the correct representation of user history?

How should history be summarized without losing temporal structure?

How should memory decide what to retain, update, merge, downgrade or forget?

How should the system distinguish observation, inference, hypothesis and user-confirmed fact?

Which human-behavior theories have enough empirical support for computational modeling?

Which psychological constructs can be represented quantitatively without oversimplification?

How should uncertainty be represented mathematically?

What self-supervised signals can be extracted from everyday behavior?

How should temporal causality be handled?

How should advice effectiveness be evaluated?

How should personalized advice be evaluated across different users?

How should multimodal evidence be aligned?

Which information belongs in continued pretraining versus SFT versus structured behavioral data?

What retention/deletion rules are required for user history?

How should the system avoid reinforcing incorrect assumptions about a user?

35. Final Working Principle

The pipeline is not the final intelligence. It is the data, provenance, memory, and learning infrastructure that allows the future system to learn without losing source context, user history, quality information, uncertainty, or the ability to reproduce and evaluate what it learned.

The next task is not “pick a JSON schema.” The next task is to understand the target learning problem deeply enough that the schema, algorithms, memory system, training objectives and pipeline transformations follow from the research.

36. Source Basis

Collected pasted markdown research/idea notes covering EQ, human behavior, AI architecture, multimodal AI, continual learning, psychology and the personal AI vision.

05_DATA_MODEL_AND_SCHEMAS.md — data contracts, provenance, lineage, curation, RAG/training/evaluation records, validation, versioning and implementation behavior.

06_PIPELINE_WORKFLOW.md — ingestion, extraction, normalization, filtering, review, corpus versioning, RAG/training/evaluation branches, testing, reproducibility and safety.

User's explicit requirements: history must inform judgments; the schema should be extensible/dynamic; the dataset format should not be finalized until research is organized; mathematics/algorithms come later.

Items marked as candidates, open questions, or future directions are intentionally not treated as final requirements.

Extension — Model/agent behavior: A smaller/default model may handle ordinary conversation when appropriate; heavier models can be reserved for tasks requiring tools or deeper computation. Models should also behave as AI agents when appropriate, performing authorized tasks for the user.

Extension — EQ capability: The system should be able to identify and model relevant EQ-related patterns in individual humans from evidence over time, rather than only knowing the concepts abstractly