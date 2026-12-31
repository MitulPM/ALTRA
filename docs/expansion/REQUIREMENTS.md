# ALTRA completeness expansion — approved 180 bundles

Owner approved 2026-12-31. Frozen v8 plan remains independent. Original source: owner-approved completeness audit dated 31 December 2026. Original candidate bundle wording retained below. IDs are stable and do not imply implementation.

## C01 — Complete GGUF container support (Core)

- **C01-R1** GGUF v2/v3 and v3 byte-order handling; legacy v1/old GGML only via explicit migration if needed.
- **C01-R2** All standard metadata types, bounded nested data, 64-bit lengths/offsets, extensible names, model provenance/license, tokenizer/template and architecture metadata.
- **C01-R3** Preserve unknown well-formed metadata; reject unknown executable semantics; support architecture-specific required fields and mixed tensor-role encodings.
- **C01-R4** Single files, conventional split files, all shard ordering/count/identity checks, missing/duplicate/conflicting shard recovery, huge (>4 GiB) tensors.
- **C01-R5** Validate ranks, block sizes, alignment, padding, overflow, overlaps, data truncation, malformed UTF-8 metadata and duplicate records; map verified immutable artifacts.
- **C01-R6** Unified inspection/validation/dump with JSON errors, tensor histogram, per-tensor dtype/size/offset, actual availability and warning list; preserve current defensive parser.

## C02 — All relevant weight encodings and quantization recipes (Core → Parity)

- **C02-R1** Float32, F16, BF16; supported integer tensor metadata/auxiliary types and explicit F64 behavior.
- **C02-R2** Baseline Q4_0/Q4_1, Q5_0/Q5_1, Q8_0/Q8_1; K-block Q2_K/Q3_K/Q4_K/Q5_K/Q6_K/Q8_K.
- **C02-R3** IQ1_S/IQ1_M, IQ2_XXS/IQ2_XS/IQ2_S, IQ3_XXS/IQ3_S, IQ4_NL/IQ4_XS; mixed precision per tensor and actual importance-matrix recipes such as Q4_K_M and UD variants. Recipe label is not a storage type.
- **C02-R4** Low-bit/ternary and float formats TQ1_0/TQ2_0, Q1_0/Q2_0, MXFP4/NVFP4, F8_E4M3, PTQ1_0 where applicable; explicit versioned extension for fork-specific formats, never alias by spelling.
- **C02-R5** Role-specific constraints for embedding/output, MoE expert, norm, attention, projector and scale tensors; repack/unpack layout equivalence on each backend.
- **C02-R6** Separate storage, compute/accumulation, activation and KV-cache precision. No silent massive FP16/FP32 expansion or a lossy fallback.

## C03 — Model architecture coverage (Core → Parity)

- **C03-R1** Add a versioned architecture registry with declarative model metadata, dimension/tensor-role checks and reusable graph primitives rather than cloned family-specific CLIs.
- **C03-R2** First real text families: Llama/Llama-derived and Mistral/Mixtral, Qwen2/2.5/3/3.x dense and sparse, Gemma, Phi, LFM2 dense/MoE; then DeepSeek, GLM, GPT-OSS, Nemotron, Granite, OLMo, Command-R, StarCoder, SmolLM, Falcon, Mamba/RWKV and other active supported upstream families.
- **C03-R3** Model primitives: decoder-only, encoder-only, encoder-decoder; MHA/GQA/MQA/MLA, sliding-window, sparse attention, Q/K norms, RoPE variants, relative/absolute position, MoE grouped/top-k/shared routes; SSM/delta/recurrent and hybrid layers.
- **C03-R4** Exact weight tying and numerical semantics: bias, scale, activation, residual, normalization, pooling, routing, expert layouts, nonstandard projection shapes; per-family defaults.
- **C03-R5** External adapter/projector/draft/PLE artifacts independently checked; architecture+variant, not model name or size, controls eligibility.
- **C03-R6** New architecture intake from pinned upstream source and actual official weights, with explicit unknown/unsupported variants.

