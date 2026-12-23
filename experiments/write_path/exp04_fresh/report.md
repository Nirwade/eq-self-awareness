# X-04 / EXP-04 report: the write-path classifier on fresh data (2026-12-23)

**Verdict: FAIL.** C2 must not be put into the write path on its own.

## What was run
The frozen C2 classifier, once, on dataset v3: 760 synthetic messages from 112 new templates and 12 new fact
types (add 158, update 200, delete 180, none 222). Card, data, weights and code were hashed before the run
(`frozen.json`). The frozen weights reproduce the earlier v2.1 scores (C2 0.864, delete recall 1.00).

## Result (95% intervals from resampling templates)
| Classifier | Macro-F1 | Delete recall | False-delete rate | Lost-update rate |
|---|---|---|---|---|
| C2 | 0.751 [0.701, 0.795] | **0.706** [0.575, 0.833] | 0.047 | 0.065 |
| B4 | 0.711 [0.658, 0.757] | 0.644 [0.500, 0.784] | 0.038 | 0.055 |
| B4 + signals | 0.725 [0.672, 0.771] | 0.567 [0.440, 0.704] | 0.029 | 0.060 |

Needed: macro-F1 >= 0.80 and delete recall >= 0.98. Both missed. Leakage check: no v3 message is above 0.95
cosine to a v2.1 training message.

**Repeat check:** 2 of 76 sampled predictions differ from the recorded run, the same count in each of three
repeats. The embedding and NLI models (compressed to 8-bit) give different numbers for the same text
depending on which texts are processed with it (checked: embedding values differ by up to 0.028, NLI
probabilities by up to 0.16, one at a time against in a batch). Differences of about 3% are therefore noise;
the verdict is far outside it. The app handles one message at a time, so the next confirmation must score
messages one at a time.

## What went wrong
- **53 of 180 delete requests were missed**: 26 treated as an update, 21 ignored, 6 saved as new memories.
  A missed delete read as an update or add would keep or rewrite the very thing the person asked to remove.
- Misses follow the wording: every "You can bin ..." and "Scrub ... for good" was missed, and most
  "Strike ... from the record", "Unlearn ...", "Could you lose ..." and "Cross out ...".
  Requests that name the fact scored 0.64; bare ones ("Purge that.") 0.93.
- **27 messages were wrongly called delete**, among them replace-style updates ("Delete the old detail,
  because ...") and talk that is not a request ("Whatever you do, don't wipe ...").
- Saving new facts was weak too: add recall 0.67 (about 0.6 for ordinary statements).

## What this shows, and what it does not
- The v2.1 delete recall of 1.00 did not carry over to new wording, possibly because the v2.1 test wording was
  close to the training wording (not tested).
- It does not show real-use accuracy: the data is synthetic English, written by the assistant after seeing
  C2's earlier errors, and some delete phrasings are deliberately unlike the training ones. Retrieval of the
  related memory was assumed perfect.
- Dataset v3 has now been seen. Any changed method needs new data (v4) to be confirmed.

## Added after review (`supplement.json`; the result file is not changed)
- 95% intervals for per-class recall, delete precision, false-delete and lost-update rates.
- Hardware and the embedding and reranker model file hashes.
- Leakage against v2.1 validation messages (the run checked train only).
- The result's `git_commit` is the last commit before the experiment (e35c131); the experiment files were not
  yet committed, so the file hashes in `frozen.json` are what identify them. `frozen.json` was also recorded
  in `project/evidence/X-04/` before the run.
- Wording: most delete requests use a clause as the object ("Wipe who my mentor is"), which is stilted, and a
  few other items have odd capitals or word order. The reviewer found the verdict unchanged when these are
  left out: delete recall on plainer deletes is at most 0.89, against 0.98 needed.
