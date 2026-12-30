# Implementation checkpoint — connected native inference

ALTRA is development software, not a released or fully qualified engine. The canonical [v8 plan](PLAN.md) and [18 specifications](specs/) remain unchanged. The [scope ledger](PROGRESS.md) distinguishes native implementation from acceptance.

## Current capabilities

- **Model loading and execution:** immutable, read-only GGUF v2/v3 mapping with bounded validation and admission tied to the actual mapping owner; actual TinyStories Llama Q8_0 and official dense LFM2.5-2.6B Q8_0 reference generation.
- **CPU kernels:** native scalar F32/Q8_0/Q4_K primitives, SIMD Q8_0, bounded parallel Q8_0 row chunks. LFM has explicit fixed CPU policy and an experimental auto policy calibrated on actual packed weights; pressure feedback changes the worker cap only at token boundaries.
- **Tokenizer:** selected Unicode classification subset, exact pinned simple system/user LFM template, literal input validation. Arbitrary chat history, tools and unsupported Unicode scalars are refused; this is not a general Jinja implementation.
- **Context:** model-bound in-process prefix reuse, staged KV/convolution state, checkpoints, restoration, resizing and exact greedy prompt-lookup verification. Context state is not persisted and speculative execution has no measured speed claim.
- **GPU:** optional Linux OpenCL discovery, F32 and direct packed Q8_0 kernels, serial CPU/GPU row-partition reference, and an explicit probe against real model rows. A driver must actually support a GPU. Full model GPU execution, asynchronous overlap and laptop qualification remain open.
- **Memory and transfer policy:** bounded leases, generation-safe protected/probationary expert cache policy, mandatory-first bounded transfer queue, deadline and cancellation handling. Real dense model mapping uses the admission ledger; expert cache/transfer policy is not yet a native MoE inference path.
- **Benchmarking:** internal paired full-process comparisons record exact token parity, model/binary digests, raw samples, failure status and host observations. Official pinned llama.cpp synthetic compute adapter preserves independent results and marks them incomparable to full-process ALTRA timings. Actual matched external throughput, sustained laptop and energy qualification remain open.

See [initial native evidence](evidence/native-reference-01.md), [LFM reference](evidence/lfm-reference-02.md), and [connected checkpoint](evidence/sprint-03.md).

## Build and run

Install verified BLOOD v0.0.28 from [upstream](https://blood-lang.org/), and compatible Clang (we used 19). No model is shipped.

```sh
blood check
blood test --engine native
blood build -o /tmp/altra
/tmp/altra help
/tmp/altra profile
/tmp/altra gpu-probe
/tmp/altra inspect models/stories15M-q8_0.gguf
/tmp/altra run-auto models/stories15M-q8_0.gguf 24 'Once upon a time,'
/tmp/altra lfm-run-ids-parallel models/LFM2.5-2.6B-Q8_0.gguf 3 4 124894
/tmp/altra lfm-run-auto models/LFM2.5-2.6B-Q8_0.gguf 3 'Hello'
/tmp/altra lfm-chat models/LFM2.5-2.6B-Q8_0.gguf 8 '' 'Say hello.'
/tmp/altra lfm-context models/LFM2.5-2.6B-Q8_0.gguf 3 124894
/tmp/altra gpu-model-probe models/stories15M-q8_0.gguf
```

The GPU model probe intentionally exits nonzero on no GPU. The context command uses verified in-process state and draft verification; it does not need a draft model. Use `bench` and `lfm-bench` with an absolute ALTRA executable/model path. `external-bench` accepts the pinned official llama-bench b13368 executable and records explicitly unmatched synthetic metrics.

Run the local, non-publishing packager with `bash scripts/package-linux.sh /tmp/altra /tmp/altra-local-package`. It produces a checksummed development archive without model weights. Unpack and verify SHA256SUMS before use. No privileged installation or remote service.

BLOOD lint still flags partially wired exports; these are retained as explicit integration work, not suppressed. No GPU/laptop performance claims. All 18 issues remain open until requirement-specific evidence exists.