## C04 — Model formats and acquisition (Core → Frontier)

- **C04-R1** Local GGUF paths and folders, exact identities, HF repo/path/revision/file and local cache; official-source catalog with size/license/context/modality/quant and hardware fit.
- **C04-R2** Explicit network download, resumable progress, cancellation, checksums, atomic finalize, disk reserve, authenticated/gated models only with authority, offline mode and no silent downloads.
- **C04-R3** Import/copy/export/list/remove with shared blob refcounts and no accidental deletion of other model files. Stable model aliases and revision rollback; inspect catalog without loading full weights.
- **C04-R4** Safetensors + config/tokenizer/index-based imports; quantized HF formats (GPTQ/AWQ/bitsandbytes/FP8 etc.) via qualified direct execution or explicit conversion, clearly labeled.
- **C04-R5** Optional ONNX/MLX/native optimized formats through isolated adapters where justified; never present conversion-only format as native execution. No unsafe pickle or arbitrary remote model code by default.
- **C04-R6** Separate base models, LoRA, adapters, draft heads, vision/audio projectors, auxiliary tables, artifact provenance and license; no weights in executable/repo unless redistribution rights permit.

## C05 — Conversion and quantization toolchain (Parity)

- **C05-R1** Convert supported Hugging Face safetensors and tokenizer/config to standards-compatible GGUF (including split checkpoints, metadata, special tokens and templates).
- **C05-R2** Quantize from high precision to all supported recipes; per-tensor/role regex overrides, retain specified embeddings/output, dry-run size estimator, explicit re-quantization opt-in.
- **C05-R3** Importance matrix calibration from local representative data; save/merge/reuse matrix with identity, optional target bits-per-weight/size optimizer.
- **C05-R4** Split/merge GGUF, metadata inspection/editing with safe copy, GGUF dump, validate with independent tool, convert auxiliary multimodal and draft models.
- **C05-R5** Runtime repacking cache keyed on exact model/quant/backend/ISA/toolchain with checksums; safe eviction, incompatible cache refused.
- **C05-R6** LoRA conversion and merged export; clear licenses, no destructive rewrite of originals and reproducible artifacts.

## C06 — Tokenizer and detokenizer completeness (Core)

- **C06-R1** SentencePiece/unigram, byte BPE, GPT-2 style pre-tokenizer variants, WordPiece and other qualified tokenizer families; vocab scores, merges, byte fallback, Unicode normalization and added tokens.
- **C06-R2** BOS/EOS/EOT/PAD/control/FIM/chat special tokens and per-model policy; no accidental special-token injection or stripping.
- **C06-R3** Multilingual Unicode, CJK, emoji, RTL, combining sequences, byte-fallback behavior and malformed input policy; exact reference vectors.
- **C06-R4** Incremental streaming decode with UTF-8 boundary handling, reversible token/byte APIs, token count, whitespace and newline handling.
- **C06-R5** Expose tokenize/detokenize/count and apply-template via CLI/SDK/HTTP, machine-readable output, optional special-token handling.
- **C06-R6** Tokenizer can be inspected without full model load; metadata/template and cache identities include tokenizer revision.

## C07 — Chat templates, reasoning and tool rendering (Core)

- **C07-R1** Model-native Jinja chat rendering (sandboxed supported interpreter, no arbitrary shell/filesystem/network); metadata templates, override file, named variants and safe defaults.
- **C07-R2** System/developer/user/assistant/tool roles, assistant prefix, multi-turn history, tool results and parallel calls, text/media blocks and model-specific delimiters.
- **C07-R3** Reasoning/thinking on/off/effort/budget where model supports it; separate assistant-visible reasoning and ordinary answer fields according to verified template behavior.
- **C07-R4** Prompt render inspection and token count before admission, content escaping, truncation policy, user-selectable raw completion mode.
- **C07-R5** FIM prefix/suffix/middle, completion/instruction/chat mode auto detection with override; fail if the model lacks expected template behavior.
- **C07-R6** Compatibility tests using reference HF template, agent replay, tool call/result and long conversation; no hard-coded model-specific guess.

