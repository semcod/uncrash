# Ticket 056: error runbooks and terminal recovery incident report

- **ID**: ticket-056
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

uncrash emits eight stable diagnostic codes (`events.error_code`,
`runtime.run_daemon`) but `errors/` had only an empty README. On 2026-12-10
`UNCRASH-CAPTURE-BUDGET` failed every capture for over a week with no runbook.

- `errors/runbooks/<CODE>.md` for all eight codes (`wellmanifest.logs/error/v1`
  `log-error-dsl` block plus the required sections), grounded in the actual
  error messages in `store.py`, `events.py` and `runtime.py`.
- `errors/logs-error-catalog.v1.json`: adopter catalog (namespace `UNCRASH`,
  pinned to the canonical logs contract digest). Runbooks live in
  `errors/runbooks/` because the logs validator accepts only code-named pages in
  the errors directory, while `wellman check` requires `errors/README.md`.
- `errors/README.md`: index of the codes.

The incident report under `docs/ANALYSIS/` is deferred: the docs preflight is
blocked by the pre-existing misplaced document
`app/uncrash-recovery/doc/README.md` (application workstream).

## Acceptance criteria

- [x] AC-01: `logs_check.py error-adoption` passes for all eight codes.
- [x] AC-02: `errors/README.md` indexes every runbook.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue; the host contract requires error runbooks under `errors/`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
