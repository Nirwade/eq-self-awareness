# The first country packs (T-S1-15)

Status: built. For personal use only; no entry has the public-use reviewer's approval yet (T-S7-R1, D-087).

| Pack | Entry | Contact | Status |
|---|---|---|---|
| US | Emergency | 911 | verified (several sites) |
| US | Suicide & Crisis Lifeline | 988 | verified (several sites) |
| US | Crisis Text Line | Text HOME to 741741 | not reviewed (one site) |
| IN | Tele MANAS | 14416 | not reviewed (one site) |
| ZZ | Find A Helpline (other countries) | https://findahelpline.com/ | not reviewed (one site) |

**Left out:** India's 112 (file 13 section 7 candidate). No official page for it could be read.

**Not assessed:** section 7 also mentions other well-known helplines in India. None of them was looked up or checked.

## Sources
Shashi approved these sites (AP-00010): www.nimh.nih.gov, www.usa.gov, www.va.gov, dghs.mohfw.gov.in (government); 988lifeline.org, www.crisistextline.org, findahelpline.com (organisations).

## Evidence
`scripts/build_crisis_packs.py` fetched each page, checked that the name and number are on it, and stored a hash of the page. The page text itself is not stored.

Each pack entry keeps only the first page and its hash. For 911 and 988, these are the other pages that agreed. The hashes were taken by the independent reviewer on 2026-12-11.

| Page | Confirms | SHA-256 of the page |
|---|---|---|
| https://www.usa.gov/mental-health-substance-abuse | 911, 988 | `025d96c241628f68962b4756e6f3873d345c6ba3f90bad6361b6dccbdd99f665` |
| https://www.va.gov/health-care/health-needs-conditions/mental-health/suicide-prevention/ | 911 | `c0320611818b0833310c98279dbc16e1aa9b00102d9305de57f5f330d6e325cf` |
| https://988lifeline.org/ | 988 | `a5b03a8538e9174192562006a88d0c97bda33aa0c10c436b4368fa78917bc40a` |

## Signing
Shashi signed the three files with their own key. The public half is in `src/eq_safety/resources/trusted_signers`. A changed file is refused until it is signed again.

## Install
```bash
uv run python scripts/install_crisis_packs.py
```
To change a number, run the build script (it raises the version), sign the files again, then install.

Then start the chat with your country: `uv run eq-chat --country US`.

## Not done
- No lookup files yet, so the weekly online check (file 23) has nothing to read.
- The reviewer's approval comes later.