## C08 — Sampling and constrained decoding (Core → Parity)

- **C08-R1** Greedy plus reproducible seeded stochastic generation, temperature, top-k, top-p, min-p, typical, top-n-sigma and sampler sequencing.
- **C08-R2** Repetition/presence/frequency penalties, DRY, dynamic temperature, Mirostat/adaptive and XTC as qualified variants; logit bias, banned tokens, ignore EOS opt-in, seed and exact stop handling.
- **C08-R3** Stop sequences crossing token boundaries, max output, context/length/deadline, finish reason, optional logprobs/top-logprobs and token-ID output.
- **C08-R4** Grammar-constrained output (GBNF or equivalent), JSON and validated JSON Schema subset with explicit unsupported schema fields; streaming constrained semantics.
- **C08-R5** Deterministic and normal quality modes; stochastic speculation only with correct acceptance/rejection law and seeded reproducibility rules.
- **C08-R6** Validate all parameters, incompatible combinations and model limits before loading; publish actual effective sampler profile.

## C09 — Context, state and caches (Core → Parity)

- **C09-R1** Dynamic context budget from model and hardware; configurable max context/output, long-context fit estimate and supported RoPE scaling; no silent context reset or truncation.
- **C09-R2** Paged KV/state; F32/F16/BF16/Q8/Q4/other qualified KV types separately selected K/V; recurrence/SSM snapshot and attention masks.
- **C09-R3** Exact prefix sharing and session-aware caches, automatic reuse statistics, isolation by model/template/adapters/tokenizer/tenant, manual eviction.
- **C09-R4** Context shift and sliding-window where architecture permits, prompt keep, checkpoint/restore, versioned disk cache, admission and pressure-aware shrink with transparent limits.
- **C09-R5** Per-session reproducibility, atomic snapshots/rollback and invalidation; private storage, optional encryption using audited primitives, erase/retention/quotas and no default persistent conversations.
- **C09-R6** Full context range and memory accuracy, cached vs uncached equality, changed model/dtype invalidates cache.

## C10 — Native CPU and OS portability (Core)

- **C10-R1** Linux x86-64 and ARM64; Windows 10/11 x64 and ARM64 target; macOS Apple Silicon and Intel only where compiler/runtime qualifies. Explicit minimum OS/ABI per package.
- **C10-R2** Generic safe scalar path plus runtime-detected SSE4/AVX/AVX2/FMA/F16C/AVX-VNNI/AVX512/AMX; ARM NEON/DOTPROD/I8MM/SVE where available; never execute unsupported instruction.
- **C10-R3** Hardware discovery of physical/logical cores, cgroup/container/VM quota, NUMA, heterogeneous performance/efficiency cores, available memory and energy sensors.
- **C10-R4** Threads and separate prefill/decode workers, affinity, priority, polling, power plans, BLAS/Accelerate options and explicit default policy.
- **C10-R5** Portable filesystem/mmap/read-at, digest implementation, signals/cancellation, clock, socket, dynamic libraries and process lifecycle. Windows service/ACL/file-sharing and macOS sandbox/signing differences.
- **C10-R6** Per-OS fresh installed smoke, Unicode paths, read-only files, >4 GiB offsets, CPU-only without GPU driver, unsupported ISA refusal.

## C11 — GPU, integrated graphics and accelerators (Core → Frontier)

