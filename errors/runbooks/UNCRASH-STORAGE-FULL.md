# UNCRASH-STORAGE-FULL: Snapshot store ran out of disk space

## Error DSL

```log-error-dsl
{"category":"STORAGE","causes":["The filesystem holding ~/.local/state/uncrash is full","Retention keeps more snapshots than the disk can hold"],"code":"UNCRASH-STORAGE-FULL","doNot":["Do not delete complete snapshots that are the only recovery point","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"Writing the pending snapshot failed with ENOSPC. Previous complete snapshots are retained; the incomplete .pending-* directory may remain.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Check free space with df -h ~/.local/state/uncrash","Reduce the captured volume (max_age_seconds, include_globs) or the retention window","Remove a .pending-* directory only after confirming no capture is running (uncrash.service stopped or between intervals)"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Snapshot store ran out of disk space","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-STORAGE-FULL"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- The filesystem holding ~/.local/state/uncrash is full.
- Retention keeps more snapshots than the disk can hold.

## Meaning

Writing the pending snapshot failed with ENOSPC. Previous complete snapshots are retained; the incomplete .pending-* directory may remain.

## Safe resolution

1. Check free space with df -h ~/.local/state/uncrash.
2. Reduce the captured volume (max_age_seconds, include_globs) or the retention window.
3. Remove a .pending-* directory only after confirming no capture is running (uncrash.service stopped or between intervals).

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not delete complete snapshots that are the only recovery point. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-STORAGE-FULL` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
