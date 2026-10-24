# Assessment of existing work (task S1-2)

Date: 2026-10-23. Author: technical lead. Basis: tests, benchmark results and experiment write-ups already in the repository, plus the sprint-1 harness run. Verdicts marked TENTATIVE rest on synthetic data only.

## Verdict by module

| Module | What it does | Evidence | Verdict | Why |
|---|---|---|---|---|
| `ai_data_worker` (MVP-0) | Ingest and extract documents, content-hashed originals | 35 tests; one real PDF extracted | KEEP, FREEZE | Works, but documents are not in any of the four behaviours the paper tests. No further work until after M4. |
| `eq_memory` record store (MVP-1) | Records, versions, evidence links, audit, namespaces, deletion | 24 tests; 1M records in 311 MB; raw-file check that deleted text is gone | KEEP | Enforces the core rules (recall never raises confidence, AI guesses never become user memory, deletion leaves no content). This is the base of the EQ layer. |
| Vector retrieval (MVP-2) | Embeddings, TurboVec with re-ranking, exact fallback, CLI | 17 + 20 tests; recall 0.998 against exact at 100k | KEEP, DEFAULT TO EXACT | At personal scale (thousands of memories) exact search is fast and has no accuracy loss. TurboVec adds a dependency from a small project and solves a scale problem we do not have yet. Keep it behind the interface for later (TENTATIVE: revisit if memory grows past about 100k). |
| Ranking (MVP-3) | Relevance gate, bounded importance and accessibility boost, profiles | 29 tests; EXP-003 | KEEP AS A HYPOTHESIS | Measured only against random importance and ages, where it cannot help; it was shown not to hurt. Whether it helps is unproven until the real evaluation. |
| Tests overall | 146 pass | | KEEP | They prove mechanics. None proves the system gives better answers; that is what the new harness is for. |

## What is missing for the paper (not built)

1. **Write path:** turn a conversation into memories (extraction by the local Llama, with evidence links).
2. **Read path:** put the right memories, with evidence and stated uncertainty, into the prompt.
3. **Conversational correction and forgetting:** "that is wrong" and "forget this" must reach the store.
4. **Outcome learning, emotional understanding, self-monitoring** (milestone M5).
5. **Evaluation at scale:** scenario sets, metrics, and the real-data local track.

## Sprint-1 findings that change how we test (first harness run, local Llama 3.2 3B, 3 sample scenarios)

| Condition | Remember | Correct | Forget | All |
|---|---|---|---|---|
| Llama alone (plain) | fail | fail | pass | 1 of 3 |
| Llama with full history in the prompt | pass | pass | pass | 3 of 3 |

1. **A forget test must prove the fact was known first.** Llama alone "passed" the forget scenario only because it never knew the locker code. A valid forget scenario needs a control question before the forget request that shows the fact was held, and a check afterwards that it is gone.
2. **Full history is a strong baseline on short conversations.** It scored 3 of 3. The EQ layer can only show a benefit where history is long, noisy, contradictory, spread over time, or too big for the context window, and where evidence, uncertainty and deletion matter. The scenario set must be built for that. If it is not, the experiment will report "no difference".

Both points go into Shashi's tasks S1-6 and S1-7.
