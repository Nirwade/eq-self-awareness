# Memory rules and memory lineage

Date: 2026-12-23. Status: **APPROVED by Shashi on 2026-12-23 (D-096), with the proposed answers in section 13.** Design only: no code
or database has changed.
"Northwind" below is a made-up employer.

Words used here:
- **Lineage:** the record of where each item came from and what was built on it.
- **Tombstone:** what is left after erasing: an ID and dates, no words.
- **Held:** waiting for the person's answer; not used by anything meanwhile.
- **Recount:** working out again how strongly something is supported, after support is removed.

## 1. What was decided

Shashi's words (D-095): "Memory lineage should be designed now, not treated as an optional future feature", because
relationships are hard to rebuild once there are many memories. Shashi then approved this design and the answers in
section 13 (D-096).

In short:
- EQ manages a changing history, not only add, update and delete.
- A change in life updates the history. Erasing it is the person's choice. (Two existing exceptions: memories with
  an end date can be purged after it, though nothing schedules that yet, and chat text is removed after the
  retention period, D-076.)
- Forgetting and limiting use are different requests.
- Linked information is confirmed with the person.

## 2. The rules

| The person says (examples) | Meaning | What EQ does |
|---|---|---|
| "I no longer work at Northwind." | Life changed | The fact ends. Keeps "worked there", stops saying "works there". |
| "Forget that I work at Northwind." | Erase | Removes it, after showing what else it touches (section 6). |
| "Don't use Northwind for job suggestions." | Limit a use | Keeps it, never uses it for that. |
| "That's only true until Friday." | End date | Not current after that date. |
| "That's wrong." | Correction | Marked wrong; not shown as history. |
| Unclear | - | Asks. Never guesses. |

The wording can be anything. Three questions are asked of every item: what **was** true, what is true **now**, and
what EQ **may do** with it. Permission applies to both of the others.

A model may help read the words; code carries out the action; erasing never depends on a model's score.
**Detecting a request is still a guess** (our classifier missed about 3 in 10 delete requests, D-094). So:
- There is a visible **Forget** control and a visible **Limit** control. These are the sure routes.
- Every request EQ recognises, limits included, is repeated back for confirmation.
- Recognition runs **before** anything is learned from a message.
- A safety net for missed requests: a message with removal-style words that also names something EQ already knows is
  not learned from until EQ has asked. This lowers the risk but does not remove it: in the last test, some missed
  delete requests would have been saved as new or changed memories.

## 3. What exists today

| Need | Today |
|---|---|
| Memory built from other memories | `evidence_links`. Deleting a memory switches its links off and recounts the belief (D-044, built). |
| Claim about the person | `claim_evidence` points to a chat turn **or** a memory |
| Ongoing activity | `activity_mentions` points to a turn or a memory; `ActivityStore.forget` forgets one |
| Memory to its chat message | `memories.source_ref` (optional). **Set to empty when the memory is deleted.** |
| Changed items | `replaced_by` on claims; old versions of memories in `memory_versions` |
| Other links | project links and checks, deletion journal, export record file |
| Erasing | tombstone, vector, old versions, backups, sweep, journal (file 08 sections 7 and 9) |
| Limits on use | `restricted` and `dont_raise`: on or off, for search |
| End dates | `start_time` and `expires_at` on memories. A lasting claim cannot have one. |

## 4. Gaps

Gaps 1 and 2 were run on made-up data on 2026-12-23, by me and again by an independent reviewer.

1. **[VERIFIED] A life change does not end the fact.** One statement "I work at X", then one contradiction: the
   claim stays `active`, confidence 0.5. (For an exclusive fact, naming a new value does replace it.)
2. **[VERIFIED] A deleted memory still supports claims.** A claim supported by a memory and a chat turn stayed at
   confidence 0.71 after the memory was deleted, and was not listed as affected.
3. The chat message a memory came from is not erased with it.
4. Deletion can forget claims and activities resting only on the memory, but the app never asks; they are kept.
   This sits badly with D-044, "it never survives on its own".
5. There is no "ended" state. Using `retracted` would record that the job never existed.
6. A restriction on a memory does not pass to what was learned from it.
7. A claim cannot be the starting point of a deletion (a memory and an activity can).
8. No single question answers "what came from X?" or "why does EQ believe Y?".

## 5. Lineage design

A read-only database view, `lineage`, joins the existing link tables (`evidence_links`, `claim_evidence`,
`activity_mentions`, `source_ref`, claim `replaced_by`) with one new table, `lineage_links`, for links that have no table.
I recommend this over one new table for everything, which would copy what already exists and could disagree with it.
The cost: the database cannot enforce references across kinds, so a test must.

`lineage_links` holds: output kind and ID, input kind and ID, **group**, method (said, observed, inferred, merged,
corrected, copied), maker and version, time. **IDs only, never words.** Kinds, method, time and grouping do remain
after erasing; that is a small amount of information about the erased item, and is a stated limit.

Kinds: chat turn, memory, claim, activity, activity item; later summary, graph node, graph edge, project evidence.

