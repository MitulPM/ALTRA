# Capability diagnostics

There are three different evidence contexts; do not conflate them.

- `altra --capabilities` (alias `altra capabilities`) prints general engine capabilities and embeds the complete scoped support matrix. Its `active_configuration` is null: no service or model was loaded.
- `altra support-matrix` prints searchable, versioned JSON. Filter `records` by model, architecture, target, backend, operation, mode or evidence status. [Generated support matrix](../SUPPORT-MATRIX.md) covers the same records. Regenerate with `python3 tests/verify_capabilities.py --altra /path/to/altra --write-docs`; omit `--write-docs` for a drift check. Historical evidence is not hardware discovery.
- `altra doctor --json [--model /path/to/model]` is a read-only native observation, not an inference session. It states no active context, worker count or loaded model; a file digest is not runtime qualification.
- For a running admitted service, send an authenticated GET to `/altra/v1/capabilities`. Its `active_configuration` describes the exact admitted model digest, raw arithmetic, context, vocabulary, worker count, request limits and relevant mode-specific options. Compare to authenticated `/altra/v1/models` and `/health`. Tiny raw comparator arithmetic is distinct from its OpenAI completion arithmetic; Qwen and MoE are raw-only. This is not an assertion that a GPU was used or that internal parallelism was benchmarked.

The active configuration is emitted only following startup graph validation and successful identity recheck on the retained model. The endpoint is bearer-authenticated and loopback only, never returns the bearer, model path or prompts; it fails when retained model identity no longer matches. Context limit is distinct from the smaller request-token bounds. The deadline is checked at inference boundaries, not a preemptive OS timeout.

To verify the compiled artifact and generated docs, plus the real service modes:

```sh
python3 tests/verify_capabilities.py --altra /path/to/altra \
  --model /path/to/official/stories15M-q8_0.gguf
```

Append `--qwen /path/to/pinned/qwen.gguf` and/or `--moe /path/to/pinned/moe.gguf` only when the exact official artifacts are already present. The verifier does not fetch weights. Unsupported models, unverified physical GPUs, broader release/platform qualification and full API parity remain separate.