- **C11-R1** NVIDIA CUDA, AMD HIP/ROCm, cross-vendor Vulkan, Apple Metal, Intel SYCL/oneAPI/OpenVINO, and usable OpenCL; CPU fallback stays explicit and correct. Prioritize actual laptop devices.
- **C11-R2** Intel/AMD iGPU and Apple unified memory, discrete GPU, mixed vendor, integrated+discrete, device selection by stable identity and topology; no double-count of shared memory.
- **C11-R3** Windows graphics/driver support (Vulkan/CUDA/HIP/OpenCL; DirectML only on qualified backend path), Linux and macOS driver/SDK variants; optional mobile Adreno/Mali and NPU backends.
- **C11-R4** Capability map per operator, dtype, architecture, residency, memory type, device limit/driver version; runtime backend plugin discovery and validated ABI.
- **C11-R5** Multiple GPUs, layer/tensor/row/expert splits, peer links vs host staging and per-device budgets, device loss and fallback policy.
- **C11-R6** Longer horizon: WebGPU/WASM, Android/iOS, Qualcomm Hexagon/QNN, Intel NPU, CANN, MUSA and other maintained hardware classes where qualified; not baseline laptop promise.

## C12 — User-controlled execution and optimization flags (Core)

- **C12-R1** One typed configuration for CLI, config file, env, SDK and server request; generated help/manpages/JSON schema, config precedence and effective settings including provenance, units and defaults.
- **C12-R2** Proposed switches: --backend, --device, --threads, --threads-batch, --cpu-affinity, --numa, --cpu-only, --gpu-layers, --split-mode, --tensor-split, --main-gpu, --tensor-override.
- **C12-R3** --ctx-size, --batch-size, --ubatch-size, --kv-type-k/v, --activation-type, --kv-offload, --flash-attn, --rope-scaling, --context-shift.
- **C12-R4** --load-mode mmap|mlock|direct|read, --fit, --ram-limit, --vram-limit, --expert-cache, --expert-cpu-share, --prefetch, --placement auto|fixed, --overlap, --fallback refuse|cpu.
- **C12-R5** --spec-type, --draft-model, --draft-depth, --draft-device, --draft-kv, --seed, --strict, --deadline, --power-profile, --thermal-limit, --profile, --trace, --no-cache.
- **C12-R6** Presets: balanced, max performance, quiet/battery, exact, low memory, manual; advanced flags must be discoverable yet avoid dozens of inconsistent environment toggles. Unsupported flags error before load, never silently ignored.

## C13 — Memory fitting and explainable planning (Core)

- **C13-R1** Hardware-aware dry-run fit estimate for model weights, KV, scratch, experts, host/device staging, driver margin, system RAM/swap and storage; explicit actual vs estimate.
- **C13-R2** Dynamic admission by context, concurrent requests, model placement and output budget; reserve additional safety for shared iGPU memory.
- **C13-R3** Explain plan before execution; machine-readable allocation and reasons, immutable plan identity, save/reuse only when model/device/driver/config match.
- **C13-R4** Manual placement constraints and auto-tune, chosen versus rejected paths, calibrated profiles cache, safe retuning under pressure/thermal limits.
- **C13-R5** Downshift without changing promised semantics; reject when quality or budget cannot be preserved; real usage telemetry by tier.
- **C13-R6** Profiles latency, throughput, thermals, power, interactive vs batch and optional energy limits; no hidden OS tuning.

## C14 — Real CLI and developer ergonomics (Core)

- **C14-R1** Unified user verbs: run, chat, generate, serve, tokenize, detokenize, inspect, check, doctor, list, pull, import, show, remove, ps, load, unload, bench, calibrate, score, convert, quantize, version.
- **C14-R2** Model/prompt input via argv, file, stdin and raw tokens, interactive terminal plus script mode, stdout data separated from stderr logs, JSON/JSONL output and proper exit codes.
- **C14-R3** Standard aliases, --help/version/completion, explain defaults, clear errors with remedies, unknown options fail before expensive operations.
- **C14-R4** Interactive streaming, cancel/regenerate, role/system/preset controls, history opt-in, pipe compatibility, Unicode console and redirected output.
- **C14-R5** TUI status and hardware/model picker optional; no dependency on UI for normal workflows. Stable semantic command contract; old diagnostics may remain developer-only.
- **C14-R6** Dry-run commands verify exact model/data/driver support and give required resource suggestions.

## C15 — Local HTTP and streaming API (Core)

