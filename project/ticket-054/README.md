# Ticket 054: mark uncrash as a private never-published package

- **ID**: ticket-054
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

`wellman check` warned PYTHON-GOAL-001: a distributable package without
`goal.yaml` publishing config. uncrash is a local recovery service that handles
private session data; it is installed from a checkout into
`~/.local/share/uncrash/releases/<sha>/venv` and never published to a package
index. Declare that with the `Private :: Do Not Upload` classifier, which also
makes PyPI reject an accidental upload.

## Acceptance criteria

- [x] AC-01: `wellman check` no longer reports PYTHON-GOAL-001.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue the pending uncrash follow-ups, including the `wellman check` warnings.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
