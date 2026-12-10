# UNCRASH-NATIVE-FAILED: Rust snapshot worker failed

## Error DSL

```log-error-dsl
{"category":"DEPENDENCY","causes":["snapshot.rs changed (new release) and rustc or OpenSSL/zlib development libraries are missing","The cached worker is not a private executable owned by the user","The worker timed out on a slow or very large capture"],"code":"UNCRASH-NATIVE-FAILED","doNot":["Do not loosen the private-owner check on the worker binary","Do not delete existing snapshots or .pending-* directories to make room before classifying them","Do not copy exception text, application file contents or paths from private data into logs or tickets"],"meaning":"The native worker that copies files and scans /proc could not be built, verified or completed in time. Previous complete snapshots are retained.","owner":"service:uncrash","relatedEventTypes":["error_raised"],"remediation":["Run uncrash build-native with the release venv and read the reported binary path","Install rustc and OpenSSL/zlib development packages if the build fails","Lower the captured volume (see UNCRASH-CAPTURE-BUDGET) if the worker times out"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"Rust snapshot worker failed","verification":["journalctl --user -u uncrash.service --since -15min | grep -E '\"event\": \"(snapshot|capture-failed)\"'","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list","uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json"],"version":1}
```

## Situation

The uncrash daemon journal shows `{"event": "capture-failed", "code": "UNCRASH-NATIVE-FAILED"}`
and the hourly stream `logs/uncrash-YYYYMMDD-HH.jsonl` records an
`error_raised` event with this code. Likely causes:

- snapshot.rs changed (new release) and rustc or OpenSSL/zlib development libraries are missing.
- The cached worker is not a private executable owned by the user.
- The worker timed out on a slow or very large capture.

## Meaning

The native worker that copies files and scans /proc could not be built, verified or completed in time. Previous complete snapshots are retained.

## Safe resolution

1. Run uncrash build-native with the release venv and read the reported binary path.
2. Install rustc and OpenSSL/zlib development packages if the build fails.
3. Lower the captured volume (see UNCRASH-CAPTURE-BUDGET) if the worker times out.

## Verification

A fresh `snapshot` event must appear in the journal and the new snapshot must
be listed and previewable:

- `journalctl --user -u uncrash.service --since -15min | grep -E '"event": "(snapshot|capture-failed)"'`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env list`
- `uncrash --state ~/.local/state/uncrash --config ~/.config/uncrash/config.json --env-file ~/.config/uncrash/.env preview latest --json`

## Do not

Do not loosen the private-owner check on the worker binary. Do not delete existing snapshots or .pending-* directories to make room before classifying them. Do not copy exception text, application file contents or paths from private data into logs or tickets.

## Related events

`error_raised` with `code` `UNCRASH-NATIVE-FAILED` and outcome `FAILED`; a later
`uncrash.snapshot_completed` event with outcome `SUCCEEDED` closes the incident.
