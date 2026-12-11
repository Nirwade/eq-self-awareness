# T-S1-14 re-review v2 (reviewer, 2026-12-11): PASS, 0 serious

Suite 3098 passed, 16 xfailed; ruff clean. Probes with invented packs.

Round 1 findings:
1. Locked database: fixed. 0.54 s then generic text; messages without detail slots take 0.0 s and never open it.
2. Text number not saying to text: fixed for a bare number, see new finding A.
3. Several crisis lines: fixed, all of the preferred kind are shown by name.
4. Notes on entries not shown: fixed.
5. Missing date: fixed ("Details checked DATE."), oldest date used.
6. Country error text: fixed in the real command.

Also: generic text identical to HEAD for all seven messages; 1225 reads on 6 threads during 30 pack installs all had
the number (slowest 0.026 s); empty and garbage registry give the generic text.

New, not serious:
A. A text line stored in the other allowed form, "Text HOME to 55501", renders "text Text HOME to 55501". The number
   and the action are still right, but fix it: add the word only when the contact does not already start with "Text ".
   File 13's US candidate Crisis Text Line is likely to be stored this way.
B. resource_notes.yaml is now read for every shown entry, so a broken file would drop all numbers (tests would catch
   a broken shipped file).

Criteria 2 and 3 remain open as stated; the task stays in progress.
