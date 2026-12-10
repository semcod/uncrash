# UNCRASH-BACKUP-STALE: Last complete snapshot is older than two configured intervals

## Error DSL

```log-error-dsl
{"category":"SAFETY","causes":["Every capture fails with a capture-failed code (2026-12-01..10: UNCRASH-CAPTURE-BUDGET)","The daemon is stopped or stuck in a long capture"],"code":"UNCRASH-BACKUP-STALE","doNot":["Do not log chat bodies, credentials or full process environments","Do not treat a running service, a process count or a summary row as proof of recoverability"],"meaning":"uncrash.service may be active while no capture succeeds. The newest checksum-verified manifest is older than two snapshot intervals, so a crash now would restore old state or nothing.","owner":"service:uncrash","relatedEventTypes":["validation_failed"],"remediation":["Read the latest capture-failed code in journalctl --user -u uncrash.service and follow its runbook","Run one capture in the foreground with uncrash snapshot to confirm the fix","Restart only uncrash.service"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Last complete snapshot is older than two configured intervals","verification":["uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY","uncrash --state ~/.local/state/uncrash list"],"version":1}
```

## Situation

`uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` lists `UNCRASH-BACKUP-STALE` in its findings. The diagnostic report stays private
in the new output directory. Likely causes:

- Every capture fails with a capture-failed code (2026-12-01..10: UNCRASH-CAPTURE-BUDGET).
- The daemon is stopped or stuck in a long capture.

## Meaning

uncrash.service may be active while no capture succeeds. The newest checksum-verified manifest is older than two snapshot intervals, so a crash now would restore old state or nothing.

## Safe resolution

1. Read the latest capture-failed code in journalctl --user -u uncrash.service and follow its runbook.
2. Run one capture in the foreground with uncrash snapshot to confirm the fix.
3. Restart only uncrash.service.

## Verification

Run `uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` again with a new directory: the finding must be gone, or remain
with an explained, accepted cause.

## Do not

Do not log chat bodies, credentials or full process environments. Do not treat a running service, a process count or a summary row as proof of recoverability.

## Related events

`validation_failed` when a diagnostic run cannot establish a recoverable state.
