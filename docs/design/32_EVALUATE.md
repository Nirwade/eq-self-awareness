# 32 Evaluate: what a state may do, and when it is a pattern (T-S3-05)

Replaces the prototype's unsourced table and its day count (audit D14). Sources and the sorting rule:
`docs/research/AFFECT_IMPACT_SOURCES.md`. Which lines are used was approved by Shashi (D-121).

## 1. The table

`eq_self/evaluate.py` holds the lines of lists A and B of the research file, word for word, and nothing from list C.
Each line has a source (authors and year), a link and a tier: `tested` (list A) or `link` (list B).

- Thinking: every A line; anxiety "judge bad events as more likely"; sadness "read unclear events negatively"; anger "hostile intent".
- Behaviour: anxiety "check more", "seek reassurance", "avoid risk"; sadness "postponing".
- Joy and calm have no line.

`Impact.reasoning_risks` and `behaviour_risks` keep holding the sentences. A `link` sentence already says who it is
about ("people ...", "more anxious people ...", "low mood goes together with ...") and also ends with
" (a link between people, not proof about today)", so the label travels with the sentence wherever it is shown.
`Impact.sources` is new: one `Citation(line, tier, source, link)` per sentence, `line` equal to the sentence.

A state with no line (joy, calm) gives empty tuples and no citation. An unknown state or a low band gives the same
"Not enough evidence" result as before.

## 2. Pattern only through the person model

- Evaluate no longer counts days. `evaluate(state, patterns)`: `is_pattern` is true only when `state.label` is in
  `patterns` (and the state is known with a band above low). The pipeline takes `patterns` (default: none) and
  passes it on. Past estimates (`history`) never make a pattern.
- `eq_person.confirmed_feelings(model) -> frozenset[str]` returns the values of claims with key
  `recurring_feeling` that are in force now, have no context, are confirmed by the person, and have reached the
  evolving or stable layer. So the promotion rule of spec 09 section 9 applies: 3 distinct days within 14,
  confidence 0.65 and the person's yes. A passing state never counts.
- A confirmed feeling stays a pattern when the conversations behind it are erased one by one, like other facts the
  person confirmed; forgetting the claim itself removes it.
- `eq_self` still imports nothing from `eq_person`: the caller reads the person model and hands the set in.

## 3. Reply rules

The reply rules of design 30 do not change. Two of them used to be triggered by a sentence of the old table; they are
now triggered by the state itself (`anxiety`: "Offer facts before reassurance."; `joy`: "Gently check capacity before
agreeing to more."), under the same conditions as before. The joy rule has no study behind it; it is a reply rule,
not a claim about the person.

## 4. Not done here

- Nothing writes `recurring_feeling` claims yet, and the chat app does not run this pipeline. Until both exist, no
  pattern is raised to anyone.
- A limit on use (design 31) does not yet cover feeling claims; this is settled when the pipeline is joined to chat.
- Only abstracts were read. Full texts are checked before any of these lines is quoted in the paper.
