**Recommendation: expand ALTRA from a narrow inference research runtime into a complete, interoperable local inference engine.** Keep the v8 performance core as an independently qualified foundation, not a reason to claim general compatibility. This proposal defines **30 domains and 180 requirement bundles**. The new scope should cover what users can install, load, control, integrate, diagnose, update and recover, as well as what the engine can calculate.

Audit date: 31 December 2026 (IST). All twelve previously ranked S-tier contenders were revisited; Basalt and installed-product alternatives were added as adjacent references. Repository trees and selected source, schemas, CLI definitions, build/release workflows and documentation were inspected, not merely benchmark tables. No competitor binary was run in this audit. Main-branch snapshots are research references, not frozen supported releases. No ALTRA code, roadmap, releases or branches were modified.

**Baseline:** [ALTRA develop d334aaa](https://github.com/MitulPM/ALTRA/tree/d334aaaed76375dbe721cb63cc13f2dc3c83d26d), [current implementation](https://github.com/MitulPM/ALTRA/blob/d334aaaed76375dbe721cb63cc13f2dc3c83d26d/docs/IMPLEMENTATION.md), [requirement trace](https://github.com/MitulPM/ALTRA/blob/d334aaaed76375dbe721cb63cc13f2dc3c83d26d/docs/REQUIREMENT-TRACE.md). 112 v8 requirements: 69 implemented/local, 37 gate-backed/unqualified, six conditional. Native CPU generation exists for two selected checkpoints; official full MoE, GPU, competitor parity and sustained qualification remain open. The [CLI source](https://github.com/MitulPM/ALTRA/blob/d334aaaed76375dbe721cb63cc13f2dc3c83d26d/src/main.blood) has 60 listed commands, mostly experimental/specialized. It lacks a general model/service contract. The [loader source](https://github.com/MitulPM/ALTRA/blob/d334aaaed76375dbe721cb63cc13f2dc3c83d26d/src/gguf.blood) is single-file little-endian GGUF v2/v3; its 20 recognized tensor layout codes are not 20 runnable weight types. No general sampler/template interpreter/API, model acquisition, Windows/Mac package, physical GPU qualification or general architecture support is established.

**The standard:** a capability is not complete merely because a parser accepts a file, a flag appears in help, or a build compiles. Every claim must name the exact model/checkpoint, format, tensor encoding, OS, backend, operation, context, and evidence level.

# 1. What to borrow from the contenders

These are source/documented strengths, not independently measured comparative claims. Follow links for exact research snapshots.

**PolyStrata — installation, control plane and breadth within selected families.** OS/GPU-aware setup, model catalog and per-model run scripts; separate engine/backend compatibility; OpenAI/Anthropic local serving, queue/parallel/lazy loading, model switching, API monitor, CLI doctor, MCP setup tools, settings precedence. It separates packaged, supported and measured cells. PolyStrata and Strata share substantial source ancestry; treat overlapping features as a lineage, not two independent innovations. [Capability table](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/CAPABILITIES.md) · [Engine/server option contract](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/ENGINE_OPTIONS.md) · [Server source](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/terminal/serve/server.py).

**Strata — distribution and certification.** A release grid installs the real shipped candidate into a fresh environment, exercises actual AI workflows and compares with the previous release on the same hardware; records greedy fingerprints, model/quant/drafter variants, memory caps, failures, parallel cross-talk and long-document behavior. Separate backend/workflow and Windows installer paths. [Release test grid](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/docs/RELEASE_GRID.md) · [Backend workflow](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/.github/workflows/backends.yml).

**Pithos — completeness without bloat.** Small C CLI: interactive chat, raw text, file input, reasoning limits, CPU/backend selection, explicit model-conditioned vision/audio/embedding/decision support; minimal HTTP server with queue/engine lock, longest-prefix reuse, health/models, streaming text and supported media endpoints. Release workflow builds Windows x64 and Linux x64/ARM64 and includes a real CPU checkpoint smoke. [CLI](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/main.c) · [HTTP implementation](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/server.c) · [Release workflow](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/.github/workflows/release.yml). Its source includes OpenCL, Vulkan and D3D12 selection, F32/packed quant variants and CPU ISA paths; its fixed architecture allowlist makes it a direct LFM rival, not unrestricted GGUF.

**Keyhole — user-visible compatibility and preflight.** Supports additional files of recognized architecture, mixed packings, split GGUF, optional separate PLE/MTP/vision artifacts, clear shape/quant incompatibilities before allocating, JSON inspect with estimates, identity-based model name, exact mode, CLI and desktop app, OpenAI/Anthropic service. [Custom-file contract](https://github.com/iTroy0/Keyhole/blob/2566000f2fceb6b2ef42872f0a7d4797fa6acfae/docs/custom-models.md) · [Early flag validation](https://github.com/iTroy0/Keyhole/blob/2566000f2fceb6b2ef42872f0a7d4797fa6acfae/engine/src/cli/flags.rs) · [Server](https://github.com/iTroy0/Keyhole/blob/2566000f2fceb6b2ef42872f0a7d4797fa6acfae/engine/src/server.rs).

**RustingStrata — power-user CLI and diagnostics.** Source-backed architecture/GPU/decoding matrix, model cache picker, calibration, detailed options, stdin, tokenize, check, perplexity and teacher-forced score with raw logits, optional terminal status, server, update. Explicit CPU-only and unsupported-model limits. Its custom license constrains redistribution; use independently implemented behavioral ideas. [Model matrix](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/docs/MODELS.md) · [CLI and runtime configuration](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/docs/USAGE.md) · [Configuration source](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/src/config.rs).

**Zwaan — probably the best completeness discipline.** Versioned C99 ABI, opaque handles, native runtime vs adapters, Python API/CLI/daemon, explicit backend and hardware registry, machine-readable compatibility records including checkpoints, weight/cache/compute dtype, template and limitations. Marks physical vs synthetic vs unsupported and prevents silent precision conversion. [Public C ABI](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/include/zwaan_engine.h) · [Registry](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-registry.json) · [Expansion policy](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-expansion-policy.md) · [Quantization contract](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/z8-format-quant-contract.md).

**FreeToken — flexible model intake and operational tuning.** CLI accepts supported local directory, HF ID, GGUF or FTW; conversion to native fast-load weights, server, shell, control client, agent launcher, benchmarking, device UUIDs, concurrency, sequence/memory ceilings, per-phase attention and cache choices. [CLI reference](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/docs/cli.md) · [Model support](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/docs/models.md) · [CLI source](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/python/freetoken/cli.py).

**Llaminar — rigorous execution modes and release evidence.** GGUF-declared model families/quant sets, hardware recipes, saved/explainable topology plan, runtime layouts for CPU/CUDA/ROCm including mixed vendor and multi-host deployments, Linux x86/ARM images. Certification combines pinned images, KLD, production benchmarks and real OpenCode workflows; promotes already-tested artifacts. [Supported hardware/models and certification](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/README.md) · [Process lifecycle](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/src/v2/Main.cpp) · [Certification workflow](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/.github/workflows/release-certification.yml). AGPL-3.0: learn behavioral contracts, do not import incompatible code into Apache ALTRA.

**Lucebox — agent-oriented serving and memory operations.** OpenAI Chat/Responses and Anthropic endpoints, capability/health/residency/load/queue reporting and bounded admission; model-specific reasoning/tool parsing; agent turn cache/prefix policies and clear incompatible combinations. C ABI header and per-model setup/docs. [API contract](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/API.md) · [Flag/kill-switch policy](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/ENVIRONMENT.md) · [Native interface](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/include/luce.h).

**ik_llama.cpp — advanced GGUF and low-level control.** Broad graph implementations and converted quant formats; model/tensor placements, custom IQ variants, CPU ISA-aware build flags, CMake/Metal/SYCL/CUDA and Windows build recipes; llama-style tools, server and benchmarking. [Build and ISA options](https://github.com/ikawrakow/ik_llama.cpp/blob/9343a11819b8859e50933f27f38246a79aec771f/docs/build.md) · [Graph source tree](https://github.com/ikawrakow/ik_llama.cpp/tree/9343a11819b8859e50933f27f38246a79aec771f/src/graphs) · [GGUF tooling](https://github.com/ikawrakow/ik_llama.cpp/tree/9343a11819b8859e50933f27f38246a79aec771f/gguf-py).

**KTransformers — integration-friendly kernel distribution.** CPU-specific variants automatically selected from wheel; native precision and converted INT4/INT8 options, GGUF-based universal CPU path, CUDA and NUMA controls, Python API and SGLang integration. Separate E2E health gates for candidate and published wheel, reviewed SHA and isolated GPU runner. It is often an acceleration component, not a universal standalone GGUF service. [Kernel install and integration](https://github.com/kvcache-ai/ktransformers/blob/5494e566534897a03059ce941567d92a1f8197cc/kt-kernel/README.md) · [E2E workflow](https://github.com/kvcache-ai/ktransformers/blob/5494e566534897a03059ce941567d92a1f8197cc/.github/workflows/model-e2e.yml).

**llama.cpp — widest overall completeness reference in the original list.** Model/architecture tooling, heterogeneous backends, public C API, CLI/server, conversion, quantization, calibration, multimodal, embeddings/reranking and evaluation. [GGUF schema and architecture inventory](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/gguf-py/gguf/constants.py) · [CLI parser](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/common/arg.cpp) · [C API](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/include/llama.h) · [HTTP contract](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md) · [Build matrix](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/docs/build.md). A second source check at our pinned comparator b13368 found 187 model dispatch labels, 186 constructor paths including special-purpose/dummy entries, 104 distinct pretokenizer comparisons, 19 CMake-registered backend classes, and 394 regex-extracted argument groups including conditional/duplicate options. These are inventory counts, not verified combinations. [Model dispatch](https://github.com/ggml-org/llama.cpp/blob/b13368/src/llama-model.cpp) · [Vocabulary source](https://github.com/ggml-org/llama.cpp/blob/b13368/src/llama-vocab.cpp) · [Backend registrations](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/CMakeLists.txt) · [Argument source](https://github.com/ggml-org/llama.cpp/blob/b13368/common/arg.cpp). Its breadth still does not imply every quant/model/backend combination works.

**Adjacent Basalt — exceptionally explicit platform caveats and control API.** Native Windows/Linux x64 and Arm64 releases are Blackwell-targeted; native .basalt packs differ from generic GGUF, and Linux x64 is measured, Windows build/CPU tests are not GPU qualification. It documents driver/glibc requirements, hardened containers, model controls, load/unload/pause/sleep, cache and trace endpoints, stream-input protocol and OpenAPI. [Platform contract](https://github.com/jesdga95/basalt/blob/7a35925df7546a74ae1529c3be7dd3798370bad2/docs/platforms.md) · [API reference](https://github.com/jesdga95/basalt/blob/7a35925df7546a74ae1529c3be7dd3798370bad2/docs/api.md).

# 2. The full candidate completeness inventory

Priority labels are proposed: **Core** = minimum for a real desktop-grade engine; **Parity** = major competitive completeness; **Frontier** = broader optional domains or platform expansion. These are not acceptance marks. The following categories are additive to v8, not a replacement for it.

## C01 — Complete GGUF container support (Core)

- GGUF v2/v3 and v3 byte-order handling; legacy v1/old GGML only via explicit migration if needed.

- All standard metadata types, bounded nested data, 64-bit lengths/offsets, extensible names, model provenance/license, tokenizer/template and architecture metadata.

- Preserve unknown well-formed metadata; reject unknown executable semantics; support architecture-specific required fields and mixed tensor-role encodings.

- Single files, conventional split files, all shard ordering/count/identity checks, missing/duplicate/conflicting shard recovery, huge (>4 GiB) tensors.

- Validate ranks, block sizes, alignment, padding, overflow, overlaps, data truncation, malformed UTF-8 metadata and duplicate records; map verified immutable artifacts.

- Unified inspection/validation/dump with JSON errors, tensor histogram, per-tensor dtype/size/offset, actual availability and warning list; preserve current defensive parser.

Proof: official single/sharded/big-endian and malformed fixtures, safe refusal, byte-accurate spans, real inference only for qualified cells. [GGUF specification](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md) · [Format contract](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/z8-format-quant-contract.md).

## C02 — All relevant weight encodings and quantization recipes (Core → Parity)

- Float32, F16, BF16; supported integer tensor metadata/auxiliary types and explicit F64 behavior.

- Baseline Q4_0/Q4_1, Q5_0/Q5_1, Q8_0/Q8_1; K-block Q2_K/Q3_K/Q4_K/Q5_K/Q6_K/Q8_K.

- IQ1_S/IQ1_M, IQ2_XXS/IQ2_XS/IQ2_S, IQ3_XXS/IQ3_S, IQ4_NL/IQ4_XS; mixed precision per tensor and actual importance-matrix recipes such as Q4_K_M and UD variants. Recipe label is not a storage type.

- Low-bit/ternary and float formats TQ1_0/TQ2_0, Q1_0/Q2_0, MXFP4/NVFP4, F8_E4M3, PTQ1_0 where applicable; explicit versioned extension for fork-specific formats, never alias by spelling.

- Role-specific constraints for embedding/output, MoE expert, norm, attention, projector and scale tensors; repack/unpack layout equivalence on each backend.

- Separate storage, compute/accumulation, activation and KV-cache precision. No silent massive FP16/FP32 expansion or a lossy fallback.

Proof: per-dtype block oracle including extremes, mixed actual checkpoint decode/logits, no hidden RAM blow-up. The pinned llama.cpp constants list 37 tensor type codes including scalar/non-weight types; ALTRA currently recognizes 20 span layouts but supports much narrower real generation. [Exact constants](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/gguf-py/gguf/constants.py) · [Fork kernel options](https://github.com/ikawrakow/ik_llama.cpp/blob/9343a11819b8859e50933f27f38246a79aec771f/docs/build.md).

## C03 — Model architecture coverage (Core → Parity)

- Add a versioned architecture registry with declarative model metadata, dimension/tensor-role checks and reusable graph primitives rather than cloned family-specific CLIs.

- First real text families: Llama/Llama-derived and Mistral/Mixtral, Qwen2/2.5/3/3.x dense and sparse, Gemma, Phi, LFM2 dense/MoE; then DeepSeek, GLM, GPT-OSS, Nemotron, Granite, OLMo, Command-R, StarCoder, SmolLM, Falcon, Mamba/RWKV and other active supported upstream families.

- Model primitives: decoder-only, encoder-only, encoder-decoder; MHA/GQA/MQA/MLA, sliding-window, sparse attention, Q/K norms, RoPE variants, relative/absolute position, MoE grouped/top-k/shared routes; SSM/delta/recurrent and hybrid layers.

- Exact weight tying and numerical semantics: bias, scale, activation, residual, normalization, pooling, routing, expert layouts, nonstandard projection shapes; per-family defaults.

- External adapter/projector/draft/PLE artifacts independently checked; architecture+variant, not model name or size, controls eligibility.

- New architecture intake from pinned upstream source and actual official weights, with explicit unknown/unsupported variants.

Proof: real small and representative models with trustworthy provenance per family, teacher-forced logits against reference plus task tests. [192 architecture enum entries (not all runnable)](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/gguf-py/gguf/constants.py) · [Per-family limitations](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/docs/MODELS.md) · [Machine-readable architecture registry](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-registry.json).

## C04 — Model formats and acquisition (Core → Frontier)

- Local GGUF paths and folders, exact identities, HF repo/path/revision/file and local cache; official-source catalog with size/license/context/modality/quant and hardware fit.

- Explicit network download, resumable progress, cancellation, checksums, atomic finalize, disk reserve, authenticated/gated models only with authority, offline mode and no silent downloads.

- Import/copy/export/list/remove with shared blob refcounts and no accidental deletion of other model files. Stable model aliases and revision rollback; inspect catalog without loading full weights.

- Safetensors + config/tokenizer/index-based imports; quantized HF formats (GPTQ/AWQ/bitsandbytes/FP8 etc.) via qualified direct execution or explicit conversion, clearly labeled.

- Optional ONNX/MLX/native optimized formats through isolated adapters where justified; never present conversion-only format as native execution. No unsafe pickle or arbitrary remote model code by default.

- Separate base models, LoRA, adapters, draft heads, vision/audio projectors, auxiliary tables, artifact provenance and license; no weights in executable/repo unless redistribution rights permit.

Proof: interrupted download, wrong digest, offline cache, insufficient disk, shard mismatch and shared-resource uninstall. [GGUF/HF/FTW inputs](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/docs/cli.md) · [Ollama native model API](https://docs.ollama.com/api/introduction) · [MLX LM](https://github.com/ml-explore/mlx-lm).

## C05 — Conversion and quantization toolchain (Parity)

- Convert supported Hugging Face safetensors and tokenizer/config to standards-compatible GGUF (including split checkpoints, metadata, special tokens and templates).

- Quantize from high precision to all supported recipes; per-tensor/role regex overrides, retain specified embeddings/output, dry-run size estimator, explicit re-quantization opt-in.

- Importance matrix calibration from local representative data; save/merge/reuse matrix with identity, optional target bits-per-weight/size optimizer.

- Split/merge GGUF, metadata inspection/editing with safe copy, GGUF dump, validate with independent tool, convert auxiliary multimodal and draft models.

- Runtime repacking cache keyed on exact model/quant/backend/ISA/toolchain with checksums; safe eviction, incompatible cache refused.

- LoRA conversion and merged export; clear licenses, no destructive rewrite of originals and reproducible artifacts.

Proof: conversion round-trip, actual cross-engine load, PPL/KLD/quality comparison by artifact, interruption and disk cleanup. [Quantize/conversion docs](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/quantize/README.md) · [GGUF Python tooling](https://github.com/ggml-org/llama.cpp/tree/627e27c65c9c6aa9f737683cecba7d93dff4b99b/gguf-py).

## C06 — Tokenizer and detokenizer completeness (Core)

- SentencePiece/unigram, byte BPE, GPT-2 style pre-tokenizer variants, WordPiece and other qualified tokenizer families; vocab scores, merges, byte fallback, Unicode normalization and added tokens.

- BOS/EOS/EOT/PAD/control/FIM/chat special tokens and per-model policy; no accidental special-token injection or stripping.

- Multilingual Unicode, CJK, emoji, RTL, combining sequences, byte-fallback behavior and malformed input policy; exact reference vectors.

- Incremental streaming decode with UTF-8 boundary handling, reversible token/byte APIs, token count, whitespace and newline handling.

- Expose tokenize/detokenize/count and apply-template via CLI/SDK/HTTP, machine-readable output, optional special-token handling.

- Tokenizer can be inspected without full model load; metadata/template and cache identities include tokenizer revision.

Proof: cross-engine exact ID tests, streaming chunk boundaries and multi-role prompt parity with official tokenizer. [Vocabulary/token APIs](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/include/llama.h) · [Tokenizer-specific evidence](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-registry.json).

## C07 — Chat templates, reasoning and tool rendering (Core)

- Model-native Jinja chat rendering (sandboxed supported interpreter, no arbitrary shell/filesystem/network); metadata templates, override file, named variants and safe defaults.

- System/developer/user/assistant/tool roles, assistant prefix, multi-turn history, tool results and parallel calls, text/media blocks and model-specific delimiters.

- Reasoning/thinking on/off/effort/budget where model supports it; separate assistant-visible reasoning and ordinary answer fields according to verified template behavior.

- Prompt render inspection and token count before admission, content escaping, truncation policy, user-selectable raw completion mode.

- FIM prefix/suffix/middle, completion/instruction/chat mode auto detection with override; fail if the model lacks expected template behavior.

- Compatibility tests using reference HF template, agent replay, tool call/result and long conversation; no hard-coded model-specific guess.

Proof: golden rendered prompts/tokens and real agent tool round-trip. [Template/tool options](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md) · [Reasoning and replay](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/API.md) · [Model attachment checks](https://github.com/iTroy0/Keyhole/blob/2566000f2fceb6b2ef42872f0a7d4797fa6acfae/docs/custom-models.md).

## C08 — Sampling and constrained decoding (Core → Parity)

- Greedy plus reproducible seeded stochastic generation, temperature, top-k, top-p, min-p, typical, top-n-sigma and sampler sequencing.

- Repetition/presence/frequency penalties, DRY, dynamic temperature, Mirostat/adaptive and XTC as qualified variants; logit bias, banned tokens, ignore EOS opt-in, seed and exact stop handling.

- Stop sequences crossing token boundaries, max output, context/length/deadline, finish reason, optional logprobs/top-logprobs and token-ID output.

- Grammar-constrained output (GBNF or equivalent), JSON and validated JSON Schema subset with explicit unsupported schema fields; streaming constrained semantics.

- Deterministic and normal quality modes; stochastic speculation only with correct acceptance/rejection law and seeded reproducibility rules.

- Validate all parameters, incompatible combinations and model limits before loading; publish actual effective sampler profile.

Proof: exact greedy parity, seeded repeatability where promised, statistical distribution tests, adversarial schema/stop tests. [Sampler and grammar flags](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/common/arg.cpp) · [Sampling interface](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/main.c).

## C09 — Context, state and caches (Core → Parity)

- Dynamic context budget from model and hardware; configurable max context/output, long-context fit estimate and supported RoPE scaling; no silent context reset or truncation.

- Paged KV/state; F32/F16/BF16/Q8/Q4/other qualified KV types separately selected K/V; recurrence/SSM snapshot and attention masks.

- Exact prefix sharing and session-aware caches, automatic reuse statistics, isolation by model/template/adapters/tokenizer/tenant, manual eviction.

- Context shift and sliding-window where architecture permits, prompt keep, checkpoint/restore, versioned disk cache, admission and pressure-aware shrink with transparent limits.

- Per-session reproducibility, atomic snapshots/rollback and invalidation; private storage, optional encryption using audited primitives, erase/retention/quotas and no default persistent conversations.

- Full context range and memory accuracy, cached vs uncached equality, changed model/dtype invalidates cache.

Proof: long-context retrieval, restart, cache mismatch, cancellation, data isolation, no stale outputs. [Context/cache flags and slot operations](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md) · [Agent turn cache constraints](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/API.md).

## C10 — Native CPU and OS portability (Core)

- Linux x86-64 and ARM64; Windows 10/11 x64 and ARM64 target; macOS Apple Silicon and Intel only where compiler/runtime qualifies. Explicit minimum OS/ABI per package.

- Generic safe scalar path plus runtime-detected SSE4/AVX/AVX2/FMA/F16C/AVX-VNNI/AVX512/AMX; ARM NEON/DOTPROD/I8MM/SVE where available; never execute unsupported instruction.

- Hardware discovery of physical/logical cores, cgroup/container/VM quota, NUMA, heterogeneous performance/efficiency cores, available memory and energy sensors.

- Threads and separate prefill/decode workers, affinity, priority, polling, power plans, BLAS/Accelerate options and explicit default policy.

- Portable filesystem/mmap/read-at, digest implementation, signals/cancellation, clock, socket, dynamic libraries and process lifecycle. Windows service/ACL/file-sharing and macOS sandbox/signing differences.

- Per-OS fresh installed smoke, Unicode paths, read-only files, >4 GiB offsets, CPU-only without GPU driver, unsupported ISA refusal.

Proof: native runners and physical CPU lanes, not cross-compilation only. ALTRA currently uses /proc,/sys and libOpenCL.so.1. [BLOOD platform targets](https://github.com/anomalyco/blood/blob/dev/docs/targets.md) · [Windows toolchain caveats](https://github.com/anomalyco/blood/blob/dev/docs/windows-bootstrap.md) · [Build backend coverage](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/docs/build.md). BLOOD is pre-alpha; pin versions and do not assume toolchain portability or security from a compiler feature list.

## C11 — GPU, integrated graphics and accelerators (Core → Frontier)

- NVIDIA CUDA, AMD HIP/ROCm, cross-vendor Vulkan, Apple Metal, Intel SYCL/oneAPI/OpenVINO, and usable OpenCL; CPU fallback stays explicit and correct. Prioritize actual laptop devices.

- Intel/AMD iGPU and Apple unified memory, discrete GPU, mixed vendor, integrated+discrete, device selection by stable identity and topology; no double-count of shared memory.

- Windows graphics/driver support (Vulkan/CUDA/HIP/OpenCL; DirectML only on qualified backend path), Linux and macOS driver/SDK variants; optional mobile Adreno/Mali and NPU backends.

- Capability map per operator, dtype, architecture, residency, memory type, device limit/driver version; runtime backend plugin discovery and validated ABI.

- Multiple GPUs, layer/tensor/row/expert splits, peer links vs host staging and per-device budgets, device loss and fallback policy.

- Longer horizon: WebGPU/WASM, Android/iOS, Qualcomm Hexagon/QNN, Intel NPU, CANN, MUSA and other maintained hardware classes where qualified; not baseline laptop promise.

Proof: real physical GPU/driver matrix, actual operator execution, fallback and OOM/device-lost tests. [Multi-backend build](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/docs/build.md) · [MLC platform coverage](https://github.com/mlc-ai/mlc-llm) · [ONNX mobile/NPU reference](https://github.com/microsoft/onnxruntime-genai).

## C12 — User-controlled execution and optimization flags (Core)

- One typed configuration for CLI, config file, env, SDK and server request; generated help/manpages/JSON schema, config precedence and effective settings including provenance, units and defaults.

- Proposed switches: --backend, --device, --threads, --threads-batch, --cpu-affinity, --numa, --cpu-only, --gpu-layers, --split-mode, --tensor-split, --main-gpu, --tensor-override.

- --ctx-size, --batch-size, --ubatch-size, --kv-type-k/v, --activation-type, --kv-offload, --flash-attn, --rope-scaling, --context-shift.

- --load-mode mmap|mlock|direct|read, --fit, --ram-limit, --vram-limit, --expert-cache, --expert-cpu-share, --prefetch, --placement auto|fixed, --overlap, --fallback refuse|cpu.

- --spec-type, --draft-model, --draft-depth, --draft-device, --draft-kv, --seed, --strict, --deadline, --power-profile, --thermal-limit, --profile, --trace, --no-cache.

- Presets: balanced, max performance, quiet/battery, exact, low memory, manual; advanced flags must be discoverable yet avoid dozens of inconsistent environment toggles. Unsupported flags error before load, never silently ignored.

Proof: grammar/ranges, conflicts, environment precedence, JSON round trip, stable overrides, actual path telemetry. Names are **proposed ALTRA interface**, not claims it accepts them today. [Precedence reference](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/ENGINE_OPTIONS.md) · [Actual reference argument definitions](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/common/arg.cpp) · [Prefer coherent flags over env sprawl](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/ENVIRONMENT.md).

## C13 — Memory fitting and explainable planning (Core)

- Hardware-aware dry-run fit estimate for model weights, KV, scratch, experts, host/device staging, driver margin, system RAM/swap and storage; explicit actual vs estimate.

- Dynamic admission by context, concurrent requests, model placement and output budget; reserve additional safety for shared iGPU memory.

- Explain plan before execution; machine-readable allocation and reasons, immutable plan identity, save/reuse only when model/device/driver/config match.

- Manual placement constraints and auto-tune, chosen versus rejected paths, calibrated profiles cache, safe retuning under pressure/thermal limits.

- Downshift without changing promised semantics; reject when quality or budget cannot be preserved; real usage telemetry by tier.

- Profiles latency, throughput, thermals, power, interactive vs batch and optional energy limits; no hidden OS tuning.

Proof: actual vs estimated high-water, pressure, context and concurrency edges, stale profile invalidation. [Admission discipline](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-expansion-policy.md) · [Hardware plan and reuse](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/README.md) · [Preflight inspect](https://github.com/iTroy0/Keyhole/blob/2566000f2fceb6b2ef42872f0a7d4797fa6acfae/docs/custom-models.md).

## C14 — Real CLI and developer ergonomics (Core)

- Unified user verbs: run, chat, generate, serve, tokenize, detokenize, inspect, check, doctor, list, pull, import, show, remove, ps, load, unload, bench, calibrate, score, convert, quantize, version.

- Model/prompt input via argv, file, stdin and raw tokens, interactive terminal plus script mode, stdout data separated from stderr logs, JSON/JSONL output and proper exit codes.

- Standard aliases, --help/version/completion, explain defaults, clear errors with remedies, unknown options fail before expensive operations.

- Interactive streaming, cancel/regenerate, role/system/preset controls, history opt-in, pipe compatibility, Unicode console and redirected output.

- TUI status and hardware/model picker optional; no dependency on UI for normal workflows. Stable semantic command contract; old diagnostics may remain developer-only.

- Dry-run commands verify exact model/data/driver support and give required resource suggestions.

Proof: shell and PowerShell Bash/Zsh/Fish completions, script fixtures, golden CLI, Windows/Linux/macOS terminals, errors/cancel/recovery. [CLI breadth](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/docs/USAGE.md) · [Small CLI](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/main.c).

## C15 — Local HTTP and streaming API (Core)

- Model load readiness/liveness; native completion and token APIs; /v1/models, /health, /props/status, metrics optional, exact model selection.

- OpenAI /v1/chat/completions and /v1/completions nonstream and SSE, correct choices, delta role/text, finish reasons, token usage and request IDs; no buffered pseudo-streaming.

- OpenAI /v1/responses with typed input/output/tool items and event sequencing, stateful previous_response_id only once implemented; Anthropic /v1/messages and /count_tokens with proper content blocks and SSE.

- Stop/cancel/timeout/disconnect handling, errors matching protocol, context limit and invalid JSON/body limits, bounded backpressure and no model fallback without explicit policy.

- Schema-constrained output, streamed tools, reasoning separation, native raw-token generation, model-specific capability enforcement.

- Native optional NDJSON/Ollama/Kobold compatibility aliases, versioned OpenAPI with offline docs; not required to clone all vendor-specific non-inference endpoints.

Proof: official SDK and client contract tests, captured event transcripts, malformed input, overload/cancel and no secret/prompt leakage. [Server API](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md) · [OpenAPI and controls](https://github.com/jesdga95/basalt/blob/7a35925df7546a74ae1529c3be7dd3798370bad2/docs/api.md) · [Ollama API](https://docs.ollama.com/api/introduction).

## C16 — Agent and ecosystem integration (Core → Parity)

- Verified local Codex-compatible client through Responses and Claude Code through Messages, plus OpenCode, Cline/Continue, Aider, LangChain/LlamaIndex and common SDKs where protocol is supported.

- Native model tool-capability metadata, tool schema, tool choice and validation, unique call IDs, parallel calls, ordered results, errors and retries; execution stays in authorized client by default.

- Agent-ready model selection, stable endpoint, API key handling and explicit context requirements, no hidden cloud fallback; test with disposable repo/task.

- Structured output, FIM/code completion interfaces; prompt templating/reasoning correctness across multi-turn loops and returned tool errors.

- Optional separate MCP management/setup/diagnostic server, owner-approved tool execution with explicit scopes, no arbitrary code or network side effects by default.

- Integration guides with copyable commands, known limitations and client version; actual verification separate from advertised API compatibility.

Proof: real agent loop with several tool turns, file edits/test in disposable repo, correct local endpoint and privacy checks. [LM Studio Codex](https://lmstudio.ai/docs/integrations/codex) · [LM Studio Claude Code](https://lmstudio.ai/docs/integrations/claude-code) · [Setup integration](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/MCP_SERVER.md) · [Agent launcher](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/docs/cli.md).

## C17 — Model lifecycle and scheduling (Core → Parity)

- Long-lived model server so each request does not reload weights; deterministic load/unload, lazy/startup load, readiness while loading, idle/TTL eviction, explicit memory reclaimed.

- Multiple loaded models and router with separate limits, exact aliases, model-specific profiles and no silent substitution; queue depth/timeouts/admission, fair scheduling and cancellation.

- Multi-user isolated context, continuous/dynamic batching and prefill/decode scheduling, token budgets and backpressure; serial fallback when required.

- Session ownership, prefix reuse by identity, fair model switch, partial stream and recovery; no cross-request state contamination.

- Admin load/unload/pause/resume/drain/status/cache-clear, no active request eviction unless explicitly cancelled, idle service sleep/wake.

- Memory/compute limits per request/model/device and overload status, grace shutdown/restart with safe session recovery.

Proof: concurrent users with unique secret markers, queue saturation, idle eviction/reload, model switch, crash/cancel and exact qualified output. [Ollama scheduler source](https://github.com/ollama/ollama/blob/main/server/sched.go) · [Queue and lifecycle options](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/ENGINE_OPTIONS.md) · [Queue and slot accounting](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/docs/API.md).

## C18 — Developer SDK and embedding contracts (Parity)

- Versioned C ABI with stable errors, opaque handles and size/versioned structs; model/context/sampler/sequence lifecycle, callback/cancel/thread safety, owned buffers and deallocation.

- Shared library and static library build with only supported exports; exact platform ABI, headers and sample source.

- Python wheels/SDK, simple local and HTTP clients; optional Rust, Go, JS/TS, .NET, Swift/Kotlin bindings after a stable ABI; not multiple divergent engine implementations.

- Batch inference, tokenize/count/render/embeddings, stream callback, config introspection and capability discovery from same core.

- API version negotiation, backward compatibility and deprecation policy; SDK docs, offline samples, no mandatory heavyweight ML stack for inference.

- Optional plugin/provider interface with versioned capability metadata, private memory lifetime and isolation; reject incompatible plugins.

Proof: C ABI conformance, bindings on each qualified OS, memory/resource safety, cancel/close and errors. [ABI model](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/include/zwaan_engine.h) · [Mature C interface](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/include/llama.h) · [Wheel/API ecosystem](https://github.com/kvcache-ai/ktransformers/blob/5494e566534897a03059ce941567d92a1f8197cc/kt-kernel/README.md).

## C19 — Embeddings, reranking and specialized inference (Parity)

- Dedicated embedding model support (encoder or decoder pooling), token/sentence vectors, normalization, dimension check, input length and batch.

- Reranking scored pairs with supported model, ranking normalization and repeatable evaluation; no generative fake embedding.

- OpenAI-compatible /v1/embeddings, rerank native endpoint, SDK/CLI; actual latency/memory and input usage.

- Classification/decision scoring, token probabilities and logit extraction; specialized outputs only where real model architecture supports them.

- FIM/code completion, sequence scoring, teacher-forced likelihood for evaluation; potential form/structured classifier as distinct capability.

- LoRA runtime apply/scale/switch/remove with model/dtype compatibility, explicit per-request adapters and state/cache invalidation; control vectors optional.

Proof: reference embedding similarity/shape, ranking dataset, actual classifier result and adapter output parity. [Embeddings/rerank/LoRA](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md) · [Capability-guarded specialized endpoints](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/server.c).

## C20 — Vision, audio and multimodal (Parity → Frontier)

- Model-native image input with verified projector encoder, resize/crop/token budgeting, multiple images, base64/local input and safe bounded decoding.

- Video frames only if supported; frame sampling/timestamps/token limit, text+image/audio interleave and actual cost reporting.

- Speech-to-text and audio input with real audio encoder/model, supported WAV/resampling, transcription/translation endpoints only where qualified.

- Text-to-speech where supported by actual decoder/vocoder, streaming audio chunks and sound format; output controls and qualified audio formats.

- Unified chat content types and multimodal token count, separate modality capability, correct image/context budget and user-facing errors.

- Device placement for projector and generation, sidecar compatibility, disable remote URLs by default to avoid SSRF and huge inputs.

Proof: real known media, reference encoder/token output, end-to-end questions/transcription, limits, broken media and no remote access by default. [Media CLI](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/main.c) · [Media endpoints](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/src/server.c) · [Multimodal interface](https://github.com/ggml-org/llama.cpp/blob/627e27c65c9c6aa9f737683cecba7d93dff4b99b/tools/server/README.md).

## C21 — Distributed, multi-GPU and larger deployments (Parity → Frontier)

- Single multi-GPU host: enumerate/select mixed GPU/CPU devices, topology-aware split, tensor/pipeline/expert parallel placement and explicit layer balance.

- Peer-to-peer vs host fallback, collective operation compatibility, physical device memory ledger, no unqualified topology assumptions.

- Multi-process workers and optional RPC/cluster transport, authenticated peers, cancellation/timeout/backpressure and immutable model identity across nodes.

- Split prefill/decode and multi-replica routing where beneficial; load balance by actual admission and context, not blindly by GPU count.

- Saved plan, health, membership changes, node loss, explicit no cloud credentials involved unless user configures.

- Keep laptop install independent of MPI/NCCL or distributed scheduler dependencies; optional modules.

Proof: multi-card/host physical topology matrix, worker loss and exact parity with qualified serial path. [Mixed-vendor and multi-host placements](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/README.md) · [Lifecycle ownership](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/src/v2/Main.cpp) · [Split service options](https://github.com/simplexai-labs/PolyStrata/blob/cef8beed85db7eb26c729e5e9ecd612dc9d1c904/docs/ENGINE_OPTIONS.md).

## C22 — Evaluation, benchmark and debugging tools (Core)

- Built-in bench real prompt lengths/generation/concurrency, cold/warm/first-token vs decode, reproducible JSON/CSV, raw samples and exact effective config.

- Reference score teacher forced tokens/top-k/full logits, per-layer values and independent numeric comparison, deterministic fingerprint, token-vocabulary parity.

- PPL/KLD, representative task accuracy, code execution, long-context retrieval, multilingual and tool-call/schema validity; separate speed and accuracy gates per model variant.

- Hardware/memory, transfer/kernel timings, queue delays, cache/prefill counters, energy/noise/thermal and sustained performance; record unsupported sensors as unknown.

- Test corpus manifests, reproducible dataset revisions, exact prompts and seeds, fair same model/quant/context/flags when comparing. Retain failure data.

- Developer tools for GGUF/model inspection, tensor layout, benchmark and calibration, trace/export with secrets redacted; no hidden remote benchmarking.

Proof: independent library/llama reference, regression budget, matched phases, installed long runs. [Teacher-forced score](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/docs/USAGE.md) · [Real task suite](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/docs/RELEASE_GRID.md) · [KLD and agent stress certification](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/.github/workflows/release-certification.yml).

## C23 — Security, privacy and reliability (Core)

- Local-first and offline, no telemetry/cloud fallback by default; loopback or private local socket; nonloopback explicit and authenticated, TLS via audited OS/library/reverse proxy.

- API keys from protected config/env/key-file, scoped admin/inference, auth every useful endpoint, safe CORS, request budgets, rate/queue limits, secret redaction.

- Threat model for untrusted GGUF, malformed tokenizer/templates, conversion files, plugin libraries, media, HTTP requests and caches; no arbitrary deserialization or remote code.

- Fail closed on unsupported type/backend, wrong digest, OOM, device loss, expired state; cancel safely, clear pending state, recover and restrict persistent history.

- Sandbox/least privilege with platform-dependent controls; no model-initiated OS tool execution unless separately authorized; safe owner-only cache permissions and path checks.

- Fuzzing, sanitizers, memory bounds, negative permission tests, CVE/dependency scanning, signed artifacts, documented disclosure and incident/recovery steps.

Proof: fail-closed adversarial tests and real installed restart, cache/permission/cancel/overload isolation. [llamafile sandbox/security](https://github.com/mozilla-ai/llamafile/blob/main/docs/security.md) · [PolyStrata security](https://github.com/simplexai-labs/PolyStrata/security) · [Blood pre-alpha warning](https://github.com/anomalyco/blood). Do not deploy unaudited BLOOD crypto/TLS to production.

## C24 — Observability and diagnostics (Core)

- Version/build/model digest, effective configuration, driver/runtime and CPU/device IDs, readable diagnostics and redacted JSON doctor export.

- Actual memory ledger, mapped/resident/working set, cache hits/evictions, transfer bytes, active context, stage timings and concurrency, pressure/battery/temperature observations.

- Health/started/loaded/faulted state, queue/slots, per-request IDs, throughput/latency/first-token/finish reasons; optional Prometheus metrics.

- Logging levels, timestamps/format/output file and rotating quotas, structured errors with exact unsupported feature and remedy, prompts/outputs opt-in only.

- Debug state snapshot/replay and profiling tool, bounded trace overhead, hardware absent vs zero actual work distinguished.

- UI/CLI/web status basic read-only monitoring and user-visible explanation for auto choices, cannot imply hardware acceleration unless measured.

Proof: counters reconciled with actual workload, permission and redaction, unsupported platform samples. [Health, metrics, load and cache controls](https://github.com/jesdga95/basalt/blob/7a35925df7546a74ae1529c3be7dd3798370bad2/docs/api.md) · [Control/bench commands](https://github.com/FlashML-org/FreeToken/blob/8a56fe0dd260b2462870c9736c0e5cff45cc9120/docs/cli.md).

## C25 — Installation, packages and distribution (Core → Parity)

- Signed versioned executable archives for Linux x64/ARM64, Windows x64/ARM64, macOS arm64/x64 only after actual qualification; CPU base small, optional accelerator packs.

- One-command installation with pinned download checksums, no opaque admin or dependency changes; manual install/source build, portable/no-install archives, offline package.

- Native package managers when qualified: Homebrew, Winget, Scoop, apt/deb, rpm, Arch/AUR, Nix, Python wheels; Docker/OCI CPU and backend variants; systemd/Windows service/launchd optional.

- Runtime dependencies and minimal OS/driver/ISA floor; diagnostic doctor and failure remediation. Exact ABI contracts, CPU fallback even if GPU unavailable.

- Checksum/signature/SBOM/license manifest, reproducible build provenance, exact release artifacts; update/downgrade/rollback/uninstall with explicit model/cache preservation or deletion.

- Distribution separate from weights, small core binary, optional tooling/UI/backends without forcing Python/Node or GPU SDK on basic CPU users.

Proof: fresh host install/run/upgrade/rollback/uninstall; native target smoke, checksum and reproducible artifact verification. [Real-model package smoke](https://github.com/benmaster82/Pithos/blob/81e7e0a5c76a034e2925dcbb7a762356b9a055bd/.github/workflows/release.yml) · [Installed release grid](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/docs/RELEASE_GRID.md) · [Driver/ABI disclosure](https://github.com/jesdga95/basalt/blob/7a35925df7546a74ae1529c3be7dd3798370bad2/docs/platforms.md).

## C26 — Evidence-based compatibility and CI (Core)

- Machine-readable, versioned registry of model architecture → artifact and quant → tokenizer/template → OS/CPU/GPU/backend → supported operation → context/mode → evidence.

- Status labels: verified real installed, verified real source/build, synthetic parity, compile-only, experimental/partial, unsupported, hardware/access blocked. Negative claims include reasons.

- Auto-generated support docs, searchable JSON and CLI --capabilities; native diagnostics and server advertised capability reflect exact active model/backend/config.

- Build matrices and fast deterministic PR tests, malformed input/fuzz/ABI gates; slower physical hardware, full model, context and real agent certification separate; no false green or blocked PR for external absent hardware.

- Release candidates tested via real shipped installation, old/new comparison, exact artifact promotion rather than rebuild, reproducible failure logs, rollback and staged update.

- Discover new upstream formats/architectures/driver combinations through read-only inventory updates; triage reusable primitives, no automatic unreviewed model downloads.

Proof: audit every claimed cell from manifest to actual recorded artifacts; reject an unsupported cell even when its architecture enum exists. [Registry](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-registry.json) · [Grid](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/docs/RELEASE_GRID.md) · [Certify then promote](https://github.com/Llaminar/llaminar/blob/b677241d91095f7aff34c57572721d0f1703c25c/.github/workflows/release-certification.yml) · [Isolated candidate checks](https://github.com/kvcache-ai/ktransformers/blob/5494e566534897a03059ce941567d92a1f8197cc/.github/workflows/model-e2e.yml).

## C27 — Optional user experience and applications (Parity → Frontier)

- Small, accessible built-in terminal/chat playground with actual token streaming, stop/regenerate, current model and performance status, context usage and editable system/settings.

- Optional browser or native desktop app model explorer, fit preview, select/load/unload, local API URL copy, server lifecycle, presets, logs and recovery; no forced GUI.

- Local conversation import/export, ownership/retention/erase, explicit file support and attachment safety; no cloud account requirement.

- Advanced user inspect/calibrate/benchmark panels, power/thermal modes and transparent resource cost; advanced settings discoverable without exposing internal IDs by default.

- Separate product-level SDK/examples for team or agent workflows, no lock-in. Support existing self-hosted UIs instead of rebuilding all of them.

- Mobile/browser user experience and specialized deployments only once underlying runtime qualifies; do not mistake polished UI for inference completeness.

Proof: real installed task flow, keyboard accessibility, failure and no-model states, privacy, responsive controls. [LM Studio developer lifecycle](https://lmstudio.ai/docs/developer/rest) · [KoboldCpp launcher](https://koboldcpp.net/docs/settings/launcher-tour/) · [MLC LLM](https://github.com/mlc-ai/mlc-llm).

## C28 — Full generation-mode and optimization feature switches (Parity)

- Speculative modes with separate verifier/draft artifact: standard draft, embedded/external MTP, architecture-specific DFlash/DSpark/EAGLE-style only with exact compatibility, n-gram/repeat/suffix lookup, adaptive width and explicit off.

- Draft GPU/device/threads/context/cache type/quant and confidence/depth bounds, provenance and fallback; expose proposed vs accepted vs committed tokens and reject incorrect draft shape before load.

- Attention variants (ordinary/flash/sparse/MLA/sliding window), prefill vs decode kernel choices, backend capture/graph reuse and packed/repack strategy controls, with exact compatibility reporting.

- Expert placement and forecasting options: hot/cold/RAM/VRAM/SSD tier limits, demand/predictive/off, cache capacity, CPU expert worker budget, overlap setting and cache flush.

- Explicit numerical policy: strict deterministic vs bounded quality modes, precision overrides, exact parity/evaluation settings, auto/manual calibration and safe disable switches.

- Expose feature flags from a single schema, including available values, default, constraints, effect, actual active vs requested state and evidence tier. Experimental options never quietly become default.

Proof: per-mode matched quality, actual device path, incompatible mode refusals and same-workload performance/quality ablations. [llama.cpp speculative flag definitions](https://github.com/ggml-org/llama.cpp/blob/b13368/common/arg.cpp) · [Strata quant and placement documentation](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/docs/QUANTS.md).

## C29 — Configuration profiles, tuning and operational workflow (Parity)

- Named persistent profiles for hardware/model/usage; list/create/edit/clone/delete/import/export, explicit effective config and source precedence.

- Calibration produces a profile certificate with hardware/driver/toolchain/model hash, workload and metrics; don't reuse after a material identity change.

- Tune plan/run/compare/apply/rollback with bounded trial budget; no permanent change without verified benefit and quality.

- Profile history and exact version rollback, safe backup/restore and default config when incompatible; separate runtime overrides from saved defaults.

- Process restart/drain/idle/unload and status; changes that need reload state exactly what will happen; no interruption of other requests by default.

- Diagnostic reports and model-specific approved presets can be shared without leaking paths, credentials, prompts or personal host IDs.

Proof: actual lifecycle and CLI state transitions, rollback/restart, unchanged identity and privacy. [Strata CLI implementation](https://github.com/Niko1221/Strata/blob/03bfd7fa6b43cb5cde8f060b01ffb526eda0d7b3/terminal/strata_cli/cli.py) · [Lucebox launch profiles](https://github.com/Luce-Org/lucebox/blob/a8c364d8f5467f70d1b1b52064fc1e21f43d8a83/server/src/server/launch_profiles.h).

## C30 — Extension and long-term maintenance (Parity → Frontier)

- Public model/backend/operator contracts with compatibility versioning; machine-readable registration and supported kernels, tensor formats and architecture primitive combinations.

- Plugin modules can extend formats, architectures/backends and API adapters without copying separate core runtimes. Trusted discovery, integrity validation, crash/ABI isolation, optional dependencies.

- Standard developer templates for new model family, quant codec, backend and client, generated manifests, reference fixtures and acceptance contract.

- Documented upgrade/deprecation lifecycle, state/format migration and stable CLI/API/ABI compatibility; old validated model/profile exports remain readable or explicitly migrate.

- Automated dependency/license inventory, reviewed upstream changes, pinned toolchain, narrow accelerators and no unnecessary mandatory dependencies.

- Public issue vocabulary for unsupported combinations with minimal reproducible and redacted diagnostics, reproducible contribution procedures when project opens contributions.

Proof: independent new adapter/model integration without touching unrelated core; old SDK/state regression and invalid plugin refusal. [Zwaan ABI](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/include/zwaan_engine.h) · [Zwaan compatibility expansion policy](https://github.com/zwaan-labs/zwaan-inference/blob/7972a16bcb90f962d4d8afb1e8d60154883a7f12/docs/architecture/compatibility-expansion-policy.md).

# 3. How to make completeness measurable

Do not count flags, repository files or model-family names alone. Track a finite versioned support manifest, with separate denominators for:

- Format conformance: every mandatory GGUF field/version/sharding behavior and every targeted tensor encoding.

- Architecture/quant: real model checkpoint × required operation (load, tokenize, render, prefill, decode, state reuse, cancel, speciality).

- Platform: installer × OS/version/CPU ISA × backend/driver/device, with negative/fallback paths.

- Interface: CLI commands, schema fields, protocol endpoints, streaming event contracts, SDK methods, and independently runnable user workflows.

- Quality: exact equality only when mathematically promised; otherwise bounded teacher-forced metric and downstream task/long-context quality. All tolerances declared in advance.

- Operations: corruption, download interruption, OOM, device loss, cancellation, concurrency, isolation, restart, upgrades, uninstall, offline and credential/security behavior.

Avoid multiplying every cell into an absurd test grid: identify common primitives, run pairwise coverage, risk-targeted real model tests, and qualification per advertised combination. For each cell publish source/compile/fixture/real/installed evidence levels and blocked/unsupported reasons. Never count a synthetic or compile-only cell as ordinary installed acceptance.

# 4. Proposed implementation order (not authorized yet)

1. Core engine contract: generalized model/quant/tokenizer/schema registry; preserve v8 correctness, resolve current comparator divergence, unify CLI and capability reporting.

2. Common high-value desktop models and GGUF layouts; stable generation controls, actual long contexts, normal text/chat workflow and safe lifecycle.

3. Physical GPU and portability lanes: Linux baseline, Windows, Apple Silicon; CUDA/HIP/Vulkan/Metal, integrated graphics and measured CPU fallback.

4. Local service, model lifecycle, model cache/downloader, API and agent proof; C ABI and Python SDK. Actual official checkpoints, offline and negative tests.

5. Remaining model families, precision and conversion tooling, embedding/rerank, multimodal, multi-GPU, advanced agent/cache capabilities; optional expansion modules.

6. Distribution, signed builds, diagnostics, compatibility registry, installed release matrix and complete documentation. These are continuous gates, not end-of-project cleanup.

The goal is the broadest **qualified and usable** local inference surface, not the highest count of advertised flags. Keep the small BLOOD-native core and optional modular adapters. Preserve Apache 2.0; independently implement behavior where licenses are incompatible (Llaminar AGPL; RustingStrata’s custom license restricts equivalent commercial resale/access and requires its license for modifications; [license text](https://github.com/RustingStudio/RustingStrata/blob/7badb0ae8490a1e37474e5dd95d2eb16e63a14c1/LICENSE.md)). Training/fine-tuning platforms, arbitrary cloud fleets and a full agent IDE are not required to make an inference engine complete; adapters and optional tools can extend them without compromising laptop scope.