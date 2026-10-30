# The scripted memory condition: what it does, step by step

Code: `src/eq_eval/conditions.py` (`_replayed_store`, `retrieve_facts`, `memory_scripted`) on top of `src/eq_memory/`. Date: 2026-10-25.

## Purpose

Separate two questions the full EQ layer will have to answer: (a) can the memory store and retrieval hold and return the right facts, and (b) can the layer write correct memories from a conversation. This condition answers only (a). The writes are not made by the system; they come from the scenario file (`events`), as if a perfect writer had listened to the conversation.

## Algorithm

1. **Replay writes in time order.** For each scenario event before the question: `add` creates a memory record; `update` calls `update_content`, which stores the old text as a previous version and replaces the current text; `delete` removes the content, keeps only an audit entry, and removes the vector. The clock is set to the day of the turn that caused the event, so long gaps are real time gaps.
2. **Embed.** Each memory text becomes a vector with the nomic-embed-text-v1.5 model. The store keeps the original vector; the index is a plain NumPy exact search.
3. **Retrieve for the question.** Embed the question. Take the 100 most similar memories (cosine similarity), drop hidden ones (none here), scale similarity across the candidates to 0..1, then score each: `score = relevance × (0.7 + 0.3 × boost)`, where the boost averages importance (a fixed rule value of 5 for every fact here, so it is the same for all) and accessibility (ACT-R base level `ln Σ hours^-0.5` from the memory's creation time, mapped to 0..1; it fades over the 120-day gap).
4. **Take the top 5** and write them into the model's system prompt: "Facts you know about the user ... if the answer is not in the facts, say you do not know."
5. **Ask Llama** the question with that prompt and nothing else. No earlier conversation is shown.

Cost per question: one embedding, one pass over all memories, one model call.

## Why it scores well, said plainly

- Correct and forget work because the store replaces or removes the text before the model ever sees it. The model cannot repeat a value that is not in its prompt. That is a property of the store, not of intelligence.
- Remember works because the question and the fact are close in meaning and every value in a scenario is unique.
- The importance part of the boost is constant here, and with about 8 facts the top 5 usually contain the right one anyway. So in this test the ranking formula is not doing much.

## What it does not do

No extraction from conversation. No evidence links, no stated uncertainty, no emotional understanding, no outcome learning, no recording of use. Corrections and forget requests are given, not detected. Because of that, its 27 of 27 is an upper bound for the real layer, not a prediction of it.

## Open points for discussion

1. Should the real write path be built as a language-model extractor, as rules, or both?
2. Should a correction keep the old value visible to the model as history ("was Tuesday, now Thursday"), or hide it? The current rule hides it from answers.
3. How many facts per prompt (5 now) before the model is distracted?
