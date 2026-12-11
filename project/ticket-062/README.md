# Ticket 062: alert on consecutive failed snapshot captures

- **ID**: ticket-062
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

From 2026-12-01 to 2026-12-10 every capture failed with
`UNCRASH-CAPTURE-BUDGET` while `uncrash.service` stayed `active`. The only
signal was `capture-failed` lines in the journal, so the failure was found only
after a terminal had been lost
(`docs/ANALYSIS/UNCRASH_TERMINAL_RECOVERY_INCIDENT_20261210.md`).

- `src/uncrash/alerts.py`: an edge-triggered `CaptureAlert`. After 3
  consecutive failed captures it sends one critical desktop notification
  (`notify-send`, best effort) with the stable code and the runbook path. After
  the next success it sends one recovery notice.
- `run_daemon` prints matching `capture-alert` / `capture-recovered` JSON lines,
  so journal readers (Heyasa, monitors) see the same edges.
- Messages carry only codes and counts, never paths, application data or
  exception text. A missing desktop or `notify-send` is reported as
  `notified: false`, never as a capture error.

## Acceptance criteria

- [x] AC-01: The alert fires exactly once at the threshold and recovers exactly once.
- [x] AC-02: A success before the threshold resets without notification.
- [x] AC-03: The daemon emits failed ×3 → alert → snapshot → recovered, and
  private exception text never reaches a notification.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-11 the user asked to continue
("kontynuuj") with the proposed alert for failed captures.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
