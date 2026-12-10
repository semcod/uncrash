# Ticket 058: terminal recovery incident report, canonical APX doc and diagnose runbooks

- **ID**: ticket-058
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

- `docs/ANALYSIS/UNCRASH_TERMINAL_RECOVERY_INCIDENT_20261210.md`: incident
  report for the 2026-12-10 closed terminal (9 days without snapshots, the
  one-tab launch bug, missing Claude/Cline tab detection, and the Cline
  "app disconnected" message). Written after `check.py --prepare` and checked
  with `--deliverable`.
- `docs/information/uncrash-apx-recovery.md`: canonical location of the APX
  document that ticket-057 removed from `app/` (body unchanged; version 3, v1
  scope added, review date renewed).
- `errors/runbooks/` for the five `uncrash diagnose` findings that had no
  runbook (`BACKUP-STALE`, `HOST-BINDING-UNKNOWN`, `MANIFEST-INVALID`,
  `MANIFEST-UNVERIFIED`, `SESSION-FILE-MISSING`). These pages existed only on
  the unmerged ticket-002 backup tag, so the catalog now covers all 13 codes.
- `docs/SERVICE/UNCRASH_SERVICE_OPERATIONS.md` claimed packaged
  `uncrash/errors/{CODE}.md` runbooks that are not in the package. It now
  points to `errors/` and the incident report.

## Acceptance criteria

- [x] AC-01: `logs_check.py error-adoption` passes for 13 codes.
- [x] AC-02: The docs final check passes for both deliverables.
- [x] AC-03: `docs/README.md` indexes the report, the APX document and the runbooks.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue; the host contract requires reports under `docs/` and runbooks under
`errors/`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
