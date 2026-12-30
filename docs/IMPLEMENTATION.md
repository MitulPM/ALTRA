# Implementation checkpoint — native reference foundation

The development branch advances an actual native BLOOD implementation. It is not the complete engine or all 18 accepted specifications. All requirements remain open until their full acceptance evidence exists.

## Current scope (verified first increment)

- Native GGUF v2/v3 header and tensor validation, bounded metadata, type and extent checks, read-only file mapping for the narrow reference runner.
- Linux profile with actual observed memory/capabilities and explicit unknowns; bounded CPU calibration.
- F32 and Q8_0/Q4_K CPU primitives; optional SIMD Q8_0 with unmodified F32 activations.
- TinyStories Llama reference architecture (specific 288-wide, six-layer Q8_0 GGUF test checkpoint), bounded state, greedy generation from token IDs and limited SentencePiece-style text tokenizer.
- Pure typed lease/admission and planner/cache scoring primitives, exact attention/router/state and draft verification math. These are tested foundations, not yet ordinary hybrid execution.
- Native CLI: status, profile, calibrate, GGUF header inspection, text/token-ID reference generation and explicit SIMD A/B.
- Official LFM2.5-2.6B Q8_0 dense reference forward with mapped weights, causal convolution, GQA, bounded context, raw token IDs and bounded ASCII BPE; see the [LFM evidence](evidence/lfm-reference-02.md).

See [evidence](evidence/native-reference-01.md). GPU, full LFM tokenizer/chat-template compatibility, adaptive scheduling, real expert cache transfers, generalized model compatibility and installed laptop qualification remain open.

## Build and run

Install the verified BLOOD v0.0.28 toolchain using [upstream instructions](https://blood-lang.org/). Use a compatible Clang 16+; our verified development environment uses Clang 19.

```sh
blood check
blood test --engine native
blood build -o /tmp/altra
/tmp/altra status
/tmp/altra profile
/tmp/altra inspect models/stories15M-q8_0.gguf
/tmp/altra run models/stories15M-q8_0.gguf 24 'Once upon a time,'
/tmp/altra run-fast models/stories15M-q8_0.gguf 24 'Once upon a time,'
```

Download the TinyStories test fixture only from its official llama.cpp model repository (source and SHA in the evidence file); model weights are never tracked. The reference CLI is intentionally bounded to two specific validated architectures. The pinned official LFM model is separately licensed; see [LFM evidence](evidence/lfm-reference-02.md). Use `lfm-run-ids-fast <model.gguf> <steps> <ids...>` or `lfm-run-fast <model.gguf> <steps> <ASCII prompt>` for the raw 128-position LFM reference; no general Unicode/chat-template claim.

BLOOD lint currently flags unmapped public exports for the unfinished advanced modules. This is real integration debt, not a clean whole-engine gate; we are retaining the tested foundations for subsequent wiring.

## Backlog

The repository's [issues](https://github.com/MitulPM/ALTRA/issues) map S01–S18, each with full requirements/specification and draft. Do not close any issue on the basis of partial tests.
