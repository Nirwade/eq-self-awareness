# T-S1-13 code review v2 (reviewer, 2026-12-11): PASS, 0 serious findings
Suite 3176 passed, 16 xfailed; ruff clean. Earlier probes rerun, plus the real fetch against a local HTTPS server.
No external site was contacted.

Serious findings of v1, both fixed:
1. Source is now the site that served the page. Redirects in either direction between approved domains no longer
   replace a text line or give a non-government page government credit.
2. A pack that retires, rejects or renumbers an entry while pages load now wins: "entry_changed_during_lookup", no
   row change, no check rows, no held row. Four refreshers at once raised nothing.

Others, all confirmed fixed: broken HTTP replies and a nonsense Location are "unreachable"; body, header and chunk
drips end at the deadline; 8000 numbers parse in 0.03 s; one-digit contact refused; permission is in the consent
ledger (grant and checks logged, ledger revoke stops the run, damaged or missing ledger means off); all-offline run
stays due; one government page with a new main number is held; pack-shipped pending rows not announced; case-distinct
ids kept apart; ZZ checked weekly. 2053 chat reads during refreshes all showed the number.

Left, minor:
- A reply cut off before its stated Content-Length is accepted as a whole page (read1 does not complain). A changed
  main number would still only be held. Suggest failing if response.length is above 0 after the loop.
- `off` on a damaged ledger ends in a traceback (lookup reads as off anyway).
- The weekly loop writes consent-check log rows every hour.
- The held-change banner wording still needs Shashi's approval.
