# Ticket 066: Adopt wellmanifest/registry Policy DSL v1.1 for errors/logs-error-catalog.v1.json and .governance/api-registry.json (PLF-35610)

- **ID**: ticket-066
- **Planfile**: PLF-35610
- **Owner**: coding-agent
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-15

## Goal and scope

Define declarative `wellmanifest/registry` Policy DSL v1.1 compilation rules in
`src/registry/uncrash-registries.registry.policy` targeting both
`errors/logs-error-catalog.v1.json` (`diagnosticCodes`, 13 entries) and
`.governance/api-registry.json` (`endpoints`, 36 entries), emit deterministic
`repo-json@1` and `toon@1` projections under `src/registry/generated/`, and add
automated digest/parity verification in `tests/test_uncrash_registries_dsl.py`.

## Acceptance criteria

- [x] AC-01: `uncrash-registries.registry.policy` compiles cleanly with `wellmanifest_registry.cli` (`validate`, `build`, `check`, `verify`) and `js/registry-check.mjs` (`entry_count` 13 + 36, `grants_execution_authority == false`), and `pytest`, `./project/governance-check.sh`, and `wellman check` pass.
