# Opt-in native generation logs

Ordinary `altra generate` is unchanged: no log store is created or written
without an explicit log prefix. The verified logging route is direct local
argv input to the **same native generation executable**, not a Python engine,
telemetry upload or a separate model implementation. It buffers the result
to ensure an opted-in record is committed before reporting success. It
currently does not log HTTP servers, profile selection, input files, stdin or
interactive streams, and is not an unbounded streaming log path.

## Initialize and use a private rotating store

Create a new absolute directory under a trusted owner-controlled parent:

```sh
altra logs-init /absolute/private/logs jsonl 4096 4
altra logs-status /absolute/private/logs
altra generate --log /absolute/private/logs info redacted --model /absolute/model.gguf --sha256 MODEL_SHA --max-tokens 3 --ids 1 9038 2501
```

Output format is `jsonl` or `text`. Each committed file is bounded to 2,048–
65,536 bytes with 2–8 retained files. The selected directory owns
`segment-0.log` through its configured slot count; sequence numbers increase
and the oldest valid managed slot is atomically replaced. One invocation
is one complete segment; no arbitrary file path is opened for logging.
Current committed file count, bytes, total payload quota and latest sequence
are visible through `logs-status`. An incomplete pending file adds at most
one extra segment-size budget, not an unbounded series of temporary logs.

Every event includes an RFC3339 UTC record timestamp, level, stable event
code, feature, remedy where applicable, elapsed time and exit code. JSONL
contains canonical per-line objects; text includes level/code and escaped
structured fields. Record timestamps are the time the diagnostic record is
made, not artificial start timestamps. The debug request metadata and final
result are written together after native completion.

| Level | Behavior |
| --- | --- |
| error | Only error/refusal events; successful execution writes nothing. |
| warn | Errors and warnings such as explicitly requested content omitted by limits. |
| info | Redacted final summary plus warnings/errors. |
| debug | Request metadata and final summary plus warnings/errors. |

The `redacted` content policy is recommended. It stores no raw prompt,
input/output token IDs, generated text, model path, credentials, or copied
process stderr. Source kind, input length, model family, requested settings,
elapsed time and static diagnostic codes are reported.

To deliberately store content, choose `content` (use info or debug):

```sh
altra generate --log /absolute/private/logs debug content --model /absolute/model.gguf --max-tokens 3 --prompt "explicit local test" --output ids
```

**Only** this chosen policy allows input and actual successful native stdout
in the local file. Logs can contain sensitive user text in this mode; they
remain private and are never uploaded. Input content is limited to 512 bytes,
output content to 1,024 bytes, and the configured whole-segment quota is
always enforced. Over-limit content is omitted as a structured warning, not
silently truncated or copied to other files. Failed requests never persist
their content or arbitrary stderr.

The logged route accepts direct `--prompt` (up to 2,048 UTF-8 bytes) or
1–128 raw `--ids`, 1–64 output tokens, explicit verified local model
settings, 64 KiB bounded process capture and a 120-second process timeout.
The same absolute native generate executable is invoked with direct argv and an explicitly empty child environment: no inherited API keys, passwords, proxy or loader injection variables. No shell, network service, fallback, retry or recursive log prefix is involved. The actual result
is passed through only after required logging succeeds. For longer,
interactive or other input workflows, use ordinary generate.

Known unsupported backend/device controls, source, profile path, option,
arithmetic, output, token range, model-family, model-mode, worker/context,
digest, tokenizer/text and memory failures have specific reason/remedy
codes. Unclassified execution errors remain honestly
`native-generation-refused`; raw child stderr is not logged or echoed to
manufacture detail. Standard error receives structured refusal diagnostics
even when a store is unavailable. No success stdout is emitted for a refused
or incomplete logged call.

## Rotation and recovery boundary

The private root marker binds format, quota and retention. A single native
mutation lock protects sequence allocation and fixed-slot publication.
Each new segment is written in one fixed staging location, synced, verified
byte-for-byte, then atomically published. Existing slots must be regular,
private, singly linked, sequence-valid managed files; a symlink, hardlink,
unknown entry or malformed segment refuses rather than clobbering an
unrelated file. No source model or arbitrary destination is removed.

An interruption before publication may leave `staging/pending.log`. Further
logging refuses while it exists, so quota cannot grow through repeated
failures. Inspect `logs-status`, then deliberately discard only that
incomplete file:

```sh
altra logs-recover /absolute/private/logs DISCARD-INCOMPLETE-LOG
```

Committed files remain unchanged. The store operates under trusted
owner-controlled physical ancestors; it does not claim protection against
a malicious owner racing filesystem changes, full power-loss certification
or Windows ACL qualification.

Run `python3 tests/verify_local_logging.py /absolute/altra /exact/stories15M-q8_0.gguf`
for actual native generation, levels, UTC timestamps, JSONL and text files,
bounded rotation, redaction and explicit content, structured refusal,
concurrent writers, recovery and external-file preservation. All test writes
are disposable; no existing user logs or model files are modified.