- **C15-R1** Model load readiness/liveness; native completion and token APIs; /v1/models, /health, /props/status, metrics optional, exact model selection.
- **C15-R2** OpenAI /v1/chat/completions and /v1/completions nonstream and SSE, correct choices, delta role/text, finish reasons, token usage and request IDs; no buffered pseudo-streaming.
- **C15-R3** OpenAI /v1/responses with typed input/output/tool items and event sequencing, stateful previous_response_id only once implemented; Anthropic /v1/messages and /count_tokens with proper content blocks and SSE.
- **C15-R4** Stop/cancel/timeout/disconnect handling, errors matching protocol, context limit and invalid JSON/body limits, bounded backpressure and no model fallback without explicit policy.
- **C15-R5** Schema-constrained output, streamed tools, reasoning separation, native raw-token generation, model-specific capability enforcement.
- **C15-R6** Native optional NDJSON/Ollama/Kobold compatibility aliases, versioned OpenAPI with offline docs; not required to clone all vendor-specific non-inference endpoints.

## C16 — Agent and ecosystem integration (Core → Parity)

- **C16-R1** Verified local Codex-compatible client through Responses and Claude Code through Messages, plus OpenCode, Cline/Continue, Aider, LangChain/LlamaIndex and common SDKs where protocol is supported.
- **C16-R2** Native model tool-capability metadata, tool schema, tool choice and validation, unique call IDs, parallel calls, ordered results, errors and retries; execution stays in authorized client by default.
- **C16-R3** Agent-ready model selection, stable endpoint, API key handling and explicit context requirements, no hidden cloud fallback; test with disposable repo/task.
- **C16-R4** Structured output, FIM/code completion interfaces; prompt templating/reasoning correctness across multi-turn loops and returned tool errors.
- **C16-R5** Optional separate MCP management/setup/diagnostic server, owner-approved tool execution with explicit scopes, no arbitrary code or network side effects by default.
- **C16-R6** Integration guides with copyable commands, known limitations and client version; actual verification separate from advertised API compatibility.

## C17 — Model lifecycle and scheduling (Core → Parity)

- **C17-R1** Long-lived model server so each request does not reload weights; deterministic load/unload, lazy/startup load, readiness while loading, idle/TTL eviction, explicit memory reclaimed.
- **C17-R2** Multiple loaded models and router with separate limits, exact aliases, model-specific profiles and no silent substitution; queue depth/timeouts/admission, fair scheduling and cancellation.
- **C17-R3** Multi-user isolated context, continuous/dynamic batching and prefill/decode scheduling, token budgets and backpressure; serial fallback when required.
- **C17-R4** Session ownership, prefix reuse by identity, fair model switch, partial stream and recovery; no cross-request state contamination.
- **C17-R5** Admin load/unload/pause/resume/drain/status/cache-clear, no active request eviction unless explicitly cancelled, idle service sleep/wake.
- **C17-R6** Memory/compute limits per request/model/device and overload status, grace shutdown/restart with safe session recovery.

## C18 — Developer SDK and embedding contracts (Parity)

- **C18-R1** Versioned C ABI with stable errors, opaque handles and size/versioned structs; model/context/sampler/sequence lifecycle, callback/cancel/thread safety, owned buffers and deallocation.
- **C18-R2** Shared library and static library build with only supported exports; exact platform ABI, headers and sample source.
- **C18-R3** Python wheels/SDK, simple local and HTTP clients; optional Rust, Go, JS/TS, .NET, Swift/Kotlin bindings after a stable ABI; not multiple divergent engine implementations.
- **C18-R4** Batch inference, tokenize/count/render/embeddings, stream callback, config introspection and capability discovery from same core.
- **C18-R5** API version negotiation, backward compatibility and deprecation policy; SDK docs, offline samples, no mandatory heavyweight ML stack for inference.
- **C18-R6** Optional plugin/provider interface with versioned capability metadata, private memory lifetime and isolation; reject incompatible plugins.

## C19 — Embeddings, reranking and specialized inference (Parity)

