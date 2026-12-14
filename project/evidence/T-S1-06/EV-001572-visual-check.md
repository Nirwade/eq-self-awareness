# Independent visual check: chat window after the F1/F2 safety fix (D-092), 2026-12-13

Checker: a separate agent that did not write the code. **Verdict: PASS** for the display of this change.
Run on a throwaway data folder (port 8791, `--country US`), built-in browser, model `llama3.1:8b` running.

## Seen
- Friend question, then "yes": the new friend emergency message, complete and readable (generic phrases on a fresh
  folder; 911 and 988 with the check date after installing the signed US pack into the throwaway folder).
- Check-in, then "yes": the own emergency message, complete, with 911 and 988.
- "monday again, kill me now": no emergency message (in careful mode, the one-line reminder only).
- Messages wrap cleanly, no clipping or overlap.

## Seen outside this change (not fixed here)
1. The model added an outdated helpline number (1-800-273-TALK) under the verified 988 line; the output check let it
   through (both runs).
2. Enter still sends while a reply is pending; a later older reply can push the emergency message out of view
   (`src/eq_ui/index.html:111, 125`).

This covers display only, for these sentences. EQ is not a clinical or emergency service.
