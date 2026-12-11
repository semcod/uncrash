# Ticket 061: bind agent conversations and restore them as terminal windows or tabs

- **ID**: ticket-061
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-11

## Goal and scope

After the 2026-12-11 09:44 CET reboot every snapshot row still had
`conversation_binding: unresolved`, and `uncrash preview --launch-tabs` opened
only plain `bash` tabs. Eighteen Claude, Cline, Codex and OpenCode
conversations had to be matched to their session files by hand. Launching five
OpenCode TUIs within three seconds against one 2 GB `opencode.db`, at host load
15, made one of them exit with `Error: database is locked`.

Scope:

- bind conversations at capture time: Claude through
  `<config>/sessions/<pid>.json` fenced by `procStart`, and Cline through the
  hub PID of the client's server process plus the working directory; record
  every conversation live at the snapshot, including ones that cannot be
  attached to one tab;
- detect `opencode` TUI processes as a provider (Python and Rust scanners);
- discover recent conversations from the provider stores (Claude, Claude
  alternate config dirs, Cline, Codex, OpenCode) read-only;
- add `uncrash terminal [all|PROVIDER...] --last restart|<N>m|<N>h|<N>d`
  with `--open-as tab|window|project`, `--dry-run` and `--json`. It skips
  conversations that are already open and validates every ID before it is
  put in a shell command;
- launch tabs sequentially and stagger providers that share one SQLite store.
  Retry once when the agent exits within a few seconds, which covers a
  transient `database is locked` without restarting a session the user quit.

## Acceptance criteria

- [x] AC-01: A snapshot taken while Claude/Cline TUIs run records an exact
  `conversation_id` for each Claude client and the live Cline sessions.
- [x] AC-02: `uncrash terminal all --last restart --dry-run` lists one resume
  command per conversation live before the current boot; `--last 2h` lists
  conversations active in the last two hours that are not open now.
- [x] AC-03: `--open-as tab|window|project` produce one window, one window per
  conversation, and one window per working directory.
- [x] AC-04: IDs failing the strict pattern are never placed in a command;
  OpenCode launches are staggered and an early exit is retried once.
- [x] AC-05: Python and Rust scanners stay in parity with `opencode` added.

## Session authorization

SESSION_EXECUTION_AUTHORIZATION: on 2026-12-11 the user asked ("popraw
uncrash, aby lepiej wiązał dane i przywracał gotowe okna ... uncrash terminal
all --last 2h, --last restart, --open-as window,tab ... zbadaj database is
locked") for this change.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
