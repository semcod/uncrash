# Ticket 050: detect native claude and cline sessions as terminal tabs

- **ID**: ticket-050
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-10

## Goal and scope

After ticket-049 the first successful snapshot (2026-12-10 09:28 UTC) recorded
only 2 terminal tabs while 15 agent sessions ran in gnome-terminal tabs.
Provider detection (Python `diagnostics.session_hosts` and the Rust
`--session-hosts` worker) used only the executable basename:

- native Claude Code runs as `~/.local/share/claude/versions/<version>`, so the
  basename is the version string and no Claude tab was recorded;
- Cline (`@cline/cli-linux-x64/bin/cline`) was not a known provider;
- `claude --chrome-native-host` produced a bogus terminal-less Claude tab.

Scope: recognise `<provider>/versions/<version>` executables and `cline` in both
scanners; classify `--cline-hub-daemon` and `--chrome-native-host` as `server`.

## Acceptance criteria

- [x] AC-01: Native versioned Claude and Cline TUI processes with a PTY are
  `client` rows and become preview terminal tabs.
- [x] AC-02: Cline hub daemon and Claude Chrome native host are `server` rows
  and produce no tab; an unknown `*/versions/*` executable is not a provider.
- [x] AC-03: Rust and Python scanners return identical rows (parity test).

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-10 the user asked ("wykonaj") to
carry out the uncrash follow-ups after ticket-049, including restoring terminal
tabs of all agent sessions.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
