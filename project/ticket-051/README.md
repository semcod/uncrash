# Ticket 051: carry forward ticket-048 standard requirements and errors catalog

- **ID**: ticket-051
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

ticket-048 (agent:gemini, 2026-10-27) synced `.governance/standard-requirements.json`
with the baseline profile's transitive dependencies and added the
`wellmanifest/logs` error catalog, but it was committed directly on the local
`main` (a7547e2) and never published: no lease, branch, worktree or PR, so the
managed continuation route refused it ("no unique registered checkout").

This ticket supersedes ticket-048 and carries its delivery forward onto the
current `origin/main`:

- `.governance/standard-requirements.json`: add `wellmanifest/dsl` (S4),
  `wellmanifest/lifecycle` (S4) and `wellmanifest/llm` (S3), as in ticket-048.
- `errors/README.md`: the `wellmanifest/logs` error catalog, as in ticket-048.
- `.governance/manifest.json`: `errors/**` owned by `governance` and
  `integration` (ticket-048 also re-assigned `docs/**` and `.governance/**`;
  not carried forward because both are already owned).

The original commit is preserved as annotated tag `archive/ticket-048-a7547e2`
in the primary clone; local `main` was rewound to `origin/main`.

## Acceptance criteria

- [x] AC-01: `wellman check` no longer reports STD-PROFILE-REQ-MISSING,
  STD-DEP-MISSING or GOV-LOGS-MISSING.
- [x] AC-02: `./project/governance-check.sh --base origin/main` passes.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue the pending uncrash follow-ups, which listed the unpublished
ticket-048 commit and the `wellman check` errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
