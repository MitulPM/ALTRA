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
| Inspection/admission | model-info, inspect-gguf, verify-model, plan, tokenizer-info | JSON |
| Tokenize/decode/count | tokenize-model, detokenize, token-count-model, detokenize-stream | IDs per line, reversible bytes, one decimal line, JSONL respectively |
| Local generation | generate | One decimal token ID per line |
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
