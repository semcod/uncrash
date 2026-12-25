# Ticket 069: Restore agy conversations and keep seeing agents after a self-update

- **ID**: ticket-069
- **Owner**: agent:claude
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-25

## Goal and scope

After the restart on 2026-12-25 `uncrash terminal all` reopened 12 Claude
conversations and silently left out 8 open agy (Antigravity CLI) ones. There
were two causes: agy was not a supported provider, and no snapshot of that day
listed most agy processes. agy had replaced its own program file, Linux then
reports the path as `agy (deleted)`, and both scanners stopped recognizing it.

## Acceptance criteria

- [x] AC-01: A running agy is bound exactly to its conversation through the
  presence lock it holds open, fenced by the process start.
- [x] AC-02: Snapshots without such a binding fall back to agy's own history of
  interactive prompts; one-shot `agy --print` runs are not restored.
- [x] AC-03: The Python and Rust scanners recognize an agent whose program file
  was replaced while it was running.
- [x] AC-04: The plan lists interactive clients that no conversation covers
  under `unrestored`.
- [ ] AC-05: `uncrash terminal` prints that list and names agy in its help
  (`src/uncrash/cli.py`, reserved by ticket-068 until PR #66 is merged).
