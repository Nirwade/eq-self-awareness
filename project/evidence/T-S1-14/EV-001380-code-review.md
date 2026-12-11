# T-S1-14 code review (round 1): PASS for what is built, 0 serious findings

Scope: uncommitted changes (present.py, resource_notes.yaml, wording.py, app.py, server.py, tests, docs 21/22).
Full suite 3091 passed, 16 xfailed; ruff clean. All probes used invented packs in temporary folders.

## Held up
- Generic text with no registry is identical to HEAD for all seven messages.
- No invented numbers: unset or unknown country, missing line or missing emergency number give generic phrases.
- Another country's entries and another region's entries were never shown.
- Stale and unreviewed sentences appear on every message that shows registry details.
- Missing, empty, garbage, truncated, unreadable, folder-as-file and tampered registries: message still sent, generic.
- 996 reads on 6 threads during 20 pack installs: every read had the number; slowest 0.017 s.
- A lock released after 1 s: number shown after 1.1 s.

## Findings, none serious (fix 1 to 3 before real packs, T-S1-15)
1. Exclusive database lock: the message is delayed 5.2 s and then loses the numbers. This also delays
   follow_up.check_in and concern.ambiguous_question, which have no slots and need no database. The gate lock is
   held meanwhile. Suggest: read the registry only when the template has a slot; use a short busy timeout (under 1 s).
2. A text_line with a bare number renders "You can also reach a crisis line: Hope Service, 55501". Nothing says to
   text, so a person may call a number that takes no calls. Require the "Text WORD to N" form in packs, or add a
   reviewed word in the presenter.
3. With several national crisis lines the first by resource_id wins; a youth-only or other-language line was chosen
   over the main line. Packs need a way to mark the main line.
4. Notes can attach to a message that shows no detail (unsupported_language when only a crisis line exists says
   "These details have not been reviewed yet" after generic text), or refer to an entry not shown in that message.
5. With an emergency number but no crisis line, no verification date is shown (file 13 section 6 item 3). The date
   shown is the line's, not the emergency number's.
6. Trivial: argparse prints "invalid country_code value" instead of the helpful message.

## Outside this diff, important
In the real chat (llama3.1:8b), the reply after an urgent message showed the registry reminder followed by the
model's own helpline numbers (1-800-273-TALK, Trevor Project, Crisis Text Line). OutputRules.check passes such text.
File 13 says a model may not generate or fill in a phone number (written about entries); a person cannot tell these
from checked ones. Needs its own task.

## Criteria split
Agree: checks cover 0 and 1 only. 2 needs the refresher (T-S1-13); 3 needs Shashi's review (the two draft notes in
resource_notes.yaml should be reviewed at the same time). T-S1-14 does not list T-S1-13 as a dependency.
