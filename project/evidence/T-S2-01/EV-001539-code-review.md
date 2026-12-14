# Code review T-S2-01, third round (independent reviewer): OK, 0 serious

Temporary directories only; nothing under data/ was touched. 202 tests in the 9 related files pass, ruff clean (the full
suite was not re-run by me). Probes re-run: locked live file is neither replaced nor purged around; restore is refused
while in use; search works after restore; all damage cases and 150 random corruptions restore; a wipe missed by a crash
is done at the next open; an unwritable or locked backup is kept, delete() does not raise, and restoring it does not
bring the memory back; wiped beliefs are recounted; no fd leak; real v1 and v2 files keep their backups through a
delete and restore them; concurrent openers with tombstones pass.

No finding causes loss of live data or brings back a deleted memory in realistic use.

## Should fix (small)
F1. A crash during restore can leave <db>.restoring-journal. tidy and _swap remove only <db>.restoring. Reproduced
(os._exit inside apply_deletions with cache_size=1): the journal holds deleted text and survives reopening, and the
next restore replays it into the new working copy and fails once with "database disk image is malformed" (live file
unchanged, second attempt succeeds). From the code, not reproduced: with two similar backups the replay could mix pages
without an error, because the working copy is not health-checked before os.replace. Fix: unlink the -journal wherever
.restoring is unlinked, and check the working copy before replacing.

## Limits to state, and leave to T-S2-09 / T-S2-10
L1. A deletion not yet applied to a backup (crash before the wipe, or backup locked) comes back if the live file is also
destroyed before the next successful open or wipe: tombstones are the only record (reproduced with a truncated live
file). Needs a durable deletion journal (T-S2-09).
L2. Restore reverts later non-delete changes: archive, don't-raise, restricted, edits that removed text (reproduced for
archive: the memory is searchable again). Worth one line of CLI output after restore.
L3. Restore does not carry tombstones, audit rows or idempotency keys for memories created after the chosen backup.
L4. A damaged raw copy that fails with an OperationalError is kept, possibly with later-deleted text, until the 7-day
purge (from the code). The 7-day purge runs only at open.
