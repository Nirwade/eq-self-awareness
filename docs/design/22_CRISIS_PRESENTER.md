# Showing crisis helplines (T-S1-14)

Status: built, not finished. See "Still open".

## What it does
When a message needs crisis details, EQ reads the registry file on this Mac (`crisis_resources.db` in the chat data folder) and fills the reviewed safety message with what it finds. No network, no model.

Run the chat with your country: `uv run eq-chat --country US` (or `IN`). The country is never guessed.

**No real helpline is in the product yet** (T-S1-15), so today every message still uses the generic phrases.

## How an entry is chosen
1. **Emergency number:** every verified one for the country. If there are several, each says what it is for.
2. **Crisis line:** the first of these kinds the country has: crisis line, text line, chat, directory. Every entry of that kind is shown by name, because nothing says which one is the main one. A text line is written "text 12345". If the country has none, or no country is set, the verified international directory (country code `ZZ`) is used.
3. **Region:** an entry for the person's region wins over a national one. Another region's entry is never shown. The chat command has no region option yet.
4. Anything missing becomes a generic phrase ("your local emergency number"). A number is never invented.
5. If the registry file is missing, damaged or locked for more than half a second, the safety message is sent with the generic phrases.
6. The date shown is the oldest check date among the entries. A message without a slot for details never opens the registry.

## Extra words
`src/eq_safety/rules/resource_notes.yaml` holds four: a sentence for details older than 90 days, one for details not yet reviewed, one that states the date when there is no crisis line, and how a text number is written. The first two are added only when the message shows the entry they are about. Shashi approved them for personal use on 2026-12-11.

## Text when there is no entry
The reviewed safety messages with the plain phrases "your local emergency number" and "a local crisis line", repeats removed (D-088 item 13). Shashi approved this text for personal use on 2026-12-11. `tests/test_crisis_resources.py` pins it word for word.

The chat window is for personal use, so it also shows unreviewed seed entries, with that sentence (file 13 section 6, item 5).

## Still open
- **Section 10 tests that need the online refresher** (T-S1-13): fake page with a wrong number, redirect to an unlisted domain, two sources that disagree, changed primary number held, instructions inside page text, canary text in outbound requests.
- The approved reminder says "any time" after the crisis line, even when that line has limited hours. The hours are shown next to the number. Changing the sentence needs a new wording approval.
