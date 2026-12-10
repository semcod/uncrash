# Ticket 052: adopt missing standard artifacts from real uncrash interfaces

- **ID**: ticket-052
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

`wellman check` reported six required standards without artifacts: skills,
llm, dsl, nl-dsl-llm, nl-api-llm and poa. Provide each under the
governance-owned `.governance/` discovery paths, describing the interfaces that
really exist:

- `api-registry.json`: generated from `OPERATIONS_REGISTRY` in
  `src/uncrash/api.py`; every REST route, MCP tool and CLI subcommand binding
  was verified against the source. Six operations claim `cli` in the code
  registry but have no CLI command; they are listed under `gaps` instead of
  being bound.
- `skills.json`: the MCP tool surface (`uncrash mcp`).
- `dsl-manifest.json`: the `action://uncrash/restore` URI parsed by
  `contracts.parse_restore_action`.
- `nl-dsl-llm.json` and `llm.json`: uncrash embeds no model; agents use it as a
  tool, with no extra execution authority.
- `poa.json`: the terminal-session recovery process (inspect → list → preview →
  dry-run tab plan → approved tab launch).

Follow-up (application workstream): a drift test binding these files to the
source, and correcting the false `cli` protocol claims in `OPERATIONS_REGISTRY`.

## Acceptance criteria

- [x] AC-01: `wellman check` reports no GOV-SKILLS/LLM/DSL/NL-DSL-LLM/NL-API-LLM/POA error.
- [x] AC-02: Every API registry binding exists in `api.py` or `cli.py`.
- [x] AC-03: `./project/governance-check.sh --base origin/main` passes.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("kontynuuj") to
continue the pending uncrash follow-ups, including the `wellman check` errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
