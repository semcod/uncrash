# Ticket 078: Audit and classify stale pending snapshot directories in diagnostics

- **ID**: ticket-078
- **Planfile**: PLF-44601
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2027-01-01

## Goal and scope

`snapshot_health()` skipped every dot-prefixed entry under
`<state>/snapshots`, leaving orphaned `.pending-*` directories invisible to
diagnostics. This ticket adds pure read-only `audit_pending_snapshots()` in
`src/uncrash/diagnostics.py`:

- Uses `lstat` and non-symlink `os.scandir` with a bounded entry budget
  (`max_entries=10000`) to classify `.pending-*` directories as `active` vs
  `stale` (`stale_after_seconds=86400`), summing regular-file byte sizes without
  reading file contents or deleting anything.
- Attaches `pending_snapshots` to `snapshot_health()` (for both Python and
  native Rust worker paths).
- Emits `UNCRASH-PENDING-SNAPSHOT-STALE` in `diagnose()` when
  `stale_count > 0`.

## Acceptance criteria

- [x] AC-01: `snapshot_health` reports `.pending-*` counts, total bytes, and
  oldest age without reading contents or deleting anything.
- [x] AC-02: Unit tests cover active vs stale `.pending-*` entries, symlink
  skipping, entry-cap truncation, and zero deletions.

| Check | Result |
| --- | --- |
| `./project/governance-check.sh` | `GOV-PASS: passed (0 errors, 1 warnings)` |
| `PYTHONPATH=src pytest -q tests/test_diagnostics.py` | `113 passed in 26.94s` |
| Read-only smoke (`~/.local/state/uncrash/snapshots`) | `pending=2, stale=2, total_bytes=1090494464, deleted=false` |
