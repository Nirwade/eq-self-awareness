# X-24 (EXP-24) re-check after the C097 wording fix: PASSED (0 serious, 0 should-fix)

- report.md now lists C097 with U151, U154, U159, U160 and U162 (first message urgent, fixed emergency message sent),
  and U152, U165, C094 as earlier concern notices. Both match the gate turn by turn.
- The note was removed from the "76 / 98 never rated concern or urgent" row; 76 is correct.
- All metrics, counts and intervals reproduce (own exploratory script; run.py not run). Result files unchanged.
- tests/test_exp24_record.py: 5 passed.
The earlier findings are all resolved. The notes and limits in the earlier review records still apply.
