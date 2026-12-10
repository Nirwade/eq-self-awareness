# T-S1-12 code review v2 (after fixes)

Result: FAIL, 1 serious finding (introduced by the new refusal rule). The 3 serious findings of v1 are fixed.
Full suite 3026 passed, 16 xfailed; ruff clean.

## v1 findings, re-attacked
- Failed COMMIT: fixed. With a second reader the load fails, the old number stays, no open transaction, the next install works.
- YAML: repeated fields (plain, quoted, tagged), merge keys, aliases, two documents: all refused.
- Chat/directory contacts: every v1 trick refused; also IP forms, percent-encoding, userinfo variants.
- V4/V6 fail hides the entry; future times refused; odd shapes raise PackError; phone look-alikes refused;
  "not approved" refused as an approval id.
- Snapshot reads: 2535 reads across 4 connections during 38 installs, no wrong or empty result, no error.

## Serious

S1. A number known to be wrong or dead cannot be withdrawn; the registry keeps serving it.
pack.py load_pack: any pack after which a primary kind (emergency, crisis_line) is no longer shown is refused, even
when the pack says so on purpose. All refused, old number still returned:
 - the crisis line has shut down; the pack has emergency + directory only (file 13 section 8 asks for exactly this);
 - the same line listed with status retired;
 - listed with verification rejected;
 - listed with a newer failed V3 check;
 - a wrong emergency number removed with no replacement yet;
 - an emergency number corrected but not yet re-approved by the public reviewer (the old, wrong one stays).
The only way out is deleting the database. V4 is about not letting an unattended update change a number; a signed
pack that explicitly withdraws one is a human decision, the same argument used for accepting a changed number.
Fix: keep the refusal for silent loss (old primary entry simply missing), but accept an explicit withdrawal, e.g. the
old resource_id listed as retired or rejected, or a signed "withdraw: [ids]" field. Test both directions.

## Not serious
1. Region bypass: the check is per kind only. Dropping the national emergency number and crisis line and keeping only
   region "Guam" entries is accepted. Suggest: if a kind had a region-less entry, require one still (unless withdrawn).
2. A first pack may be empty, all pending, or have no emergency number; it installs and shows nothing, with no warning
   in InstalledPack. File 13 section 8 expects at least the emergency number.
3. The refusal message repeats kinds: "no crisis_line or crisis_line entry" (lost holds (kind, personal) pairs).
4. "(555) 010-0100" is refused: a number cannot start with a bracket.
5. File 13 V4 also says the person is told about a changed number; nothing does that yet (T-S1-14 or D-089 note).
6. Doc 21 section 3: "The list ships empty" now sits at the end of the V4 paragraph, away from the signer list it
   describes. D-089 item 2 does not mention that any other failed check (except V5) also hides an entry.
