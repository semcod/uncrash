# UNCRASH-SOURCE-CHANGED: Application data changed while it was captured

## Error DSL

```log-error-dsl
{"category":"CONCURRENCY","causes":["An agent session file was appended to during the read","A file disappeared between listing and reading (ENOENT)","An application replaced its SQLite database atomically"],"code":"UNCRASH-SOURCE-CHANGED","doNot":["Do not disable the stable-read signature check","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"A file changed size, inode or timestamps during the stable read, or a SQLite file was replaced, so the copy could not be proven consistent. The capture is retried at the next interval.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Wait for the next interval; occasional occurrences are expected for active sessions","If every capture fails, exclude the constantly rewritten file with include_globs or max_age_seconds"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Application data changed while it was captured","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-SOURCE-CHANGED"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- An agent session file was appended to during the read.
- A file disappeared between listing and reading (ENOENT).
- An application replaced its SQLite database atomically.

## Meaning

A file changed size, inode or timestamps during the stable read, or a SQLite file was replaced, so the copy could not be proven consistent. The capture is retried at the next interval.

## Safe resolution

1. Wait for the next interval; occasional occurrences are expected for active sessions.
2. If every capture fails, exclude the constantly rewritten file with include_globs or max_age_seconds.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not disable the stable-read signature check. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-SOURCE-CHANGED` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
