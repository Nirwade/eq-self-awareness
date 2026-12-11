# Online refresh of crisis helplines (T-S1-13)

Status: built. **No real source is in the product yet** (the first packs and lookup files are task T-S1-15).

## What it does
Ahead of time, it opens the official web pages listed for your country and checks that the numbers EQ holds are still the ones those pages give. At the moment of a crisis nothing is fetched.

## What has to be true before anything is fetched
1. You turned it on (permission `crisis_resource_lookup`, off by default, kept in the consent ledger).
2. The domain is a source in the signed country pack.
3. The domain is on this Mac's network allow-list, which you fill with the `allow` command.
4. A signed lookup file says which page and which text pattern to read.

```bash
uv run python -m eq_safety.resources.refresh --data-dir DIR on
```
```bash
uv run python -m eq_safety.resources.refresh --data-dir DIR allow US
```
```bash
uv run python -m eq_safety.resources.refresh --data-dir DIR run US
```

It also runs weekly while `eq-chat --country ..` is open.

## What is sent
A plain web request for the page, with the client name `eq-crisis-lookup` and a language. No cookies, no proxy, nothing about you. The log keeps the domain, the time and the result.

## What happens with what it reads
| Result | Effect |
|---|---|
| Two sources, or one government source, give the number EQ holds | Entry renewed, with the evidence stored |
| One non-government source only | Nothing changes |
| Sources disagree | Held as `pending`; the old number stays; the chat shows a notice at next start |
| Two sources, or one government source, give a new emergency number or crisis line | Held as `pending` the same way |
| Two sources give a new text line, chat or directory address | Updated; any earlier reviewer approval is removed |
| Page down, blocked, redirected to an unapproved site or unclear | Nothing changes |
| A new country pack is installed while pages are loading | Nothing from this run is written for the changed entry |

After a redirect, the source is the site that actually served the page. A whole page must arrive within 30 seconds.

A held change is approved by installing a new signed country pack. There is no button for it yet.

## Limits
- The refresher only checks entries that exist; it never creates one.
- "Independent sources" means two different domains. A person has to pick domains that really are independent.
- The pattern in the lookup file decides what is read. A page redesign makes the lookup fail, and the entry grows old and gets the out-of-date warning after 90 days.
- The allow-lists check names. They do not check which internet address a name points to; the certificate check covers that.
