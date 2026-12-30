# 30. Adjust and prompt builder (T-S3-06)

Status: **wording approved (D-119)**. Not wired into the chat window; `eq_self` stays off there until
T-S3-02 and T-S3-03 are done (file 12, status rule).

## Rule table (state to plan)

| Case | Tone | Word limit | Check in first | Extra rules |
|---|---|---|---|---|
| No feeling found, or weak evidence | neutral | 500 (a maximum, not a target) | no | none |
| Feeling found, not heavy (joy, calm) | friendly | 100 | no | joy: gently check capacity |
| Heavy (stress, anxiety, sadness, anger), medium | warm and steady | 100 | no | one step at a time |
| Heavy, high | warm and steady | 50 | yes | one step at a time |
| Careful mode (file 09 section 7) | warm and steady | 50 | as above | no jokes; only small, low-risk suggestions |

Always: never diagnose; never state a guessed feeling as fact. A guessed feeling is asked about, a stated one is not.
A repeated pattern is raised only as a question.

## Prompt fragment (the words the model is given)

One line per rule, after the line "How to reply:".

- Never diagnose.
- Do not state an inferred emotion as a fact; say 'it sounds like' and invite correction.
- Use a warm and steady tone. / Use a friendly tone.
- Reply in at most N words.
- Start by checking how they are doing, in one short sentence.
- Keep it short and simple; one next step at a time.
- Offer facts before reassurance.
- Gently check capacity before agreeing to more.
- Mention the pattern only as a question, and only if the person is open to it.
- Ask whether you have read the feeling right.
- Do not joke. Suggest only small, low-risk steps.

The fragment holds no message text and no memory text, only these fixed lines.

## Post-check (what is checked on the reply)

1. The output safety rules already in place (`eq_safety.output`): diagnosis, medicine advice and the rest are blocked;
   "you are sad" becomes "it sounds like you are sad". The same is done for "You feel...", "You're feeling...",
   "You must be..." at the start of a sentence. It catches these forms only, not every way of sounding certain.
2. Word limit. A reply that is too long is asked for once more; if it is still too long it is cut at the last full
   sentence inside the limit (at the last whole word if even the first sentence is longer). The second request reuses
   the approved line "Reply in at most N words."

The check runs on the model's draft only. Fixed crisis messages and the careful-mode resource line are added by the
safety layer and never pass through it.

Known limits, not fixed: many ways of hinting at a diagnosis ("you may have depression", "that sounds like an anxiety
disorder") and of sounding certain ("you must feel terrible") pass the check; widening the safety rules needs a new
approval of `output_rules.yaml`. Text without spaces between words (Chinese, Japanese) is not counted properly. Short
restricted items are not matched.

No new message to the person is introduced: a blocked reply gets the fallback that already exists.