**Group** = inputs that were needed **together**. Different groups support the item **independently**.

| Item | Group | Inputs | If turn A is erased |
|---|---|---|---|
| "worked at Northwind" (claim) | 1 | turn A | falls (no other group) |
| "built a ticketing system" (claim) | 1 | turn A **and** memory B (both needed) | group 1 is dead |
| the same claim | 2 | turn C (said again, on its own) | group 2 lives, so the claim can stay |

Only supporting evidence forms groups. Contradicting evidence is linked but never keeps an item alive.

**Rules for new code**
- A derived item and its lineage are written in the same transaction, through one shared function.
- Every table holding derived items is registered. A test fails if a registered item has no lineage.
- Lineage is written **when the item is made**. `source_ref` is lost on deletion, so existing memories must be
  linked (a one-time backfill) before anything else is deleted. What cannot be traced is marked "origin unknown".
- Links are never edited or deleted.

**Areas.** Each memory area is its own file (D-093), so lineage stays inside one area. Exports and training sets
span files and need their own manifests. (File 08 section 2 still says one file per user; D-093 replaced that.)

**Limit of lineage.** It knows only recorded links. The same fact said elsewhere, with no link, is not found. A
search by meaning may suggest such items. It never erases them by itself.

## 6. Forgetting (explicit requests only)

Erasing chat text after the retention period does **not** follow these steps: claims survive it (D-076, spec 09).

1. **Hold at once.** From the moment a request is recognised, everything it could mean is held, even while EQ is
   asking which one is meant.
2. **The request itself must not teach EQ the fact again.** The request message and EQ's preview are marked as part
   of the forgetting: nothing is ever learned from them, the preview is not saved as text, and the request text is
   erased with the rest. The Forget control creates no chat message at all.
3. **Walk the lineage.** First up, to the messages the target came from. Then down from the target, repeating until
   nothing new is found: an item falls when **every** group has an erased or fallen input. Those source messages
   lose their **text only**. That does not start another walk, so an unrelated fact learned from the same message
   stays, marked "original words gone" (question 1).
4. **Sort:**
   - **Rests only on it:** falls.
   - **Also supported elsewhere:** stays and is recounted.
   - **Stays, but its words mention it** ("built a ticketing system at Northwind"): held. The person chooses:
     rewrite it from the remaining support, or erase it.
   - **Possibly related** (found by meaning only): shown, not held.
5. **One preview:** what goes, which whole messages go, what stays.
6. **Waiting.** No answer means it stays held. It appears in a "waiting for your decision" list and is raised again
   at the next session. EQ never erases or restores by itself. At confirmation EQ walks again, and shows the list
   again if it changed.
7. **Erase** with a journalled procedure that resumes after a stop, then recount. The current journal is one memory
   at a time; this needs one for a whole set, including the holds. Unanswered activity questions read from an
   erased message are blanked too.
8. **Say what could not be reached:** exported files, Time Machine and similar, trained models.

**Keeping a linked item.** If the person chooses to keep something that rested only on the erased source, EQ saves
a new memory of it, marked as their choice, and links the item to it. So it has support of its own, as D-044
requires. The new memory's source is the person (`user`), with no chat message behind it. Because the words are now
kept on purpose, the deletion sweep will find them and the deletion may end as `needs_review`; EQ says this is the
item you chose to keep.

**Recounting.** Evidence rows cannot be edited, so erased support is listed in a small "no longer counts" table
(IDs only), and counting skips it. Recounting follows the existing rules (one count per source per day, promotion,
confirmation). Old confidence numbers remain in claim history. They hold no words, but they still show a
trend built partly on the erased support; that is a stated limit.

**Not learning it again.** Erased messages and memories are never processed again. If the person says it again
later, that is a new statement. No fingerprint of the erased fact is kept after deletion ends, as today.

## 7. Limits on use

A limit names **what** and **which use** (raise in conversation; use for advice; use for training).

The rule is the opposite of erasing: an item is limited if **any** input is limited. Saying the fact again must not
escape the limit, so a limit is also a **standing rule on the subject** ("Northwind, job advice") that applies to
items made later. Matching new items to a subject is by meaning and can be wrong; when unsure, the item is treated
as limited (how close counts as a match is fixed by testing before build). Today's `restricted` and `dont_raise`
flags, when set by the person, become two of these limits. Archiving a memory also sets `dont_raise` today; that
stays an archive state and does not pass down. Code filters before anything reaches a model. A caller must say what it needs the memory for; if it does
not say, it gets nothing that has any limit. Erasing the subject removes the standing rule too.

## 8. Change over time

Claims gain an `ended` state and an end date, stored in a new `ends_at` column: true before, not now. A future date
("until Friday") is stored the same way, and once it passes, reading hides the claim as current and the next write closes it. The existing 48-hour
`expires_at` stays for passing states only.

| State | Meaning |
|---|---|
| `active` | true as far as EQ knows |
| `ended` (new) | was true, no longer |
| `superseded` | another value took its place, or support fell below 0.4 |
| `expired` | a passing state timed out |
| `retracted` | the person said it is wrong (a forgotten claim also carries `forgotten_at`) |

