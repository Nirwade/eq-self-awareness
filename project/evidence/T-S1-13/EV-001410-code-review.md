# T-S1-13 code review v1 (reviewer, 2026-12-11): FAIL, 2 serious findings

Suite 3158 passed, 16 xfailed; ruff clean. Probes used invented signed packs, pretend pages and a local HTTPS server
with a throwaway certificate. No external site was contacted.

## Serious
1. Redirects break the source rule (V3). A reading is credited to the domain in the lookup file, not to the domain that
   served the page (refresh.py `_refresh_one`, `fetch` returns only the body).
   - care.example redirects to help.example showing 55599: one page counts as two independent sources and a text line
     is replaced (55501 -> 55599). The same happens in the other direction.
   - help.example (government) redirects to care.example: the non-government page renews the entry as government.
   Fix: have `fetch` return the final address; take domain and government flag from it (or refuse cross-domain
   redirects); count distinct final domains. Add tests.
2. A lookup in flight brings back a withdrawn number. `_refresh_one` reads the entry, fetches, then `_decide` writes
   `WHERE resource_id = ? AND contact = ?` and sets verification='verified', status='active' and the OLD reviewer
   approval. If a pack that retires or rejects the entry (same number) is installed meanwhile, the number is shown again,
   as approved. If the new pack changed the number, the update does nothing but pass checks are still added and
   "verified" is reported. Fix: inside the write transaction re-read the row and write only if it is unchanged
   (verification, status, contact, content_hash or pack version); same for `_hold`.

## Should fix
3. `http.client` errors are not caught (BadStatusLine, LineTooLong, "more than 100 headers", IncompleteRead on bad
   chunking, all reproduced through the real `_open`). One such server aborts the whole run: later entries are not
   checked, the state file is not written, the command prints a traceback. Catch http.client.HTTPException in `fetch`.
4. No overall time limit: the 10 s timeout is per read. A server sending a byte a second held `_open` for 30 s with the
   timeout set to 2; at the 2 MB cap it can hold for weeks.
5. `parse_contact` de-duplicates in quadratic time: 8000 different numbers (192 KB) took 27 s, so a 2 MB page takes many
   minutes of CPU inside the chat process. Stop at the second distinct value.
6. A one-digit contact is accepted (a text line was replaced by "5"). The pack loader requires two digits; the
   refresher does not.
7. The permission is a private consent.json, not the consent ledger of T-S1-04 (src/eq_consent), which already defines
   `crisis_resource_lookup`. A grant or revoke there has no effect here and checks are not logged. Nothing writes the
   ledger from the app yet. Wire it up, or record the choice in D-090 for Shashi.

## Minor
- A run where everything is offline still counts as this week's run.
- One government page showing a new main number while the other source is down is "rejected" and the person is not told.
- A `pending` entry shipped in a pack is announced as an online change.
- The delete of held rows uses LIKE, which ignores case: renewing `line` removes the held change of `LINE`.
- The weekly run covers only the person's country, not the ZZ directory.
- The held-change notice is new user-facing wording Shashi has not seen.

## Held up
- Look-alike, user-info, other-port, http, file and unlisted redirect targets are refused before any request.
- Real request: GET with User-Agent eq-crisis-lookup, Accept-Language, Host, Accept-Encoding, Connection only; no
  cookie kept; proxy variables ignored; untrusted certificate refused; 2 MB cap works.
- Malformed markup did not crash the parser; hostile markup parsed quickly.
- A changed emergency or crisis-line number was never applied; pending rows were never returned or shown.
- 1766 chat reads on 6 threads during 150 refreshes all showed the number (slowest 0.23 s).
- Without permission the chat started with a country made no request and wrote no lookup files.
