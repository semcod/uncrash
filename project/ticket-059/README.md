# Ticket 059: turn legacy APX doc path into a docs redirect map

- **ID**: ticket-059
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

ticket-057 replaced the managed document at `app/uncrash-recovery/doc/README.md`
with a plain README, and ticket-058 moved its body to
`docs/information/uncrash-apx-recovery.md`. A trusted `check.py --base` from
before the move then reports `DOCS_METADATA` for the old path, because a
managed document must stay managed. wellmanifest/docs supports this migration
with a `wellmanifest.docs/redirect/v1` map: the old path keeps its heading and
links only to the canonical target, and its version rises (2 → 3).

## Acceptance criteria

- [x] AC-01: docs `check.py --base` before ticket-057 no longer flags the old path.
- [x] AC-02: docs `check.py --base origin/main` passes.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-11 the user asked to finish the work
("dokończ").

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
