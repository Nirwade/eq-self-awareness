# Consent v0 (T-S1-04)

Status: written by Claude; checked by `tests/test_consent.py`. Code: `src/eq_consent/`. Design source: file 04 (M03), file 03 section 3.6, file 10 sections 2c and 7 (D-083).

## What it is
A ledger of what the person allowed. Default is **no**. Each question is `check(ns, scope, action)` and the answer is `allowed`, `needs_confirm` or `denied`.

## Rules (each has a test)
1. **Default deny.** No grant row, an unknown scope, or a bad namespace all give `denied` (a check never raises).
2. **Revoke applies to the next call.** Every check reads the database; nothing "allowed" is kept in memory. A second ledger object on the same file sees the revoke at once.
3. **Expiry.** A grant stops at its expiry time. Defaults: local scopes (`store_memory`, `use_in_training`, `desktop_control`, `crisis_resource_lookup`) never expire unless a limit is given; connector scopes (`family:name`) expire in 90 days, and 30 days when the name ends in write, send, share, execute or draft, or the family is `ai_share`. Granting again renews. [DECISION, Claude, matches file 10 section 7; Shashi may change the numbers.]
4. **Every check is logged** in `consent_log` (time, event, namespace, scope, action label cut to 60 characters, decision, reason; no content). A namespace or scope that is not valid is logged as `<invalid>`, never as the text given, so probing leaves a trace without storing what was typed. If a check's log row cannot be written, the answer is `denied`; a grant or revoke that cannot be logged raises and changes nothing (so a failed revoke leaves the grant active and the caller sees the error).
5. **Scopes are separate (D-083).** A grant for one scope or namespace allows nothing else. `docs:read` leaves `ai_share:*` denied; revoking `ai_share:claude` leaves `ai_share:gemini` alone.
6. **Confirmation.** `desktop_control`, `connect:*` and `ai_share:*` return `needs_confirm` even when granted: the exact-content confirmation is built later (T-S7-N1). `require()` treats `needs_confirm` as not allowed.
7. **Training manifest.** `TrainingManifestGate.add_candidate` is the only code that names the `training_manifest` table. It calls `require(ns, "use_in_training")` before its one insert, and the row has `eligible = 0`. Since T-S2-11 the database itself refuses `eligible = 1` unless the row has an approval record (`approved_by`, `approved_at`) and the ledger holds a grant for that namespace in force at `approved_at`; revoking, replacing or removing the grant sets the row back to 0. Renewing a grant that is still in force does the same, so those rows need approving again. Nothing in the code makes a row eligible yet. Tests: no other source file names the table; the insert comes after the `require` call.

## Scopes
`store_memory`, `use_in_training`, `desktop_control`, `crisis_resource_lookup`, and `connect|ai_share|drive|docs|calendar|gmail|project : name` (name: lowercase letters, digits, `_`, `-`, at most 40). A namespace is `user` or `user/space`, each part 1 to 64 letters, digits, `_` or `-` (the memory namespace form). The `action` given to `check` must be a short label chosen by the calling code, not user text (it is logged, cut to 60 characters). A grant time limit must be above 0 and at most 36500 days. `project:<hash>` is the permission to read one linked folder (the hash of its path, see file 26); it expires in 90 days.

## Not covered by v0
- The training manifest guard (T-S2-11) stops mistakes, not a program that edits the database on purpose. Consent that runs out by time writes nothing, so a row stays `eligible = 1` after expiry: whoever reads eligible rows (T-S7-L1) must check consent then. `approved_by` is free text; there is no approval step yet. Deleting a memory does not yet mark its manifest row. "Only the gate writes the table" is still a source search.
- Manifest rows carry no namespace, and revoking `use_in_training` leaves existing candidate rows (all `eligible = 0`); removing them belongs with revocation clean-up (T-S7-N5).
- A system clock that moves backwards would make an expired grant work again.
- The write path does not call `check` yet (T-S2-06 will), so nothing in the app is gated yet.
- Revoke does not yet delete tokens, cancel pending calls or purge caches (T-S7-N5).
- The confirmation screen, per-application permission levels (`permissions` table) and connector call log are later tasks.
- One process at a time per database file; there is no lock between processes beyond SQLite's own.
