# UNCRASH-CAPTURE-BUDGET: Snapshot exceeds a configured byte budget

## Error DSL

```log-error-dsl
{"category":"RESOURCE","causes":["Session histories grew past the snapshot budget (2026-12-10: codex-sessions 15.1 GiB + agy-sessions 15.7 GiB > 16 GiB)","A single session file grew past the per-file budget between the Python stat and the Rust read","A newly added profile selects a large directory"],"code":"UNCRASH-CAPTURE-BUDGET","doNot":["Do not raise UNCRASH_MAX_BYTES or UNCRASH_MAX_TOTAL_BYTES without checking free disk space first","Do not treat a running service as proof that backups succeed","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"The selected profiles hold more data than UNCRASH_MAX_BYTES (whole snapshot), UNCRASH_MAX_FILE_BYTES (one file, Rust engine) or UNCRASH_MAX_TOTAL_BYTES (allocated storage). The capture is refused as a whole, so no new snapshot and no new terminal-tab record is kept.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Measure each profile: sum the files matched by include_globs in ~/.config/uncrash/config.json","Set max_age_seconds on the large session profiles (for example 1209600 = 14 days) so only recent files are captured","Narrow include_globs instead of raising the budget when the disk is nearly full","Restart only uncrash.service and confirm a snapshot event in the journal"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Snapshot exceeds a configured byte budget","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-CAPTURE-BUDGET"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- Session histories grew past the snapshot budget (2026-12-10: codex-sessions 15.1 GiB + agy-sessions 15.7 GiB > 16 GiB).
- A single session file grew past the per-file budget between the Python stat and the Rust read.
- A newly added profile selects a large directory.

## Meaning

The selected profiles hold more data than UNCRASH_MAX_BYTES (whole snapshot), UNCRASH_MAX_FILE_BYTES (one file, Rust engine) or UNCRASH_MAX_TOTAL_BYTES (allocated storage). The capture is refused as a whole, so no new snapshot and no new terminal-tab record is kept.

## Safe resolution

1. Measure each profile: sum the files matched by include_globs in ~/.config/uncrash/config.json.
2. Set max_age_seconds on the large session profiles (for example 1209600 = 14 days) so only recent files are captured.
3. Narrow include_globs instead of raising the budget when the disk is nearly full.
4. Restart only uncrash.service and confirm a snapshot event in the journal.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not raise UNCRASH_MAX_BYTES or UNCRASH_MAX_TOTAL_BYTES without checking free disk space first. Do not treat a running service as proof that backups succeed. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-CAPTURE-BUDGET` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
