# UNCRASH-CAPTURE-FAILED: Snapshot capture failed for an unclassified reason

## Error DSL

```log-error-dsl
{"category":"RUNTIME","causes":["A selected file is not a bounded regular file (larger than UNCRASH_MAX_FILE_BYTES on the Python engine, a socket or a device)","An application state directory is missing","Application data contains a symlink, which capture refuses"],"code":"UNCRASH-CAPTURE-FAILED","doNot":["Do not loosen the symlink or regular-file refusal","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"The capture raised an error without a more specific stable code. No snapshot was written; previous complete snapshots are retained.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Run uncrash diagnose --output NEW_PRIVATE_DIRECTORY and read its backup health section","Run the capture once in the foreground with uncrash snapshot to see the bounded error text locally","Fix the profile (state_dir, include_globs) or the offending file, then restart uncrash.service"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Snapshot capture failed for an unclassified reason","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-CAPTURE-FAILED"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- A selected file is not a bounded regular file (larger than UNCRASH_MAX_FILE_BYTES on the Python engine, a socket or a device).
- An application state directory is missing.
- Application data contains a symlink, which capture refuses.

## Meaning

The capture raised an error without a more specific stable code. No snapshot was written; previous complete snapshots are retained.

## Safe resolution

1. Run uncrash diagnose --output NEW_PRIVATE_DIRECTORY and read its backup health section.
2. Run the capture once in the foreground with uncrash snapshot to see the bounded error text locally.
3. Fix the profile (state_dir, include_globs) or the offending file, then restart uncrash.service.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not loosen the symlink or regular-file refusal. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-CAPTURE-FAILED` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
