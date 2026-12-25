# Ticket 068: Session store preflight command (continues ticket-067)

- **ID**: ticket-068
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-25

## Goal and scope

Deliver the work that `agent:opencode` finished in ticket-067 on 2026-12-19 but
never committed. The source and tests are unchanged from that checkout. The
owner approved the takeover on 2026-12-25.

`uncrash session-check <path> [--max-bytes N]` is a read-only check of one
SQLite, JSONL or flat-file session store. It prints a
`wellmanifest/session-recovery` v0.1.0 `sessionDescriptor` and exits 0 only when
the store is healthy.

## Acceptance criteria

- [x] AC-01: Healthy, corrupted, missing and oversized stores return a
  schema-conformant descriptor with bounded reads and a SHA-256 checksum, and
  the source file is not modified.
- [x] AC-02: Symlinked paths are refused, and malformed SQLite or JSONL never
  raises an unhandled exception.
- [x] AC-03: `tests/test_session_recovery_preflight.py` and the full suite pass.
