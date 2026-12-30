# Consolidation (M09, task T-S2-08)

Date: 2026-12-29. Decisions: D-118. Tidying memory: merge repeats, sum up old events, expire temporary things, list faded
ones. **EQ never merges, sums up or erases by itself.** The person confirms each merge and each summary.

## Words
- **Kept memory:** the older of two merged memories. **Copy:** the newer one, archived.
- **Originals:** the memories a summary was made from, archived.

## Code
`src/eq_memory/consolidate.py`, class `Consolidator(search, nli=None, clock=None)`. `search` is a `MemorySearch`. `nli` has
`probabilities(premises, hypotheses)` as `eq_memory.pair_signals.Nli` does (columns contradiction, entailment, neutral);
when it is None the real model is loaded on first use, and if that fails there are no suggestions.
Every changing method takes `actor` and raises `RuleViolation` unless it is `Actor.HUMAN` (`run_due` excepted).

| Method | Does |
|---|---|
| `suggestions() -> list[Suggestion]` | Pairs to offer. `Suggestion(kept_id, copy_id, cosine)`, kept = older. Changes nothing. |
| `merge(kept_id, copy_id, actor) -> int` | Merges, returns a merge id. |
| `refuse(kept_id, copy_id, actor)` | "No": this pair is not offered again. |
| `summarise(ids, text, actor) -> MemoryRecord` | Saves the approved summary of two or more memories. |
| `undo(merge_id, actor)` | Reverses a merge or a summary, within 30 days. |
| `recent() -> list[Merge]` | What can still be undone. `Merge(merge_id, kind, kept_id, other_ids, at)`, kind `merged` or `summary`. |
| `fading() -> list[str]` | Faded, unprotected memory ids. Changes nothing. |
| `run_due(now=None) -> list[str]` | At most once every 24 hours: archives expired unprotected memories; returns their ids. |

**May be offered or merged** only if both are active (not archived, not deleted), same kind, same source type, same start
and end time, neither protected, neither `restricted` nor `dont_raise`, neither held by a Forget or a waiting chat request.
**Offered** also needs: cosine of the two stored vectors >= **0.88** and NLI entailment >= 0.7 in **both** directions, and the
pair not refused. (EXP-05, synthetic test pairs: found 75% of duplicates, 1 of 325 other pairs offered. The setting was
picked after seeing those numbers, so they are not a fresh accuracy claim.) `merge` does not require the pair to have been
offered. `summarise` needs: two or more, each active, unprotected, unrestricted, not `dont_raise`, not held, kind episodic
or semantic (the app only makes semantic ones today), and non-empty text.

## What a merge changes
The kept memory keeps its ID and words and gets a new version (the same words, reason `merged`). The copy stays, with its
words, versions and links, `archived` and `dont_raise`, so it is never brought up. A lineage link `merged` (copy -> kept)
makes the copy's sources count for the kept memory. `undo` puts the copy back as it was and the link stops counting; an
edit made since the merge stays.

## What a summary changes
A new semantic memory, source `ai_inference` (the model drafts, the person approves), with **one** support group holding all
the originals: it rests on all of them. No typed statement is recorded for it, so it never outlives them. The originals are
archived and `dont_raise`. `undo` deletes the summary, and nothing else, and restores the originals. It is refused while the summary has been merged or summed up again: undo that first. A merge needs, and a summary requires all originals to share, one emotional label; the summary carries it. A backup restore that leaves a copy or original without its kept memory or summary is put right at the next open.

## Deleting: the same fact must not stay behind
For every delete route (Forget, `MemorySearch.delete`, `Deletion.delete`, `MemoryService.delete`, expiry purge):
1. Deleting a kept memory or any copy deletes all of them (chains included, while not undone).
2. Deleting a summary deletes its originals too.
3. Deleting an original deletes the summary made from it. The other originals are restored; they are not deleted.
Words, old versions, vectors, the search index and managed backups are cleared for each, as for any deletion. In Forget, all
of these are in the preview and held until confirmed; the person may keep one, as design 27 allows. An undone merge ties
nothing: forgetting one then leaves the other, and no stale link may keep anything alive.

Adding text identical to a copy returns the kept memory.

## The draft
`eq_layer.memory_summary.draft(client, texts) -> str` asks the local model. `unsupported(draft, texts) -> list[str]` lists
numbers and capitalised names in the draft that are in none of the originals; the window shows them as a warning. Nothing is
saved until the person presses Save, and they can edit the draft first.

Tried on made-up notes with the local model (`experiments/memory/consolidation_draft/`): the first instruction added
something untrue in about half of eight examples. The instruction now used, with one worked example, added nothing in
eight unseen examples, but mostly sets the sentences side by side. Eight examples are too few to promise anything.

## Storage
Migration 0017, table `memory_merges`: ids, kind (`merged`, `summary`, `refused`), times, and the copy's earlier status and
flag. No words. Registered in the lineage registry. No new dependency.

## Window
A "Tidy memory" card: suggested merges (both texts, **Merge** / **No**), **Sum up** for ticked memories (draft, warning,
**Save** / **Cancel**), recent merges and summaries with **Undo**, and faded memories with **Forget**. Archived memories are
not in the main list.

## Limits
- Suggestions are guesses; the person reads both texts. About one real repeat in four is missed.
- A summary draft can say something the originals do not; the check catches only numbers and names.
- Expired memories are archived, never erased automatically (M09 step 1 allows either).
- After 30 days a merge or summary cannot be undone; the originals stay archived until forgotten.
- The same fact in two memories that were never merged is still two facts.