- **C19-R1** Dedicated embedding model support (encoder or decoder pooling), token/sentence vectors, normalization, dimension check, input length and batch.
- **C19-R2** Reranking scored pairs with supported model, ranking normalization and repeatable evaluation; no generative fake embedding.
- **C19-R3** OpenAI-compatible /v1/embeddings, rerank native endpoint, SDK/CLI; actual latency/memory and input usage.
- **C19-R4** Classification/decision scoring, token probabilities and logit extraction; specialized outputs only where real model architecture supports them.
- **C19-R5** FIM/code completion, sequence scoring, teacher-forced likelihood for evaluation; potential form/structured classifier as distinct capability.
- **C19-R6** LoRA runtime apply/scale/switch/remove with model/dtype compatibility, explicit per-request adapters and state/cache invalidation; control vectors optional.

## C20 — Vision, audio and multimodal (Parity → Frontier)

- **C20-R1** Model-native image input with verified projector encoder, resize/crop/token budgeting, multiple images, base64/local input and safe bounded decoding.
- **C20-R2** Video frames only if supported; frame sampling/timestamps/token limit, text+image/audio interleave and actual cost reporting.
- **C20-R3** Speech-to-text and audio input with real audio encoder/model, supported WAV/resampling, transcription/translation endpoints only where qualified.
- **C20-R4** Text-to-speech where supported by actual decoder/vocoder, streaming audio chunks and sound format; output controls and qualified audio formats.
- **C20-R5** Unified chat content types and multimodal token count, separate modality capability, correct image/context budget and user-facing errors.
- **C20-R6** Device placement for projector and generation, sidecar compatibility, disable remote URLs by default to avoid SSRF and huge inputs.

## C21 — Distributed, multi-GPU and larger deployments (Parity → Frontier)

- **C21-R1** Single multi-GPU host: enumerate/select mixed GPU/CPU devices, topology-aware split, tensor/pipeline/expert parallel placement and explicit layer balance.
- **C21-R2** Peer-to-peer vs host fallback, collective operation compatibility, physical device memory ledger, no unqualified topology assumptions.
- **C21-R3** Multi-process workers and optional RPC/cluster transport, authenticated peers, cancellation/timeout/backpressure and immutable model identity across nodes.
- **C21-R4** Split prefill/decode and multi-replica routing where beneficial; load balance by actual admission and context, not blindly by GPU count.
- **C21-R5** Saved plan, health, membership changes, node loss, explicit no cloud credentials involved unless user configures.
- **C21-R6** Keep laptop install independent of MPI/NCCL or distributed scheduler dependencies; optional modules.

## C22 — Evaluation, benchmark and debugging tools (Core)

- **C22-R1** Built-in bench real prompt lengths/generation/concurrency, cold/warm/first-token vs decode, reproducible JSON/CSV, raw samples and exact effective config.
- **C22-R2** Reference score teacher forced tokens/top-k/full logits, per-layer values and independent numeric comparison, deterministic fingerprint, token-vocabulary parity.
- **C22-R3** PPL/KLD, representative task accuracy, code execution, long-context retrieval, multilingual and tool-call/schema validity; separate speed and accuracy gates per model variant.
- **C22-R4** Hardware/memory, transfer/kernel timings, queue delays, cache/prefill counters, energy/noise/thermal and sustained performance; record unsupported sensors as unknown.
- **C22-R5** Test corpus manifests, reproducible dataset revisions, exact prompts and seeds, fair same model/quant/context/flags when comparing. Retain failure data.
- **C22-R6** Developer tools for GGUF/model inspection, tensor layout, benchmark and calibration, trace/export with secrets redacted; no hidden remote benchmarking.

## C23 — Security, privacy and reliability (Core)

