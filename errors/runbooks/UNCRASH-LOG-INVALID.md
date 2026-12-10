# UNCRASH-LOG-INVALID: Diagnostic event log cannot be appended

## Error DSL

```log-error-dsl
{"category":"CHAIN","causes":["The hourly stream exceeded UNCRASH_LOG_MAX_HOURLY_BYTES","The stream file is not private or not owned by the user","A row in the stream breaks canonical bytes, sequence or hash chaining"],"code":"UNCRASH-LOG-INVALID","doNot":["Do not edit or truncate a published event stream to repair the chain","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"Capture may have succeeded, but uncrash could not append its hash-chained wellmanifest.logs event, so the diagnostic history for this hour is incomplete. Existing evidence is preserved and append is refused.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Inspect logs/uncrash-YYYYMMDD-HH.jsonl permissions (0600, owned by the user)","Keep the invalid stream file as evidence; the next hour starts a new stream","Raise UNCRASH_LOG_MAX_HOURLY_BYTES only if a legitimate event rate exceeds it"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Diagnostic event log cannot be appended","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-LOG-INVALID"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- The hourly stream exceeded UNCRASH_LOG_MAX_HOURLY_BYTES.
- The stream file is not private or not owned by the user.
- A row in the stream breaks canonical bytes, sequence or hash chaining.

## Meaning

Capture may have succeeded, but uncrash could not append its hash-chained wellmanifest.logs event, so the diagnostic history for this hour is incomplete. Existing evidence is preserved and append is refused.

## Safe resolution

1. Inspect logs/uncrash-YYYYMMDD-HH.jsonl permissions (0600, owned by the user).
2. Keep the invalid stream file as evidence; the next hour starts a new stream.
3. Raise UNCRASH_LOG_MAX_HOURLY_BYTES only if a legitimate event rate exceeds it.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not edit or truncate a published event stream to repair the chain. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-LOG-INVALID` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
