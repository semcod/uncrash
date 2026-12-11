# Ticket 060: pin wellmanifest docs 68b1ded with logs runbook discovery fix

- **ID**: ticket-060
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

With the old pin (19efafb), docs `check.py --base` flags all 13 runbooks under
`errors/runbooks/` with `DOCS_METADATA`. wellmanifest/docs#31 (merge
68b1dedf00b88649ad6fff9e309554d5ee5478d2) exempts code-named pages that
contain a `log-error-dsl` fence. Update `.governance/docs.json` to that
revision and its policy digest.

Depends on wellmanifest/wellman#165: until it is installed, `wellman check`
reports GOV-DOCS-DRIFT for this pin.

## Acceptance criteria

- [x] AC-01: docs `check.py --base` from before the runbooks (ticket-055 merge)
  and from `origin/main` both return `ok: true`, with the incident report and
  the APX document as deliverables.
- [x] AC-02: `wellman check` with wellman#165 shows no GOV-DOCS-DRIFT.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-11 the user asked to finish the
docs#30 follow-up ("dokończ").

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
