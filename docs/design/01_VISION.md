# Level 1: Vision

## What EQ is, in one paragraph
EQ is a layer that sits between a person and a language model. The language model on its own forgets, guesses, and sounds sure when it should not. EQ gives it five things: a **memory** of one person that can be corrected and deleted; an **evidence-based sense of how that person is doing**; **awareness of its own confidence and limits**; the ability to **learn from what actually happened** after its advice; and a **safe way to act** in the person's apps. The test of success is simple: the same Llama model, with and without EQ, answered on the same scenarios, and EQ is measurably better.

## The loop that defines it (everything in this pack serves this loop)
```
 listen -> remember -> understand the moment -> advise -> watch what happens -> learn -> (repeat)
```
- **Listen:** text first; voice, images, files later.
- **Remember:** store what matters, with evidence; expire, merge, correct, delete.
- **Understand the moment:** how is the person likely feeling, why, and how might that colour their thinking.
- **Advise:** use their history and goals, say how sure it is, avoid diagnosing.
- **Watch what happens:** record what the person did and whether it worked.
- **Learn:** update the person model, the memory and the advice rules. Retrain a model only when evidence says it will help.

## What EQ is not
- Not a therapist. No diagnosis. Points to human help in serious distress.
- Not a model trained from scratch. It is a layer over an existing model.
- Not consciousness. "Self-aware" means measurable: it tracks its own confidence, mistakes and limits.
- Not everything at once. The plan is large; stages and experiments decide what gets built (file 05, 06).

## How each part of your plan becomes code

| Your plan says | Where it lands (module ids from file 02) | First working version | How we will know it works |
|---|---|---|---|
| Human-centered intelligence: personality, memory, emotions, behavior | M06 memory store, M11 person model, M13 affect, M12 self-awareness | Memory (built) + three-layer person model with evidence-backed claims | EXP-03, EXP-13 |
| Self-awareness | M12 five-step pipeline (Observe, Recognize, Analyze, Evaluate, Adjust) | Rule-and-lexicon version, then an LLM-assisted version | EXP-01, EXP-02, EXP-13 |
| Self-regulation | M14 reframe and pause support | Opt-in "reframe" with a fixed four-step reappraisal script | EXP-17 |
| Motivation | M15 goals, progress, persistence, time-as-currency | Goal records linked to outcomes; urgency x value score | EXP-23 |
| Empathy | M16 perspective support | The user's own account of other people, labelled as theirs | EXP-13 (rubric item) |
| Social skills | M17 style adaptation and relationship-aware drafting | Style profile from feedback; drafts need approval | EXP-13 |
| Brain-inspired architecture: signals, relationships, message passing | M01 core (signals, links, bus), M21 graph with spreading activation | Typed signals on a bus; weighted graph | EXP-07, EXP-08 |
| Personal knowledge graph | M21 | Nodes and edges in SQLite, spreading-activation retrieval | EXP-07, EXP-08, EXP-09 |
| Temporal GNNs | M31 | Only after the graph baseline exists; likely rejected at personal scale | EXP-18 |
| Behavioral learning | M11, M18 | Patterns promoted only after repeated evidence | EXP-03 |
| Continual learning | M09 consolidation, M18 outcome learning, M30 training | Memory learning now; behavioural profile next; model training last | EXP-10, EXP-19 |
| Self-improvement | M32 autoresearch loop | Teaching experiment on a tiny model first | EXP-25 |
| Model training | M30 SFT, LoRA, replay data | Gated: consent, deletion, evaluation first | EXP-19 |
| Multimodal input | M29 | Speech-to-text first; images later | EXP-20 |
| RAG | M07 retrieval (built), M23 bulk RAG, M22 knowledge base | Bulk-input detector + chunk ranker | EXP-16 |
| Agents | M26 orchestrator, M27 agents | Project task system first, product agents later | EXP-22 |
| Tools and computer interaction | M28 connectors with permission broker | Read-only connectors, then suggest, then execute | permission tests |
| Decision-making and outcome evaluation | M18, M19 | Recommend, record action, capture outcome, evaluate | EXP-10, EXP-11 |
| Feedback loops | M18 dual reward, prediction error | Delta-rule learning on action values | EXP-10, EXP-11 |
| Hybrid quantum-classical experiments | M33 (isolated, never imported by the product) | Q1 done (negative). Q1b, Q1c to be scored under rules set in advance | EXP-21 |

## Three promises we can test
1. **Remember, correct, forget** works end to end, through the model, with evidence.
2. **Advice reflects the individual**, not just general knowledge, and states its uncertainty.
3. **It improves from outcomes** without ever training on a person's data unless they approved it.

## Scope tiers (so the plan stays finishable)
- **Tier 1 (paper and demo):** M01 to M13, M18, M19, M20 (verification), M02 (safety). Stages S0 to S4.
- **Tier 2 (cost, context, structure):** M21 graph, M23 to M26. Stages S5 to S6.
- **Tier 3 (gated by evidence and consent):** M28 to M33 and training. Stage S7.
