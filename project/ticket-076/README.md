# Ticket 076: Fix capture budget diagnostics, opt-in skip, and jsonl streaming

- **ID**: ticket-076
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2027-01-01

## Goal and scope

Authorized by the owner request ("napraw uncrash, popraw jego dzialanie i
zaleznosci") after 146 consecutive `UNCRASH-CAPTURE-FAILED` errors blocked all
snapshots from 2026-12-29 onward because a single 784 MiB Codex `.jsonl`
transcript exceeded `UNCRASH_MAX_FILE_BYTES=512 MiB`.

1. Distinguish non-regular files from oversized files in `Store._capture_once`
   so oversized files emit `UNCRASH-CAPTURE-BUDGET` (not generic
   `UNCRASH-CAPTURE-FAILED`), and persist a privacy-safe `capture-error.json`
   (`0600`, no paths or content).
2. Add opt-in `UNCRASH_SKIP_OVERSIZED_FILES` / `skip_oversized_files`
   (default `false`) so a single oversize non-required file does not prevent
   capturing the remaining profiles and `session_hosts` metadata.
3. Stream uncompressed, unencrypted `.jsonl` captures in fixed 1 MiB chunks in
   `snapshot.rs` so large transcripts stay well under `MemoryMax=1500M` while
   preserving prefix verification and partial trailing-line truncation.

## Acceptance criteria

- [x] AC-01: Pre-scan oversized regular files raise `'Snapshot file byte budget exceeded'`, map to `UNCRASH-CAPTURE-BUDGET`, and write `0600` path-free `capture-error.json`.
- [x] AC-02: `skip_oversized_files` defaults to `False`; when explicitly enabled it skips oversized non-required files while still refusing symlinks, non-regular entries, and oversized explicit `sqlite_backup_files`.
- [x] AC-03: `snapshot.rs` streams uncompressed, unencrypted `.jsonl` files in 1 MiB chunks and preserves append/partial-line truncation and rewrite detection.
- [x] AC-04: Regression tests and governance checks pass in the isolated ticket worktree.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 56/100 |
| Complexity | M |
| Estimated effort | 57 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