- **C23-R1** Local-first and offline, no telemetry/cloud fallback by default; loopback or private local socket; nonloopback explicit and authenticated, TLS via audited OS/library/reverse proxy.
- **C23-R2** API keys from protected config/env/key-file, scoped admin/inference, auth every useful endpoint, safe CORS, request budgets, rate/queue limits, secret redaction.
- **C23-R3** Threat model for untrusted GGUF, malformed tokenizer/templates, conversion files, plugin libraries, media, HTTP requests and caches; no arbitrary deserialization or remote code.
- **C23-R4** Fail closed on unsupported type/backend, wrong digest, OOM, device loss, expired state; cancel safely, clear pending state, recover and restrict persistent history.
- **C23-R5** Sandbox/least privilege with platform-dependent controls; no model-initiated OS tool execution unless separately authorized; safe owner-only cache permissions and path checks.
- **C23-R6** Fuzzing, sanitizers, memory bounds, negative permission tests, CVE/dependency scanning, signed artifacts, documented disclosure and incident/recovery steps.

## C24 — Observability and diagnostics (Core)

- **C24-R1** Version/build/model digest, effective configuration, driver/runtime and CPU/device IDs, readable diagnostics and redacted JSON doctor export.
- **C24-R2** Actual memory ledger, mapped/resident/working set, cache hits/evictions, transfer bytes, active context, stage timings and concurrency, pressure/battery/temperature observations.
- **C24-R3** Health/started/loaded/faulted state, queue/slots, per-request IDs, throughput/latency/first-token/finish reasons; optional Prometheus metrics.
- **C24-R4** Logging levels, timestamps/format/output file and rotating quotas, structured errors with exact unsupported feature and remedy, prompts/outputs opt-in only.
- **C24-R5** Debug state snapshot/replay and profiling tool, bounded trace overhead, hardware absent vs zero actual work distinguished.
- **C24-R6** UI/CLI/web status basic read-only monitoring and user-visible explanation for auto choices, cannot imply hardware acceleration unless measured.

## C25 — Installation, packages and distribution (Core → Parity)

- **C25-R1** Signed versioned executable archives for Linux x64/ARM64, Windows x64/ARM64, macOS arm64/x64 only after actual qualification; CPU base small, optional accelerator packs.
- **C25-R2** One-command installation with pinned download checksums, no opaque admin or dependency changes; manual install/source build, portable/no-install archives, offline package.
- **C25-R3** Native package managers when qualified: Homebrew, Winget, Scoop, apt/deb, rpm, Arch/AUR, Nix, Python wheels; Docker/OCI CPU and backend variants; systemd/Windows service/launchd optional.
- **C25-R4** Runtime dependencies and minimal OS/driver/ISA floor; diagnostic doctor and failure remediation. Exact ABI contracts, CPU fallback even if GPU unavailable.
- **C25-R5** Checksum/signature/SBOM/license manifest, reproducible build provenance, exact release artifacts; update/downgrade/rollback/uninstall with explicit model/cache preservation or deletion.
- **C25-R6** Distribution separate from weights, small core binary, optional tooling/UI/backends without forcing Python/Node or GPU SDK on basic CPU users.

## C26 — Evidence-based compatibility and CI (Core)

- **C26-R1** Machine-readable, versioned registry of model architecture → artifact and quant → tokenizer/template → OS/CPU/GPU/backend → supported operation → context/mode → evidence.
- **C26-R2** Status labels: verified real installed, verified real source/build, synthetic parity, compile-only, experimental/partial, unsupported, hardware/access blocked. Negative claims include reasons.
- **C26-R3** Auto-generated support docs, searchable JSON and CLI --capabilities; native diagnostics and server advertised capability reflect exact active model/backend/config.
- **C26-R4** Build matrices and fast deterministic PR tests, malformed input/fuzz/ABI gates; slower physical hardware, full model, context and real agent certification separate; no false green or blocked PR for external absent hardware.
- **C26-R5** Release candidates tested via real shipped installation, old/new comparison, exact artifact promotion rather than rebuild, reproducible failure logs, rollback and staged update.
- **C26-R6** Discover new upstream formats/architectures/driver combinations through read-only inventory updates; triage reusable primitives, no automatic unreviewed model downloads.

## C27 — Optional user experience and applications (Parity → Frontier)

