# 21. Crisis resource registry and signed country packs (T-S1-12)

Status: written by Claude; checked by `tests/test_crisis_registry.py`. Code: `src/eq_safety/resources/`. Design source: file 13 (D-082). Choices made while building: D-089 (accepted by Shashi 2026-12-10).

**No real helpline is in the product yet.** The first packs are task T-S1-15, and the chat window reads the registry since T-S1-14 (file 22).

## 1. What it is
A local SQLite database with the three tables of file 13 section 4 (plus `crisis_packs`, which records the installed version per country). `CrisisRegistry.resources(country)` is the supported way to get an entry out (code that runs its own SQL skips every check below). It never uses the network.

## 2. When an entry is returned
All of these:
- `verification` is `verified` or `unreviewed_seed`, and `status` is `active` or `stale`.
- Its source domain is on the allow-list for that country, and its source page is an `https` address on exactly that domain.
- Evidence is stored (page hash and check time).
- The **latest** result of each required check is a pass: V1, V2, V3 and V7 for `verified`; V1 and V7 for a seed.
- No other check's latest result is a failure (V5, which is about age, excepted).
- A web chat or directory link is a plain `https` address on an approved domain.

By default only verified entries that carry the public-use reviewer's approval come back. `personal_use=True` also returns unapproved entries and seeds; seeds are marked `unreviewed_seed` so the interface can say so. Entries not re-checked for 90 days, or dated in the future, are marked `stale`.

## 3. Signed packs
A pack is a YAML file plus `<file>.sig`. It is refused unless the signature is from a key listed in `src/eq_safety/resources/trusted_signers`, checked with the Mac's own `ssh-keygen` before the content is parsed. A pack with a fault is refused whole: repeated fields, YAML references and merging, future dates, phone numbers with anything but digits and separators. A version that is not newer than the installed one is refused, so an old pack cannot be replayed into an existing database (a new, empty database accepts any signed version).

The list of trusted keys ships **empty**: nothing loads until a person adds a key.

**Numbers do not vanish by accident.** A pack is refused if any emergency number or crisis line that can be shown now would no longer be shown under the same id, kind and region (for personal or public use), unless the pack says so. To remove one on purpose (a line that closed, a wrong number), **delete its entry** and name its id in the pack:

```yaml
withdraw: [us-old-line]
```

or keep the entry and give it status `retired` or verification `rejected`. Naming an id under `withdraw` while still listing it as showable is refused. A correction that is not yet approved for public use, or that changes kind or region, gets a **new id**, with the old one withdrawn.

A **changed** number under the same id in a signed pack is accepted: signing it is the human decision that file 13 rule V4 asks for. A first pack with no emergency number installs; the loader reports which kinds have no national entry (for personal and for public use) and any `withdraw` id that matched nothing.

To trust your key (done once, by you):

```bash
ssh-keygen -t ed25519 -f ~/.ssh/eq_pack_key -C "eq crisis packs"
```

Then add one line to `trusted_signers`: `eq-crisis-packs namespaces="eq-crisis-pack" ` followed by the contents of `~/.ssh/eq_pack_key.pub`.

To sign a pack:

```bash
ssh-keygen -Y sign -f ~/.ssh/eq_pack_key -n eq-crisis-pack us.yaml
```

## 4. Not covered
- The signature says who approved a file, not that its numbers are right. Checking numbers against official sources is T-S1-15.
- Someone who can edit files on this Mac can edit the database or the signer list. The checks above guard against mistakes and bad downloads, not a person with access to the account.
- File 13 rule V4 also says the person is told when a primary number changes. Nothing does that yet.
- Online refresh (T-S1-13), choosing and wording what the person sees (T-S1-14), and the generic text for unknown countries are not here.
