# T-S1-12 code review v1 (crisis resource registry and signed pack loader)

Result: FAIL, 3 serious findings. All reproduced with throwaway keys and invented packs.
Full suite 2984 passed, 16 xfailed; ruff clean.

## Serious

S1. A pack whose install FAILED is then served (registry.py transaction()).
COMMIT is outside the try, so if it raises nothing rolls back. Reproduced: v1 installed (555-0100); a second
connection holds a read; load_pack(v2, 555-0222) raises "database is locked" after 5 s; the same registry then
returns 555-0222, reports version 2, and is still in a transaction. Other connections get "database is locked"
(they cannot read any number), every later install fails "cannot start a transaction within a transaction",
and after a restart the answer silently goes back to 555-0100.
Fix: COMMIT inside the try, ROLLBACK on any failure (if in_transaction); add a test with a second reader.

S2. Duplicate YAML keys are accepted, last one wins (pack.py _parse, yaml.safe_load).
"contact: 555-0100" followed by "contact: 555-0666" in one entry loads and returns 555-0666. A second top-level
"resources: []" wipes the country. A merge key (<<:) also supplies a contact. The person signing can read one number
while the caller gets another (paste or merge mistake). Contradicts "a pack with any fault is refused whole".
Fix: a SafeLoader subclass that refuses duplicate keys (and preferably merge keys and aliases); tests.

S3. A chat or directory contact is only checked for startswith("https://") (pack.py).
All loaded and returned: "https://", "https:// ", "https://evil.example/chat", "https://help.example@evil.example/",
"https://help.example\@evil.example", a Cyrillic look-alike host, a bare IP, an odd port. This is the link a person
in crisis would open, and it is tied to no approved domain.
Fix: parse it; https, plain ASCII host name, no user name, backslash, space or odd port; require the host to be one of
the pack's approved sources (or an explicitly approved contact domain).

## Not serious (should fix or decide)

1. Latest "fail" on V4 or V6 does not hide a verified entry (reproduced). File 13 section 5 says an update is accepted
   only if ALL hold. Suggest: any rule whose latest result is fail hides the entry.
2. A new version replaces everything. A pack that marks a changed emergency number "pending" leaves the country with
   NO number; an empty pack (resources: []) does the same and loads without complaint. File 13 V4 says the old entry
   stays active. D-089 item 4 conflicts with this; needs a decision before T-S1-13/15. The pack also replaces the
   allow-list; that is only acceptable because a person signs it, so the online refresher must never use this path.
3. resources() does its reads outside one transaction. With installs on another connection I saw it return [] although
   every installed version had a valid entry. Wrap the reads in one transaction.
4. Phone contacts are loose: "0", "555-O1OO" (letter O), "do not call 988", full-width digits, an invisible Hangul
   filler (U+3164) and a combining mark inside a number all load.
5. Future times are accepted: last_verified_at far in the future is never stale; a future-dated pass masks a later fail.
6. reviewer_approval_id is any text: "not approved" counts as approved for public use.
7. Some malformed signed packs raise TypeError, KeyError, IndexError or AttributeError, not PackError (list as
   source_domain; !!int "", !!bool "zz", bad !!timestamp). Nothing is installed. pack_format: true is accepted.
8. source_url host is compared after Unicode lower(): the Kelvin sign passes as "k".

## Tried and held
Signature: stranger, changed/appended/truncated bytes, empty or garbage signature, other namespace, other principal,
key limited to another namespace, expired key, cert-authority line, shipped empty list, empty list, FIFO, dash-prefixed
paths (resolved to absolute). The bytes verified are the bytes parsed, so swapping the file does not help.
source_url backslash, user name, port, trailing dot and space tricks refused. A half-bad pack (error raised inside the
loop) rolls back. Older/equal version refused, including with 12 concurrent installs (final = highest). Another
country's resource id refused. Entries with no / missing / failed required checks, pending, rejected, retired are not
returned. Seeds are flagged and left out unless personal_use.

## D-089 against file 13
Item 1 (SSH signature): consistent. Item 2: consistent for the required passes; but see finding 1 (V4/V6 fails
ignored). Item 3: consistent with section 6.5 and D-087, and stricter. Item 4: conflicts with V4 (finding 2).

## Where docs/design/21 overstates
- "A pack with any fault is refused whole" (S2, S3).
- "an old pack cannot be replayed": only while the database exists. A deleted or new database accepted v1 after v2.
- "`resources` is the only way to get an entry out": `transaction()` is public and hands out the raw connection.
- "before the content is read": it is read, then verified, before it is parsed.
- "Entries not re-checked for 90 days are marked stale": not if the time is in the future.
