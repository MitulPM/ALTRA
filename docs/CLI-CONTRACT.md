# ALTRA headless CLI contract v1.0

The native BLOOD executable is the product entry point. No UI, Python,
package manager, GPU SDK, browser, network account or GUI service is
needed for admitted CPU inference. The optional Python client is a
consumer of the executable; it is not an alternative implementation.

Run:

```sh
altra --help
altra cli-contract
altra --version
altra support-matrix
```

`cli-contract` emits a versioned JSON inventory of every documented command
and alias; its syntax forms come from native help, not a second list.
`stable-v1` denotes the headless transport and command semantics below;
`developer-experimental` denotes the remaining diagnostics, probes and
model-specific research commands. No compatibility or acceleration claim
is implied just because a command is listed. Inspect the support matrix and
actual model identity before executing a model-specific workflow.

| Stable v1 workflow | Native verbs | Standard output |
| --- | --- | --- |
| Discovery | help, version, status | Human-readable text |
| Machine discovery | cli-contract, capabilities, support-matrix, catalog-official | JSON |
| Inspection/admission | model-info, inspect-gguf, verify-model, plan, tokenizer-info, prompt-inspect | JSON |
| Tokenize/decode/count | tokenize-model, detokenize, token-count-model, detokenize-stream | IDs per line, reversible bytes, one decimal line, JSONL respectively |
| Local generation | generate | Decimal IDs (raw default), UTF-8 text (text input default), explicit JSON or JSONL |
| Native local server | serve-local | Authenticated loopback HTTP, readiness/errors to stderr |
| Diagnostics | doctor | Human-readable; `--json` emits JSON |

No arguments is help. `--version`, `--help` and `--capabilities` preserve
their equivalent verb contracts. Exit 0 means successful execution;
nonzero means failure, and callers must discard any incomplete output.
Invalid argument shapes and unknown commands produce a nonzero exit and
do not silently start another operation. Do not parse stderr as inference
data; server readiness is the documented exception. Explicit limits and
supported model combinations remain separately qualified; never interpret
a schema-compatible JSON field as proof of hardware acceleration.
`serve-local` is the currently pinned TinyStories service; Qwen/MoE and
other diagnostics retain their narrower experimental contracts.

Public v1 verb/transport changes require a new version plus an explicit
migration/deprecation note and previous-contract regression witness;
additive optional JSON fields can be introduced without changing existing
keys' semantics. This is a development contract, not a released API.

Run `python3 tests/verify_cli_contract.py /absolute/altra /exact/stories15M-q8_0.gguf`
and the installed wheel test in [Integrations](INTEGRATIONS.md) to verify
all stable-v1 verbs, native inventory/help/dispatch consistency, output
formats, aliases and failures. No terminal UI is required or claimed.

## Help, defaults and shell completion

```sh
altra -h
altra -V
altra help generate
altra generate --help
altra --help generate
altra completion bash
altra completion zsh
```

The three command-help spellings use the same native help forms; all
documented verbs can be inspected without loading model weights.
The completion command writes a script to stdout, never modifies shell
startup configuration, and accepts only `bash` or `zsh`. After reviewing
the generated script, load it for the current shell:

```bash
source <(altra completion bash)
```

```zsh
autoload -Uz compinit && compinit
source <(altra completion zsh)
```

Completion uses the native command inventory, common generate/doctor
flags, arithmetic modes and explicit supported shell names. It does
not read models, credentials or user configuration. Bash and Zsh have
native shell tests; other shells are not advertised.

The ordinary `generate` defaults are scalar CPU, one thread and context
equal to the prompt ID count plus the maximum generated token count.
A supported config or named profile can supply defaults; explicit flags
win. Use decimal IDs, place `--ids` last, and check the actual model's
potentially lower context/mode limits in `support-matrix`. Model path,
maximum token count (or profile default) and exactly one prompt source must be supplied. Existing raw ID invocations remain unchanged.
`serve-local` requires explicit port and connection budget; port zero
means the OS chooses an ephemeral loopback port. The exact secret is never
printed; paths beginning with a dash should use an absolute or `./` path.
Positional text arguments can themselves begin with dashes.

### Native prompt and script modes

```sh
altra generate --model model.gguf --max-tokens 8 --prompt 'Hello'
altra generate --model model.gguf --max-tokens 8 --prompt-file prompt.txt --output json
printf 'Hello' | altra generate --model model.gguf --max-tokens 8 --stdin --output jsonl
printf '1 9038' | altra generate --model model.gguf --max-tokens 8 --ids-stdin
altra generate --model model.gguf --max-tokens 8 --ids-file ids.txt
altra generate --model model.gguf --max-tokens 8 --interactive
```

Choose one source only. Files are bounded regular files (no symlink) with
valid UTF-8; stdin and prompt bytes are bounded to 64 KiB, raw IDs to 8192
and effective context/output to the existing model-specific admission limits.
ID files/stdin accept decimal IDs separated by ASCII whitespace. Output flags
go before the legacy trailing `--ids` list. `--interactive` accepts one
independent prompt per line; it does not pretend to retain conversation or
KV history. `:quit` or EOF exits; stderr contains prompt markers and
diagnostics, stdout only output data. Redirected line-oriented interactive
mode is also supported. Text requires the exact model's qualified tokenizer,
valid UTF-8 output and stable model identity. Unknown/unsupported text
tokenizers refuse; use raw IDs only where the raw generation path is qualified.
Qwen3 text is not qualified. Dedicated MoE raw entry remains separately
scoped. No implicit model downloads or backend fallback.

`--output ids` preserves the prior committed decimal streams. JSON emits a
single object with schema, token IDs and finish reason; JSONL emits indexed
token records followed by a terminal done record. Structured and text
formats buffer a successful result before publication; legacy decimal output
may be incomplete on failure, so check process status. Text output is the
generated continuation, not the input prompt. This is a stateless prompt
interface, not chat history or model-native tool routing.

Unknown commands and malformed ordinary arguments fail with nonzero
status and help remedies. The generate lexical preflight rejects unknown
option names, duplicates, missing values, invalid/profile positions and
flags after IDs before profile or model reads; the typed parser checks
ranges/effective options before loading. Native status 2 is argument
refusal; other execution errors can be nonzero. Tests deliberately use a
nonexistent profile with an unknown option and verify parser rejection,
not a file error. Neither argument refusal nor incomplete output is a
successful request.

Run `python3 tests/verify_cli_help.py /absolute/altra /exact/stories15M-q8_0.gguf`
to verify native command help, alias parity, actual default generation,
negative cases and generated shell scripts. The shell syntax and installed
completion callback are tested; no interactive GUI or terminal emulator is needed.

### Explicit diagnostic logging

Ordinary generation remains log-free by default. For a bounded direct local
request, use `generate --log <private-dir> <error|warn|info|debug>
<redacted|content> ...`. The explicit prefix and `logs-init`, `logs-status`,
`logs-recover` use the private owner-scoped rotating store described in
[local logging](LOCAL-LOGGING.md). Existing standard-output formats are
unchanged; a failed logged request cannot return a successful partial output.
The logged route is bounded and buffered, not a substitute for interactive or
unbounded streaming generation.
