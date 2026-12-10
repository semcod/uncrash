# UNCRASH-SOURCE-UNREADABLE: Application data is not readable by the uncrash user

## Error DSL

```log-error-dsl
{"category":"SECURITY","causes":["A profile selects files owned by another user or root","Restrictive permissions on an application state directory"],"code":"UNCRASH-SOURCE-UNREADABLE","doNot":["Do not run uncrash as root to work around permissions","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"uncrash got EACCES on a selected path, so the profile cannot be captured.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Find the profile whose state_dir or file is unreadable","Remove that path from the profile or fix ownership with the application owner"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Application data is not readable by the uncrash user","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-SOURCE-UNREADABLE"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- A profile selects files owned by another user or root.
- Restrictive permissions on an application state directory.

## Meaning

uncrash got EACCES on a selected path, so the profile cannot be captured.

## Safe resolution

1. Find the profile whose state_dir or file is unreadable.
2. Remove that path from the profile or fix ownership with the application owner.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not run uncrash as root to work around permissions. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-SOURCE-UNREADABLE` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
