# Explicit private token sessions (POSIX CPU)

Use an absolute private 0700 directory containing a 0600 input file of canonical comma-separated decimal token IDs. Provide the exact pinned TinyStories Q8_0 or Qwen2.5 0.5B Q8_0 model artifact and its trusted SHA-256:

```sh
altra private-session-start /absolute/private/turn1.altra-session model.gguf MODEL_SHA /absolute/private/first.ids 3
altra private-session-continue /absolute/private/turn1.altra-session REVISION_SHA /absolute/private/turn2.altra-session model.gguf MODEL_SHA /absolute/private/next.ids 3
```

Each successful invocation produces a new immutable 0600 revision, never an in-place mutation. The JSON result reports the exact revision digest, previous digest, output IDs, number of recovered history tokens and actual computed prefill tokens. Retain the returned digest independently. Existing revisions remain unchanged and can be explicitly branched into new filenames. No implicit current revision, no automatic file creation, no network and no hidden fallback.

The format stores **raw token IDs**, which can reconstruct sensitive text. The user must explicitly opt in via this command. This is plaintext protected by OS directory/file access, not encrypted storage, and not appropriate for untrusted applications sharing the same OS identity. No token histories are stored by default serving/generation. The caller controls the private directory and retention/deletion. Use a private input file instead of command-line token IDs. The record binds the owner directory's file-system identity, exact model, executable, hardware class and parent revision; moving to another directory or changing exact identity refuses. Normal same-directory process exit/restart works. It is not a hostile same-UID defense or an OS-user authentication protocol; no credentials or prompt strings are included. 

Each continuation performs full actual native re-prefill on the historical tokens plus new input. There is no persisted KV, shared prefix cache, API multi-user session ownership, retained service state or acceleration claim. Only two pinned CPU models, a maximum 64 input tokens (history included), 16 output tokens, 4096-byte individual files and a 30-second inference boundary are currently supported. Outputs are published using an atomic no-replace link and directory sync; an interrupted invocation may leave a private temporary file but cannot overwrite a previous committed revision. No partial stream recovery.

C17-R4/C17-R6 remain PARTIAL: this gives durable explicit local replay on process restart, not multi-user fair model switching, shared-prefix KV reuse, streamed session reconstruction, general device quotas or OS-signal graceful shutdown.
