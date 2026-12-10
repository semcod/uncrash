# UNCRASH-HOST-BINDING-UNKNOWN: A live agent process has no verified conversation binding

## Error DSL

```log-error-dsl
{"category":"SAFETY","causes":["Provider processes started without a session identifier in their arguments","A shared server process serves several clients"],"code":"UNCRASH-HOST-BINDING-UNKNOWN","doNot":["Do not log chat bodies, credentials or full process environments","Do not treat a running service, a process count or a summary row as proof of recoverability"],"meaning":"At least one recorded agent process has no conversation_id. uncrash can restore its terminal tab directory but cannot prove which conversation belonged to it, so it never resumes a provider session automatically.","owner":"service:uncrash","relatedEventTypes":["validation_failed"],"remediation":["Accept plain-shell restoration for these tabs, or resume a conversation by hand from the provider transcript","Do not assign a conversation from working directory or start time alone"],"schema":"wellmanifest.logs/error/v1","severity":"ERROR","title":"A live agent process has no verified conversation binding","verification":["uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY","uncrash --state ~/.local/state/uncrash list"],"version":1}
```

## Situation

`uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` lists `UNCRASH-HOST-BINDING-UNKNOWN` in its findings. The diagnostic report stays private
in the new output directory. Likely causes:

- Provider processes started without a session identifier in their arguments.
- A shared server process serves several clients.

## Meaning

At least one recorded agent process has no conversation_id. uncrash can restore its terminal tab directory but cannot prove which conversation belonged to it, so it never resumes a provider session automatically.

## Safe resolution

1. Accept plain-shell restoration for these tabs, or resume a conversation by hand from the provider transcript.
2. Do not assign a conversation from working directory or start time alone.

## Verification

Run `uncrash --state ~/.local/state/uncrash diagnose --output NEW_PRIVATE_DIRECTORY` again with a new directory: the finding must be gone, or remain
with an explained, accepted cause.

## Do not

Do not log chat bodies, credentials or full process environments. Do not treat a running service, a process count or a summary row as proof of recoverability.

## Related events

`validation_failed` when a diagnostic run cannot establish a recoverable state.
