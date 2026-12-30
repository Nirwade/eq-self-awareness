# Idea: context-dependent memory retrieval (hippocampus and prefrontal cortex)

Date: 2026-12-30. Source: a note from Shashi. Status: **idea, not designed or built**.
[NOT VERIFIED] The neuroscience below is as Shashi gave it, citing pmc.ncbi.nlm.nih.gov and two other sources. No
links were given and no paper has been read or checked here.

## Shashi's note

"A useful model is hippocampal–prefrontal context-dependent memory retrieval.

- The hippocampus helps organize memories with their associated context.
- The prefrontal cortex helps select memories relevant to the current goal and suppress context-inappropriate
  memories.
- Contextual inference helps resolve ambiguity when the current situation is unclear."

This is an inspiration for EQ's memory architecture, and for the problem that EQ must guess whether a message is
asking for advice.

## How it might map onto EQ (Claude's reading, not tested)

| Idea | EQ today | Possible next step |
|---|---|---|
| Memories stored with their context | Source, time and lineage are stored; the situation they were said in is mostly not | Store a small context tag per memory (topic, what the person was doing) |
| Pick what fits the current goal, hold back what does not | Search by meaning, plus limits on use (design 31) | Work out the goal of the conversation and use it as the `purpose` |
| Infer from context when unclear | The advice guess reads **one sentence** and keeps the memory out when unsure (design 31) | Read the last few turns as well, so "where do I work?" after a request for job tips counts as advice |

Any such change must be tried against made-up conversations with a fixed pass mark before it replaces the word rule,
and must still keep the memory out when unsure.
