# T-A-006 independent review v7 (docs/context/claude/DECISION_LOG.md, D-085)
Diff against HEAD: one line changed, D-085 item 2; no other entry or ID touched (D-080..D-084 and D-085 items 1 and 3 unchanged).
New text: "...The memories an `Observation` carries use the same items, so they keep the distinction too. One message cannot know that a named write really exists, so the module that builds the result or observation must call `check_newly_stored(message, writes)`, which rejects a `newly_stored` item whose write is missing or was a delete."
Accuracy: matches code (Observation.memories is RetrievedItem; check_newly_stored rejects missing or delete writes, accepts add and update) and the 02 note and 09 provenance tags. The old "plain ids" claim is gone. Rounding is documented in 09 section 2.6, so item 1's tolerance mention now has a source. D-085 stays PROPOSED with the low-to-unknown step marked as awaiting Shashi; nothing overstated.
Clarity: reasonable for a non-expert; "a named write" and "a delete" are slightly terse but understandable. Non-serious: it does not say the check trusts the list of writes the caller passes and does not compare the write's content with the item; the 09 text says the same, fine.
## Verdict: PASS
Serious findings: none.
