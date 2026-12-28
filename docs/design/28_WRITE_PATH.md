# Write path (T-S2-06): what EQ offers to remember from a chat message

Builds M08 (file 04) under the rules of file 27 and decisions D-094, D-096 and D-111.

**Status (2026-12-28): built, tested, switched off.** Both scored runs missed the wrong-ask limit (9.1%, then 7.1%,
limit 5%; D-113, D-116), so chat suggestions stay off (D-117). Differences from M08 in file 04: a delete label only
ever leads to a question, and graph updates (M21) are not built.

## The one rule
EQ only **suggests**. Nothing is saved, changed or forgotten from a message until the person clicks. The Forget
button stays the sure way to erase.

## What happens to one message
The safety gate runs first. A message it does not allow is not read by the write path at all. Then, in this order:

1. **Is it a request to forget or to limit use?** Asked before anything is learned. There are four checks: removal
   or limit wording; the local model asked one way; the local model asked a second way; the request classifier
   (D-112, a second versioned file trained on made-up requests and look-alike ordinary messages). **Two must agree**
   (D-115). When only one says so, this step does not ask and nothing is offered from that message (the safety net
   below can still ask). If a model or classifier
   is out of order, one check is enough, so a request in plain words is still held.
   - *Forget:* EQ repeats the request back. The memories it could mean are held at once (file 27, section 6).
     Several candidates: EQ asks which. Choosing one opens the Forget preview, which has its own confirm and
     Cancel. "No, that is not what I meant" releases the hold and erases nothing.
   - *Limit:* the Limit control is not built (T-S3-09). EQ says it cannot limit uses yet and offers Forget.
   - Either way the message is not learned from, offers nothing to save, and its text is not stored.
2. **Safety net.** Removal-style words next to something EQ already knows, where step 1 said no: EQ asks what was
   meant and learns nothing from the message until answered.
3. **Candidates.** The local model returns `{subject, slot, value, durable, time}`. A value that is not in the
   message is dropped. Facts about other people are not offered as the person's. Passing remarks are not offered.
4. **Add, update or nothing.** The closest stored memories (retrieval) and the frozen C2 classifier, loaded from
   its versioned file with its hash checked. Its own delete guess is not used (D-112). A change is offered
   only when the old memory shares a real word with the new one; otherwise it is offered as new.
5. **Suggestion.** "Save this?" or "Change X to Y?" with Yes and No. Yes writes through `MemoryService` with an
   idempotency key (message id + slot), so a retry never writes twice. A change keeps the old version. The message
   is stored as the source of what was accepted. No leaves nothing stored.

Unclear cases ask before they change anything; a request only one of the four checks notices is the exception
(D-115): nothing is asked, held or learned. If the local model or a classifier file is missing or wrong, EQ offers
nothing and says memory suggestions are off.

## Pass mark (D-111), fixed before any run
Fresh made-up messages, written by someone who did not build this, after the code is frozen; work, health,
family, places and hobbies; scored one message at a time; wordings never reworded to pass.

| Measure | Needed |
|---|---|
| Forget or limit requests spotted | at least 90% |
| Ordinary messages wrongly asked about | at most 5% |
| Requests offered as a fact to save or change | at most 2% |

Each message is scored on a clean store holding its stated memories. Any forget, limit or "did you want me to
forget" question counts as asked.

At least 150 requests and 300 ordinary messages. Add and update accuracy is reported, not pass or fail, because
every one needs a click. **If it fails**, chat suggestions stay switched off; only the buttons write.

## Order of work
1. Tests from the task's criteria, by someone who does not build it (D-097).
2. Build, with suggestions switched off by default.
3. Freeze, make the fresh test set, one run.
4. Switch on only if it passes; independent review and visual check.

## Limits
Spotting requests is a guess and will miss some. Synthetic English does not show real-use accuracy.

- A wrong "forget" guess hides what it could mean (the memories sharing a word, plus up to 3 close in meaning) until
  the person answers the card. The pass mark keeps this rare; it does not stop it.
- A memory deleted another way releases its hold at once.
- The request classifier's check split (D-112) is by wording only: the same stored facts appear in training, and its
  threshold was chosen on that split. Its numbers there are optimistic; the fresh test is the measure.
- A request only one check notices passes without any reply about it (D-115). The Forget button still works.
- Two of the four checks are the same local model asked two ways, so they can agree on their own, and are not
  independent evidence.
- With a model out of order, one check is enough to hold memories.
