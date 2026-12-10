# Ticket 053: align operation protocols with real bindings and guard api registry drift

- **ID**: ticket-053
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

`OPERATIONS_REGISTRY` in `src/uncrash/api.py` claimed `cli` for all 14
operations, and `tests/test_api.py` enforced that claim, but six of them have no
CLI subcommand (workspaces list/create/close, virtualization engines,
system gpu/applications). ticket-052 recorded them as `gaps` in
`.governance/api-registry.json`.

- Declare `["rest", "mcp"]` for those six operations.
- `tests/test_api_registry_drift.py`: the committed registry must list exactly the
  code operations and protocols, and every REST route, MCP tool and CLI
  subcommand it binds must exist.

## Acceptance criteria

- [x] AC-01: No operation claims a protocol it cannot serve.
- [x] AC-02: Registry drift (operation, route, tool or CLI command) fails the tests.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue the pending uncrash follow-ups; this is the follow-up named in ticket-052.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
