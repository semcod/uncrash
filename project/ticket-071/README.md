# Ticket 071: Expose terminal plan and restore over REST and MCP

- **ID**: ticket-071
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

Expose `uncrash.conversations` (`select_conversations` and `launch`) over the
existing FastAPI loopback REST API (`127.0.0.1:8795`) and MCP server so local
clients such as the Heyasa² desktop application can inspect closed terminal
sessions and restore them with explicit confirmation.

- `GET /api/v1/terminal/plan` — strictly read-only dry-run plan returning
  `uncrash.conversation-plan/v1` (including `unrestored` and `skipped_open`).
- `POST /api/v1/terminal/restore` — executes `launch(...)` with strict boolean
  validation (`StrictBool`) for `include_open` and `dry_run`.
- MCP tools `uncrash_terminal_plan` and `uncrash_terminal_restore`.

Follow-up outside this workstream: registering these endpoints in
`.governance/api-registry.json` and regenerating `src/registry/generated/*`
requires a separate `governance` + `application` ticket pair so
`test_api_registry_drift.py` and `test_uncrash_registries_dsl.py` stay valid.

## Acceptance criteria

- [x] AC-01: `GET /api/v1/terminal/plan` and MCP `uncrash_terminal_plan` return the dry-run `uncrash.conversation-plan/v1` payload without launching processes.
- [x] AC-02: `POST /api/v1/terminal/restore` and MCP `uncrash_terminal_restore` validate inputs (`open_as`, `limit`, `providers`, `last`, strict booleans) and invoke `conversations.launch`.
- [x] AC-03: Unit, API, registry drift, and Policy DSL parity tests pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 54 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