- **C27-R1** Small, accessible built-in terminal/chat playground with actual token streaming, stop/regenerate, current model and performance status, context usage and editable system/settings.
- **C27-R2** Optional browser or native desktop app model explorer, fit preview, select/load/unload, local API URL copy, server lifecycle, presets, logs and recovery; no forced GUI.
- **C27-R3** Local conversation import/export, ownership/retention/erase, explicit file support and attachment safety; no cloud account requirement.
- **C27-R4** Advanced user inspect/calibrate/benchmark panels, power/thermal modes and transparent resource cost; advanced settings discoverable without exposing internal IDs by default.
- **C27-R5** Separate product-level SDK/examples for team or agent workflows, no lock-in. Support existing self-hosted UIs instead of rebuilding all of them.
- **C27-R6** Mobile/browser user experience and specialized deployments only once underlying runtime qualifies; do not mistake polished UI for inference completeness.

## C28 — Full generation-mode and optimization feature switches (Parity)

- **C28-R1** Speculative modes with separate verifier/draft artifact: standard draft, embedded/external MTP, architecture-specific DFlash/DSpark/EAGLE-style only with exact compatibility, n-gram/repeat/suffix lookup, adaptive width and explicit off.
- **C28-R2** Draft GPU/device/threads/context/cache type/quant and confidence/depth bounds, provenance and fallback; expose proposed vs accepted vs committed tokens and reject incorrect draft shape before load.
- **C28-R3** Attention variants (ordinary/flash/sparse/MLA/sliding window), prefill vs decode kernel choices, backend capture/graph reuse and packed/repack strategy controls, with exact compatibility reporting.
- **C28-R4** Expert placement and forecasting options: hot/cold/RAM/VRAM/SSD tier limits, demand/predictive/off, cache capacity, CPU expert worker budget, overlap setting and cache flush.
- **C28-R5** Explicit numerical policy: strict deterministic vs bounded quality modes, precision overrides, exact parity/evaluation settings, auto/manual calibration and safe disable switches.
- **C28-R6** Expose feature flags from a single schema, including available values, default, constraints, effect, actual active vs requested state and evidence tier. Experimental options never quietly become default.

## C29 — Configuration profiles, tuning and operational workflow (Parity)

- **C29-R1** Named persistent profiles for hardware/model/usage; list/create/edit/clone/delete/import/export, explicit effective config and source precedence.
- **C29-R2** Calibration produces a profile certificate with hardware/driver/toolchain/model hash, workload and metrics; don't reuse after a material identity change.
- **C29-R3** Tune plan/run/compare/apply/rollback with bounded trial budget; no permanent change without verified benefit and quality.
- **C29-R4** Profile history and exact version rollback, safe backup/restore and default config when incompatible; separate runtime overrides from saved defaults.
- **C29-R5** Process restart/drain/idle/unload and status; changes that need reload state exactly what will happen; no interruption of other requests by default.
- **C29-R6** Diagnostic reports and model-specific approved presets can be shared without leaking paths, credentials, prompts or personal host IDs.

## C30 — Extension and long-term maintenance (Parity → Frontier)

- **C30-R1** Public model/backend/operator contracts with compatibility versioning; machine-readable registration and supported kernels, tensor formats and architecture primitive combinations.
- **C30-R2** Plugin modules can extend formats, architectures/backends and API adapters without copying separate core runtimes. Trusted discovery, integrity validation, crash/ABI isolation, optional dependencies.
- **C30-R3** Standard developer templates for new model family, quant codec, backend and client, generated manifests, reference fixtures and acceptance contract.
- **C30-R4** Documented upgrade/deprecation lifecycle, state/format migration and stable CLI/API/ABI compatibility; old validated model/profile exports remain readable or explicitly migrate.
- **C30-R5** Automated dependency/license inventory, reviewed upstream changes, pinned toolchain, narrow accelerators and no unnecessary mandatory dependencies.
- **C30-R6** Public issue vocabulary for unsupported combinations with minimal reproducible and redacted diagnostics, reproducible contribution procedures when project opens contributions.

