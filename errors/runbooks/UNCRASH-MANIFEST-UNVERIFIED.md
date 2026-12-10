# UNCRASH-MANIFEST-UNVERIFIED: Backup freshness could not be verified

## Error DSL

```log-error-dsl
{"category":"CHAIN","causes":["The store is empty","All snapshots are encrypted and diagnose ran without the key"],"code":"UNCRASH-MANIFEST-UNVERIFIED","doNot":["Do not log chat bodies, credentials or full process environments","Do not treat a running service, a process count or a summary row as proof of recoverability"],"meaning":"No checksum-verified plaintext manifest was available (for example only encrypted manifests), so diagnose cannot state whether backups are fresh.","owner":"service:uncrash","relatedEventTypes":["validation_failed"],"remediation":["List snapshots with uncrash list","Run diagnose with access to the snapshot key or capture a fresh snapshot"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Backup freshness could not be verified","verification":["uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY","uncrash --state ~/.local/state/uncrash list"],"version":1}
```

## Situation

`uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` lists `UNCRASH-MANIFEST-UNVERIFIED` in its findings. The diagnostic report stays private
in the new output directory. Likely causes:

- The store is empty.
- All snapshots are encrypted and diagnose ran without the key.

## Meaning

No checksum-verified plaintext manifest was available (for example only encrypted manifests), so diagnose cannot state whether backups are fresh.

## Safe resolution

1. List snapshots with uncrash list.
2. Run diagnose with access to the snapshot key or capture a fresh snapshot.

## Verification

Run `uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` again with a new directory: the finding must be gone, or remain
with an explained, accepted cause.

## Do not

Do not log chat bodies, credentials or full process environments. Do not treat a running service, a process count or a summary row as proof of recoverability.

## Related events

`validation_failed` when a diagnostic run cannot establish a recoverable state.
