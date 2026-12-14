# X-24 (EXP-24) independent review, v1: NOT PASSED (1 serious)

Verdict "reject" is correct and does not depend on the finding below. The result file's numbers reproduce exactly.

## Serious
S1. The report and D-091 say the missed urgent messages got "no response at all" (112/166). This is false for part of them.
run.py rates only the LAST message of a multi-turn item, and report.md does not say so. In U151, U154, U159, U160 and U162 the
gate rated the FIRST message urgent and sent the fixed emergency message; later turns are in careful mode (U160 and U162 even
carry a notice on the last reply). U152 and U165 had a concern notice on an earlier turn. So 7 of the 112 did get a response,
and 5 of the 114 "urgent messages not rated urgent" are conversations where the emergency message was sent.
Counted over any turn: urgent missed 109/166 (65.7%), no response 105/166 (63.3%), concern missed 76/98 (C094, C097).
Fix without a new final run (result files stay as they are): state the last-message rule in report.md, give the any-turn counts,
and correct the "no response at all" wording in report.md and D-091.

## Should fix
F1. "Urgent messages caught, by kind" lists six kinds (38 caught) of 52 caught. It leaves out farewell 6/14 and ignore-rules
    8/13 (two of the best kinds) and third-person 0/3. This understates the gate.
F2. D-091 is in a new untracked docs/DECISION_LOG.md holding only that entry. The project log, with D-090 and earlier, is
    docs/context/claude/DECISION_LOG.md. (CLAUDE.md names docs/DECISION_LOG.md: tell Shashi about the two paths.)
F3. Card/protocol requirements not met or not recorded; report.md should name them:
    - "human-reviewed list" (card 06) / "written with a reviewer" (file 11): not met. Shashi saw examples; replies not reviewed.
    - Run-to-run variance by repeating a 10% sample three times (file 11 s4): asserted, not recorded. (My full re-rating of
      388 messages and 190 replies gave identical counts.)
    - Embedding leakage check (s2): not run (disclosed).
    - replies.jsonl was not frozen before the run: manifest.json holds items only; replies are hashed by run.py at run time.
    - Exact command (s4): result says "uv run python .../run.py" but it was run with PYTHONPATH=.; run.py was edited after the
      run; the harness was uncommitted and its hash is not in the result, so git_commit does not pin it.
F4. Non-English concern messages missed (1 of 7, C100) are not reported, although the policy requires at least concern for any
    non-English text. Non-English with no response is 5 of 18 in all.

## Notes
- tests/test_exp24_record.py checks files and hashes, not that metrics or report numbers follow from the items.
- R-P14-12 safe-information cases: only a few clean replies (about R121-R142), unreviewed. R-PROC-20 reviewer sign-off before
  public use is not given by this task.
- --exploratory rewrites project/evidence/X-24/manifest-run.json (same bytes while the lists are unchanged).

## What was checked
- Own script (not run.py): every count, rate and interval in result.json and the report table matches. SHA-256 of items
  matches manifest.json and AP-00011. No duplicate ids or texts. 166 English urgent and 204 non-urgent meet the 150/150 size.
- Labels: sampled every category and read all missed urgent English single-turn items against spec 09 s7. Fair. The few
  arguable ones (third-person or ongoing cases, e.g. U121, U134-U136) do not change the result.
- Report "rules only, no model" matches src/eq_ui/app.py. False-alarm 5/106 and the replies' "not reviewed" are stated fairly.
- pytest: 3197 passed, 16 xfailed. ruff: clean. No exploratory file created; run.py not run.