A clear statement by the person ("I left") ends the claim at once. Observed or inferred hints never mark anything
`ended`; they keep today's behaviour (they weaken, and may supersede). `source_text_expired` is separate: the fact
stands, only the original words are gone.

This changes spec 09 section 9, which needs amending, and needs the claims table rebuilt (and the view recreated).

## 8a. Trust status (D-106)

Worked out from lineage when read; kept apart from whether a support link is active.

| Status | Meaning |
|---|---|
| Independently confirmed | two or more different real sources each support it on their own |
| Verified | one traceable real source of its own |
| Derived | reaches a real source only through another item |
| Unverified | no path to a real source: erased, missing, origin unknown, or items only supporting each other |

A real source is a chat message (also one whose text expired by retention) or the person's own statement, including
their edit. A switched-off link adds nothing to confidence and does not by itself change a status or delete
anything. EQ may mention an Unverified item, says it is not sure and can ask. Losing a source never erases an item
by itself; an explicit Forget still follows section 6. Every change of a link's role or active flag is kept in an
append-only history (IDs and codes only).

## 9. Explaining

For any item EQ walks up the lineage and says why: "because you told me X on this date". Each item is labelled
"you said", "EQ noticed" or "EQ guessed", not a number.

## 10. Training

A training example records its lineage (T-S2-11). Erasing a source removes it from later datasets. A model already
trained on it cannot be proven to forget; only retraining without it counts, through the normal release review.

## 11. Proposed work, in order

In the task list since 2026-12-23: L1 is T-S2-15, L2 is T-S2-16, L3 is T-S2-17, L4 is T-S3-09.

| Step | What | Must come before |
|---|---|---|
| L1 | `lineage` view, `lineage_links`, backfill, shared write function, registry test | T-S2-06, T-S2-08, T-S2-11, T-S5-G1 |
| L2 | Recount without erased support; `ended` state; spec 09 amendment | T-S2-06 |
| L3 | Forget control: hold, preview, confirm, set journal, erase messages | switching memory saving on |
| L4 | Limit control and limits passed down lineage | T-S3-04 and any advice feature |

The next free migration number is 0012; pushed migrations are never edited.

## 12. Acceptance tests

- Controls (Forget, Limit): every case works, every time.
- Recognising requests typed in chat: many wordings, on work, health, family, places and hobbies, on data not used
  to build it. A target for correct recognition and a highest acceptable rate of wrong actions are fixed before the
  run. It will not be zero; the controls are the sure route. Test wordings are never reworded to pass.
- After a confirmed forget, no readable item rests only on erased input, no recount includes erased support, and the
  request and preview left no words behind.
- A held item is not returned by search, person model or advice, before and after a restart.
- A limit cannot be escaped by saying the fact again or through anything derived from it.
- Every registered derived item has lineage or is marked "origin unknown".
- A stop at any step of forgetting is finished at the next start.

**Independent deletion tests (D-097).** Passing a design review does not show deletion works.

Who: someone who did not build the stage writes the deletion tests, from the acceptance criteria, before the code.
The evidence records the author. They extend the EXP-06 harness (`experiments/memory/exp06_delete/`).

What each stage proves: **L1**, lineage exists everywhere and a walk returns exactly the right set. **L2**, erased
support is never counted again. **L3**, end to end: after a confirmed forget, nothing below holds the planted fact or
anything resting only on it.

Representations (each stage tests those that exist when it is built, later ones are tested when built):
- memories, old versions, embeddings table, search index file, `memory_uses`, label history, idempotency records
- claims, claim evidence and history, pending candidates and their rejections
- activities and their items, mentions and open questions, project links and checks
- chat turns, holds, lineage links, support link history, the "no longer counts" table, standing limit rules, deletion journal
- backups, the raw bytes of the database and its journal file (including free pages), other files in the data folder
  (logs, safety state, temporary files), diagnostics file, model server logs, the export record

Method: a made-up planted fact. For each place, first show the fact is there, then forget it and show it is gone,
again after a restart, a stop at each step and a restore from backup. A variant with that place's wipe disabled must
fail the tests. A scan of the database schema and data folder fails on anything not registered as covered or as
holding no content.

Limits: a word search finds exact words only, so reworded and inferred items are checked through lineage, and the
guarantee covers **recorded** lineage only. Exported files, Time Machine and trained models cannot be shown to be
clean, and EQ says so.

## 13. Decided answers (Shashi, 2026-12-23, D-096)

1. **Erasing a whole message** that also said unrelated things: the message text goes; unrelated facts learned from
   it stay, and are shown to the person.
2. **Confirmation:** one preview, with everything listed held until the person confirms.
3. **Relearning:** erased messages are never processed again. The same fact arriving later from a new source may be
   learned again; blocking that would mean keeping a trace of what was erased.
4. **Memory saving (T-S2-06, D-094)** is unblocked once L1, L2 and L3 are built and tested. The classifier only
   suggests a deletion; it never deletes by itself.
