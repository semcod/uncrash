# Ticket 063: isolate tests from the user's uncrash environment file

- **ID**: ticket-063
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

Without an explicit `UNCRASH_ENV_FILE`, `runtime_settings` falls back to
`~/.config/uncrash/.env` and also reads `UNCRASH_*` from the process. On
2026-12-11 the live interval was changed from 300 to 1800 s. After that,
`test_daemon_captures_immediately_and_waits_five_minutes` and
`test_capture_duration_does_not_extend_five_minute_start_cadence` failed on the
workstation, on clean `main` too, while passing in a clean environment.

`tests/conftest.py` adds an autouse fixture. It removes inherited `UNCRASH_*`
variables and points `UNCRASH_ENV_FILE` at a missing file in a temporary
directory. Tests that need settings already set them through `monkeypatch`,
which overrides this default.

## Acceptance criteria

- [x] AC-01: With `UNCRASH_ENV_FILE` set to the live file, the two cadence tests pass.
- [x] AC-02: The configuration, installation, native and recovery tests pass unchanged.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-11 the user asked to continue
("kontynuuj"); the gate run for ticket-062 exposed this.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
