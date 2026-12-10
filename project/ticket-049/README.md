# Ticket 049: fix capture budget via profile max age and multi-tab gnome-terminal launch

- **ID**: ticket-049
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

On 2026-12-10 a gnome-terminal window with ~13 agent tabs was closed and
`uncrash` could not restore it: `uncrash list` was empty because every daemon
capture since at least 2026-12-01 failed with `UNCRASH-CAPTURE-BUDGET`
(2662 failures). The configured `codex-sessions` (15.1 GiB) and `agy-sessions`
(15.7 GiB) profiles together exceed `UNCRASH_MAX_BYTES` (16 GiB), so no
snapshot — and therefore no `session_hosts` terminal-tab record — was kept.
Raising the budget is not viable (host disk 96% full).

Restoring by hand also exposed that `preview --launch-tabs` / `launch_script`
put `-- bash -c 'exec bash'` after each `--tab`; gnome-terminal treats `--` as
the end of all options, so only the first tab ever opened.

Scope:

1. Optional per-profile `max_age_seconds` (60 s .. 10 years): files whose mtime
   is older are skipped (counted in `excluded_entries`); explicit
   `sqlite_backup_files` are never skipped.
2. Terminal tab plans carry no per-tab command, so every recorded tab opens a
   plain login shell in its recorded directory within one window.

## Acceptance criteria

- [x] AC-01: A profile with `max_age_seconds` captures only fresh files and the
  snapshot succeeds where the unfiltered profile exceeds the byte budget.
- [x] AC-02: Explicit `sqlite_backup_files` are captured regardless of age;
  invalid `max_age_seconds` values are refused.
- [x] AC-03: `launch_terminal_tabs` and `launch_script` contain no `--` and one
  `--tab` per recorded tab; no provider command is attached.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked (in Polish,
"tak") to open a ticket in uncrash and fix both the failing snapshot capture
and the multi-tab terminal launch.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
