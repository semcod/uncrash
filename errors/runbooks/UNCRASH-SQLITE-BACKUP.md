# UNCRASH-SQLITE-BACKUP: SQLite online backup failed or exceeded its bounds

## Error DSL

```log-error-dsl
{"category":"STORAGE","causes":["A configured SQLite path is missing, excluded or not a SQLite database","The database is larger than the file byte budget","The backup did not finish before its deadline because the application held a write lock"],"code":"UNCRASH-SQLITE-BACKUP","doNot":["Do not copy a live SQLite file byte-for-byte instead of using the online backup","Do not present a file checksum as database integrity","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"A database selected for SQLite online backup could not be copied consistently, so the capture is refused.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Check sqlite_backup_files and sqlite_backup_globs in the profile against the files that exist","Remove databases that are not SQLite from the SQLite selectors","Retry at the next interval when the cause is lock contention"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"SQLite online backup failed or exceeded its bounds","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-SQLITE-BACKUP"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- A configured SQLite path is missing, excluded or not a SQLite database.
- The database is larger than the file byte budget.
- The backup did not finish before its deadline because the application held a write lock.

## Meaning

A database selected for SQLite online backup could not be copied consistently, so the capture is refused.

## Safe resolution

1. Check sqlite_backup_files and sqlite_backup_globs in the profile against the files that exist.
2. Remove databases that are not SQLite from the SQLite selectors.
3. Retry at the next interval when the cause is lock contention.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not copy a live SQLite file byte-for-byte instead of using the online backup. Do not present a file checksum as database integrity. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-SQLITE-BACKUP` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
