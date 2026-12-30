# Limits on how memories are used (T-S3-09, design 27 section 7)

Date: 2026-12-30. Shashi chose on 2026-12-30: in chat, an advice limit is lifted when the person asks about the thing
directly ("Answer direct questions").

## What a limit is

A **standing rule**: a subject (words) and one or more uses: `raise` (bring it up), `advice`, `training`. It may be
made from a picked memory (the subject is then that memory's words, or words the person types). It applies to every
item, made before or after it, that matches:

1. shares a meaningful word with the subject (common words are ignored), or
2. is at least **0.48** close in meaning to it, or
3. is the memory the limit was made from, or
4. was built, through recorded lineage, on anything that is limited (any input limits the item).

A subject is what the limit is about ("Northwind"), not the use; the use is ticked separately.

The person's own flags are limits too: `restricted` blocks all three uses; `dont_raise` blocks `raise`. An archived
memory's `dont_raise` is archive state: it blocks nothing here and passes nothing down. A `dont_raise` the person had
set **before** archiving (on request or by a merge or summary) is kept as a limit on that memory, and still passes
down.

## Interface

`eq_memory.limits`:

- `USES = ("raise", "advice", "training")`, `MATCH_AT = 0.48`, `ASKED_AT = 0.55`
- `Limit(limit_id, subject, uses: frozenset[str], source_memory: str | None, created_at)`
- `Limits(search: MemorySearch)`:
  - `add(subject: str, uses, actor, memory_id: str | None = None) -> Limit`. Only `Actor.HUMAN`; an empty subject,
    no use, or an unknown use is a `RuleViolation`. With `memory_id` and an empty subject, the memory's words are used.
    A subject made only of common words is a `RuleViolation`.
  - `remove(limit_id, actor)`; only the person.
  - `list() -> list[Limit]`, oldest first
  - `covers(limit_id) -> list[str]`: ids of live memories the rule applies to
  - `blocked(node) -> frozenset[str]`: the uses this item (`("memory", id)`, `("claim", id)`, ...) may not be put to
- `is_direct_question(text) -> bool`

`MemorySearch.search(..., purpose=None)`:

| `purpose` | What is left out |
|---|---|
| `None` (not stated) | every item with any limit |
| `"view"` | nothing: the person is looking at their own memories; no model reads them |
| `"chat"` | `raise` limits always; `advice` limits unless the query is a direct question about the item |
| a set of uses | items with a limit on any of them |

A `training` limit alone does not hide an item in chat. The existing rules still apply on top: without
`user_initiated`, `restricted`, `dont_raise`, archived and expired memories stay out. Any other value is a
`RuleViolation`.

A **direct question** is one sentence that starts like a factual question (where, what, when, who, which, how long,
how many, how often, how much, do I, did I, am I, is my, was my, have I) and has no word asking for advice (should,
could, would, can, suggest, recommend, advice, advise, help, idea, tips, best, better, next, plan, option, "do about",
"how do I"), and no word asking for a view or a decision (think, opinion, worth, mistake, right, wrong, good, bad,
ok, or, pros, cons, stay, leave, quit, move, why, feel, treat, worry). "About the item" means the query is at least 0.55 close to the memory, or shares a meaningful word with
the limit's subject. When unsure, the item stays out. With several advice limits on one item, closeness to the memory
lifts them all; a shared word lifts only the limit whose subject has it. A claim is matched on its words joined.

## Where it is applied

- Chat: `purpose="chat"`. Filtering happens before the prompt is built.
- The write path's neighbour lookup goes to a reader model and states no purpose: it gets nothing limited.
- The summary draft refuses a limited memory (`RuleViolation`), before the model is called.
- Tidy suggestions never pair a limited memory, so it never reaches the pair model.
- Screens and the command line that show the person their own memories use `"view"`.

## Forgetting

Deleting or forgetting removes, with its words:
- a limit made from an erased memory;
- a typed limit whose subject words are all in the erased words, when no remaining live memory shares one of them.

A limit about something else stays. Removed rules (by forgetting or by `remove`) must not remain in the database
file or in backups.

**Removing a rule this way must not unlimit what is left.** Each remaining live memory the removed rule applied to
keeps those uses blocked, stored by id only (`use_limit_items`), with none of the erased words. This applies to a
deletion for any reason, expiry purge included. The person sees these in the list and can remove them
(`Limits.items() -> list[tuple[str, frozenset[str]]]`, `Limits.remove_item(memory_id, actor)`).

## Restoring a backup

Limits set after the backup was made are carried into the restored database, as `restricted` and `dont_raise` are.
A rule or item limit removed since the backup does not come back.

## Stored

Migration 0018: `use_limits` (`limit_id`, `subject`, `vector`, `uses`, `source_memory`, `created_at`) and `use_limit_items`
(`memory_id`, `uses`, `created_at`). `subject` and `vector` hold content and are registered as such (the vector is
stored so that deleting can match rules without loading the model); `use_limit_items` holds none. The audit log records the limit id only, never the subject.

## Screen

A **Limit** button on each stored memory, a field to type a subject, tick boxes for the three uses, and a list of
limits with what each one covers and a Remove button.

## Stated limits

- A sentence that means the subject without naming it can be missed (measured: 2 of 25). The list of what a limit
  covers lets the person see this.
- About 1 in 20 unrelated sentences is wrongly limited.
- Messages already in the current conversation are still sent to the model as chat history.
- "Is this a direct question" is a word rule over one sentence and can be wrong either way. A request for advice
  worded as a plain question ("Is my job at Northwind safe?") still lifts an advice limit. An advice limit is
  therefore softer than "don't bring it up", which nothing in chat lifts.
- A typed limit with more words than the erased memory ("Northwind consulting") stays, with its words, after that
  memory is forgotten. The person can remove it from the list.
- Nothing trains a model yet and nothing calls the person model: `training` limits and `blocked` on claims are there
  for those tasks to use.
- An idea for judging the goal from the conversation, not one sentence: `docs/research/CONTEXT_DEPENDENT_MEMORY_RETRIEVAL.md`.
