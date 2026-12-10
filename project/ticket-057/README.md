# Ticket 057: point APX recovery doc to its canonical docs location

- **ID**: ticket-057
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

The wellmanifest/docs preflight refuses every new report in this repository
because `app/uncrash-recovery/doc/README.md` carries a docs-profile header
(`id: uncrash-apx-recovery`) outside `docs/` (expected
`docs/information/uncrash-apx-recovery.md`, linked from `docs/README.md`).

Replace that page with a short app README that points to the canonical location.
The integration workstream moves the document body (from the parent commit) to
`docs/information/uncrash-apx-recovery.md` and indexes it, so the content is
not duplicated in two directories.

## Acceptance criteria

- [x] AC-01: No docs-profile document remains under `app/`.
- [x] AC-02: The app README links the canonical document and the user manual.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue; the host contract requires reports under `docs/` via the docs preflight.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
