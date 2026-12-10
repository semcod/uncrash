# UNCRASH-MANIFEST-INVALID: A snapshot manifest failed validation

## Error DSL

```log-error-dsl
{"category":"CHAIN","causes":["Interrupted write or disk error","Manual edit or partial copy of the snapshot store"],"code":"UNCRASH-MANIFEST-INVALID","doNot":["Do not log chat bodies, credentials or full process environments","Do not treat a running service, a process count or a summary row as proof of recoverability"],"meaning":"A stored snapshot has a missing or mismatched checksum, a wrong identity or an invalid capture time, so it cannot be used for restore.","owner":"service:uncrash","relatedEventTypes":["validation_failed"],"remediation":["Keep the invalid snapshot as evidence and restore from another valid snapshot","Check the filesystem holding ~/.local/state/uncrash for errors"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"A snapshot manifest failed validation","verification":["uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY","uncrash --state ~/.local/state/uncrash list"],"version":1}
```

## Situation

`uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` lists `UNCRASH-MANIFEST-INVALID` in its findings. The diagnostic report stays private
in the new output directory. Likely causes:

- Interrupted write or disk error.
- Manual edit or partial copy of the snapshot store.

## Meaning

A stored snapshot has a missing or mismatched checksum, a wrong identity or an invalid capture time, so it cannot be used for restore.

## Safe resolution

1. Keep the invalid snapshot as evidence and restore from another valid snapshot.
2. Check the filesystem holding ~/.local/state/uncrash for errors.

## Verification

Run `uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` again with a new directory: the finding must be gone, or remain
with an explained, accepted cause.

## Do not

Do not log chat bodies, credentials or full process environments. Do not treat a running service, a process count or a summary row as proof of recoverability.

## Related events

`validation_failed` when a diagnostic run cannot establish a recoverable state.
