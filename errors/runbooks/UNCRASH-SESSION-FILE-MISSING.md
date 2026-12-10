# UNCRASH-SESSION-FILE-MISSING: A provider session summary has no conversation file

## Error DSL

```log-error-dsl
{"category":"STORAGE","causes":["The provider deleted or failed to write the conversation database","A max_age_seconds window or include_globs excludes older conversation files"],"code":"UNCRASH-SESSION-FILE-MISSING","doNot":["Do not log chat bodies, credentials or full process environments","Do not treat a running service, a process count or a summary row as proof of recoverability"],"meaning":"Antigravity lists conversations in conversation_summaries.db whose database file no longer exists; those conversations cannot be restored from any snapshot.","owner":"service:uncrash","relatedEventTypes":["validation_failed"],"remediation":["Treat the listed conversations as unrecoverable unless an older snapshot still holds them","Restore an older snapshot into a separate directory to look for them"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"A provider session summary has no conversation file","verification":["uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY","uncrash --state ~/.local/state/uncrash list"],"version":1}
```

## Situation

`uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` lists `UNCRASH-SESSION-FILE-MISSING` in its findings. The diagnostic report stays private
in the new output directory. Likely causes:

- The provider deleted or failed to write the conversation database.
- A max_age_seconds window or include_globs excludes older conversation files.

## Meaning

Antigravity lists conversations in conversation_summaries.db whose database file no longer exists; those conversations cannot be restored from any snapshot.

## Safe resolution

1. Treat the listed conversations as unrecoverable unless an older snapshot still holds them.
2. Restore an older snapshot into a separate directory to look for them.

## Verification

Run `uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` again with a new directory: the finding must be gone, or remain
with an explained, accepted cause.

## Do not

Do not log chat bodies, credentials or full process environments. Do not treat a running service, a process count or a summary row as proof of recoverability.

## Related events

`validation_failed` when a diagnostic run cannot establish a recoverable state.
