# Ticket 077: Persist consecutive CaptureAlert failure count across restarts

- **ID**: ticket-077
- **Planfile**: PLF-44602
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2027-01-01

## Goal and scope

`CaptureAlert` stored `failures` and `alerted` only in memory, so daemon
restarts or reboots reset the consecutive failure counter before reaching
`ALERT_AFTER_FAILURES = 3` (or caused duplicate alerts after recovery).

This ticket adds optional `state_path` persistence (`uncrash.capture-alert-state/v1`,
atomic `0600` temp-file write + `os.replace`, `O_NOFOLLOW`, `<= 16 KiB`, strict
schema/type validation failing safe to `(0, False)`) and wires `run_daemon` to
`store.root / "capture-alert-state.json"`. Only the stable error code and counts
are persisted; never paths, application data, or exception text.

## Acceptance criteria

- [x] AC-01: Consecutive failures and alerted state survive daemon restarts,
  corrupt/symlink state files fail safe, mode is `0600`, and existing callers
  without `state_path` remain unchanged.

| Check | Result |
| --- | --- |
| `./project/governance-check.sh` | `GOV-PASS: passed (0 errors, 1 warnings)` |
| `PYTHONPATH=src pytest -q tests/test_capture_alert.py tests/test_capture_diagnostics.py` | `24 passed in 10.29s` |
