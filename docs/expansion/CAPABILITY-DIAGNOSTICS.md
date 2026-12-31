# Capability diagnostics

There are three different evidence contexts; do not conflate them.

- `altra --capabilities` (alias `altra capabilities`) prints general engine capabilities and embeds the complete scoped support matrix. Its `active_configuration` is null: no service or model was loaded.
- `altra support-matrix` prints searchable, versioned JSON. Filter `records` by model, architecture, target, backend, operation, mode or evidence status. [Generated support matrix](../SUPPORT-MATRIX.md) covers the same records. Regenerate with `python3 tests/verify_capabilities.py --altra /path/to/altra --write-docs`; omit `--write-docs` for a drift check. Historical evidence is not hardware discovery.
- `altra doctor --json [--model /path/to/model]` is a read-only native observation, not an inference session. It states no active context, worker count or loaded model; a file digest is not runtime qualification.
- For a running admitted service, send an authenticated GET to `/altra/v1/capabilities`. Its `active_configuration` describes the exact admitted model digest, raw arithmetic, context, vocabulary, worker count, request limits and relevant mode-specific options. Compare to authenticated `/altra/v1/models` and `/health`. Tiny raw comparator arithmetic is distinct from its OpenAI completion arithmetic; Qwen and MoE are raw-only. This is not an assertion that a GPU was used or that internal parallelism was benchmarked.

The sibling `diagnostics` object is a native, redacted startup observation of the running service. It includes engine version, exact executable SHA-256 and bytes, pinned BLOOD toolchain, target and kernel (when available), public CPU architecture/vendor/family/model/stepping or ARM implementer/part/variant/revision, observed logical CPU count, ISA flags and the configured connection/deadline limits. For CPU service, the active accelerator driver is explicitly `none-cpu-only` and its device ID is null; an installed driver or GPU is not inferred to be in use. The `active_configuration` remains the exact model/compute contract. Linux hashes the kernel-owned current executable descriptor; other targets use the stable startup self-path check with explicit identity scope. Unobservable data is null, not fabricated. CPU class is not a host ID. No raw affinity, hostname, serial, process ID, pathname, prompt or environment values are returned. The readable summary is included alongside structured JSON.

The active configuration is emitted only following startup graph validation and successful identity recheck on the retained model. The endpoint is bearer-authenticated and loopback only, never returns the bearer, model path or prompts; it fails when retained model identity no longer matches. Context limit is distinct from the smaller request-token bounds. The deadline is checked at inference boundaries, not a preemptive OS timeout.

To verify the compiled artifact and generated docs, plus the real service modes:

```sh
python3 tests/verify_capabilities.py --altra /path/to/altra \
  --model /path/to/official/stories15M-q8_0.gguf
```

Append `--qwen /path/to/pinned/qwen.gguf` and/or `--moe /path/to/pinned/moe.gguf` only when the exact official artifacts are already present. The verifier does not fetch weights. Unsupported models, unverified physical GPUs, broader release/platform qualification and full API parity remain separate.
