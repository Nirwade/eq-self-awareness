# Code review T-S2-01, second round (independent reviewer): NOT OK, 2 serious

Temporary directories only; nothing under data/ was touched. 195 tests pass in the 9 related files; 40 concurrent opens
pass. The three serious findings of EV-001529 are fixed (re-probed: locked file is not overwritten; restore is refused
while in use; stale index files are removed). .restoring cleanup, rollback keeps backups, and newer-version refusal work.

## Serious (both introduced by the fixes)
S1. A deletion can stay undone in the backups for good. forget_in_backups runs after COMMIT and only from an
in-memory list. Reproduce: replace forget_in_backups with os._exit in a child and delete a memory: live file has it
removed, the backup still holds the text, reopening does not retry, delete again says NotFound, and restoring that
backup brings the memory back and search returns it. Same result for any exception or Ctrl-C during the wipe (check
plus VACUUM of every backup takes time). If it raises (junk backup in a folder made read-only -> PermissionError),
delete() reports failure after it has committed, MemorySearch.delete skips index.remove, and with turbovec the next
search raises KeyError. Fix: make it repeatable from durable state - at open (tidy) and after restore, wipe every
memory that is 'deleted' in the live file (carry the replaced file's tombstones into a restored one), or journal the
pending wipe in the delete transaction; do not let a wipe error escape delete().
S2. restore fails on damaged databases, the case it is for. is_damaged() now treats every OperationalError and an
empty file as not damaged, so _swap calls make_backup on a file it cannot read. Reproduced: live file truncated to 0
bytes -> "no such table: meta"; bad schema format number (bytes 44-47) -> "unsupported file format"; random byte
damage: 27 of 150 restores fail (OperationalError from make_backup/version_of, UnicodeDecodeError from
_meta(db_path, "index_version")). The round-one code raw-copied the file in the first two cases. Fix: after the lock
checks, if make_backup fails for any reason other than busy/locked, keep a raw copy and continue; _meta must also
catch ValueError. Add tests for the empty and unreadable file.

## Should fix
F1. A backup that is only locked is removed by a delete (reproduced: BEGIN EXCLUSIVE on the backup); a full disk during
VACUUM would likewise remove every backup. Contradicts "locked is never damaged"; retry or leave and re-wipe later.
F2. tidy() purges old backups while the live file is locked, i.e. unchecked (reproduced). "Could not check" should keep.
F3. A wiped backup keeps the deleted memory's evidence links active: after restore a belief still counts it
(support_count 1, "possible"; live file 0, "unknown").
F4. A store that is never closed, or a MemorySearch.open that raises (ModelMismatch), keeps the lock fd for the life of
the process: restore is then refused in that process; 50 unclosed stores leak 50 fds. Close the store on failed open.

## Minor
VACUUM of a backup uses the system temp folder (spec 08 s9 asks for a folder inside the data folder). The wiped-memory
list is not cleared if COMMIT itself fails. The 7-day limit applies only at open (now stated).
