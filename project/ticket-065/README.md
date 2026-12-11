# Ticket 065: Reuse unchanged SQLite snapshots instead of a full backup each interval

- **ID**: ticket-065
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

Every 30 minutes the daemon ran a full SQLite online backup of every database in
`sqlite_backup_globs`, serialized it in memory, hashed it, and only then saw that
nothing had changed. On the host on 2026-12-11 this meant 1118 Antigravity databases
(4.6 GiB, largest 470 MB): about 5.5 GiB read per snapshot, 40 GiB in 4 h, and a
6.1 GB cgroup memory peak, during a period of swap exhaustion.

The change records the stat signature (dev, inode, size, mtime, ctime) of the
database and of its `-wal`/`-journal` sidecars. The next snapshot hardlinks the
previous plain blob without a backup when that signature is unchanged. Empty
sidecars count as absent. A signature that is too fresh (within 2 s, a coarse-tick
race) or that changed during the backup is never recorded.

## Acceptance criteria

- [x] AC-01: an unchanged database is hardlinked without a backup and restores intact.
- [x] AC-02: a commit into the WAL forces a new backup containing the commit.
- [x] AC-03: a fresh signature is not recorded; a tampered previous blob is not reused.
- [x] AC-04: the full suite passes (603 passed, 9 skipped).

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: the user asked on 2026-12-11 to find and reduce
the load from the host-improvement packages, including uncrash, and on the same
day said "kontynuuj" ("continue") to the remaining open items.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
