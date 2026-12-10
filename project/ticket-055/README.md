# Ticket 055: expose version introspection in uncrash CLI entry points

- **ID**: ticket-055
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

`wellman check` warned PYTHON-DIST-002 for both entry points (`uncrash`,
`close-last-pycharm`): no `--version`. Add `--version` reporting the three
facts: installed distribution metadata, the checkout `VERSION` file, and their
parity (`match`, `MISMATCH` or `unverifiable`), plus the imported package path.

## Acceptance criteria

- [x] AC-01: `uncrash --version` and `close-last-pycharm --version` exit 0 with the three facts.
- [x] AC-02: A metadata/VERSION mismatch is reported as `MISMATCH`.
- [x] AC-03: `wellman check` no longer reports PYTHON-DIST-002.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue the pending uncrash follow-ups, including the `wellman check` warnings.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
