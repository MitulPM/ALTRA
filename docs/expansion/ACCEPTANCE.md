# Completeness expansion acceptance ledger

Frozen approved scope: 180 bundles in REQUIREMENTS.md. This integration-pass ledger counts only complete bundles once all their acceptance evidence is established. Partial includes capabilities inherited from v8 and newly implemented source; it is not an implementation percentage. OPEN means no sufficient evidence recorded, not necessarily no code. Hardware, model and OS qualification remain separate.

| ID | Status | Current evidence and gap |
|---|---|---|
| C01-R1 | PARTIAL | gguf.blood + gguf_portable.blood: v2/v3 LE and v3 BE structural inspection; BE execution refused, v1 migration absent. |
| C01-R2 | ACCEPTED | Typed metadata-get native query for all 13 wire types, exact 64-bit integers/offsets and IEEE bits, bounded nested arrays and pagination, unknown well-formed keys and declared provenance/license/tokenizer/template/architecture fields. Actual 72 typed queries across v2/v3 LE and v3 BE, 30 malformed/budget refusals and 21 official Tiny/Qwen metadata fields independently checked. Provenance not trusted from header. |
| C01-R3 | PARTIAL | gguf.blood, unified.blood: retained metadata and family candidate checks; not generic runtime. |
| C01-R4 | PARTIAL | Actual four-shard inspect plus native LE split/merge roundtrip identical TinyStories file; split inference/automatic recovery and >4GiB actual witness remain open. |
| C01-R5 | PARTIAL | gguf.blood, gguf_tests.blood, split_inspect_tests.blood: defensive structure, spans and snapshot; BE and unknown format cells remain. |
| C01-R6 | ACCEPTED | One native inspect-gguf [--hash] for single and conventional split set, typed JSON errors/range availability/family candidate, per-tensor dtype/offset/size/codec and histogram warnings; actual official Tiny 57 tensors, 4 real split members and 5 exact full payload hashes; synthetic BE inspection-only, missing/truncation/bad-magic refused. No runtime admission inferred. |
| C02-R1 | ACCEPTED | Native F32/F16/BF16 row arithmetic, exact I8/I16/I32/I64 auxiliary inspection (decimal strings), explicit F64 inspection-only IEEE bits/value and nonfinite null, LE/BE synthetic real file proof: 8 integer extrema checks, 4 exact F64 bit cases, 3 float row oracles, 11 refusal cases; integer/F64 row inference never silently narrowed. Whole-model and GPU qualification separate. |
| C02-R2 | PARTIAL | 32 pinned scalar storage codes, golden row/matvec tests; whole-model selected mixed encodings not qualified. |
| C02-R3 | PARTIAL | IQ1/2/3/4 row oracle; actual importance recipes/mixed model and GPU remain. |
| C02-R4 | PARTIAL | TQ/Q1/Q2/MX/NVFP4/F8/PTQ row oracle from pinned b13368; fork namespace and actual models remain. |
| C02-R5 | PARTIAL | Existing exact LFM tensor role checks and row codecs; no general mixed-model/GPU role matrix. |
| C02-R6 | PARTIAL | Explicit q8a vs fp32, F32 KV default and experimental quant KV; broader compute/cache/backend types remain. |
| C03-R1 | PARTIAL | Versioned six-row declarative architecture registry drives ordinary candidate classification, required core tensor roles and existing reusable full header graph validators. Actual Tiny, dense LFM, Qwen2 and generic Smol passes and 3 malformed header/context refusals. Hosted Qwen3/MoE newly integrated registry checks pending. No broad model claim. |
| C03-R2 | PARTIAL | TinyStories, dense LFM, real SmolLM/GQA and official full LFM2-MoE native execution with 10/10 measured exact token pairs in frozen two-case comparator-mode quality gate; actual official Qwen2.5-0.5B and Qwen3-0.6B Q8 raw 6/6 each narrow token witnesses; broader families and task evaluation open. |
| C03-R3 | PARTIAL | Existing LFM MoE/shortconv/GQA and general dense Llama GQA/RoPE/SwiGLU; broader encoder, sparse/MLA/SSM family coverage incomplete. |
| C03-R4 | PARTIAL | Exact selected dense/LFM roles plus native Llama tied/explicit output and GQA; Qwen2 split-half rotary and Q/K/V bias, Qwen3 separate Q width and per-head Q/K RMSNorm pinned graphs now real raw generation; broader numerical semantics incomplete. |
| C03-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C03-R6 | ACCEPTED | Versioned exact intake records for Qwen2/3 and LFM2 dense/MoE; actual four pinned upstream source blobs verified (Git object hash) and 32 historical exact measured pairs checked. Current 5/5 real raw replay on official Qwen2/LFM2 dense, 4 artifact unknown-architecture/changed-weight refusals, 7 tampered manifest cases. Broader families remain C03-R2. |
| C04-R1 | ACCEPTED | Native exact official six-model metadata catalog (source revision/file, SHA, bytes, license/context/modality/quant), bounded recursive local file/folder discovery, explicit user-provided HF cache coordinates and exact standard symlink or regular snapshot, conservative observed CPU fit. Actual Tiny/Qwen full hashes and fits, 1 valid/2 malformed-or-link folder records, 9 refused cache/path/digest cases; physical GPU/full MoE fit unknown; acquisition separate. |
| C04-R2 | PARTIAL | Native BLOOD explicit public official acquisition orchestrates system HTTPS curl without shell/fallback; actual pinned Tiny full 26,671,328 bytes author SHA and publication, real loopback preallocated disk, durable 4MiB SIGINT/resume, six invalid authority/offline/path/hash/overwrite refusals. Gated-auth authority workflow and broader platform qualification remain missing. |
| C04-R3 | ACCEPTED | Native private managed store verified import/copy/export/list/remove, shared active and historical blob refcounts, append-only CAS alias revisions and exact rollback. Explicit separate release-history and reclaim only when zero active/retained references, exact CAS/confirmation/model digest/path/nlink, mutation lock. Actual Tiny copied/rollback output, physical store blob deletion, concurrent import/reclaim, hardlink/corruption/stale refusal, SIGKILL lock recovery, unchanged originals. No global GC, never-referenced orphan left intentionally; Linux owner-controlled POSIX scope. |
| C04-R4 | PARTIAL | inspect-safetensors metadata preflight only; no conversion/import/config index. |
| C04-R5 | ACCEPTED | Native format-policy reports GGUF validated-only and safetensors/split/BE inspection-only; optional ONNX/MLX/foreign adapters not justified, explicitly unsupported. Actual 10 input and 3 flag refusals, unchanged artifacts and genuine GGUF generation; no pickle/remote code/implicit converter. Syscall tracing unavailable; not sandbox certification. |
| C04-R6 | PARTIAL | Pinned separate local model artifact identity and official catalog; adapters/projectors/modality metadata incomplete. |
| C05-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R2 | PARTIAL | 15 native scalar row encoders including six K types, 32 decoders; K official golden bytes and actual Q8→Q4_0 full selected-row re-quant; IQ encoders, importance recipes and broad model qualification remain. |
| C05-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R4 | PARTIAL | Actual TinyStories split/merge byte-identical and native lossy Q8→mixed Q4_0 43 tensors, 474624 blocks exact official oracle; other conversions/shards and quality gates remain. |
| C05-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C05-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C06-R1 | PARTIAL | Native Tiny and three pinned GPT2/BPE variants (LFM, SmolLM, Qwen2); 53/53 actual Qwen text reference IDs, general WordPiece/unigram and arbitrary variants absent. |
| C06-R2 | PARTIAL | Pinned BOS/EOS/PAD and model/force/omit Smol policy, explicit control token constraints; broader FIM/chat and special token policy incomplete. |
| C06-R3 | PARTIAL | 116/116 admitted Smol multilingual/whitespace raw ID vectors and 47 byte roundtrips exact, four lossy upstream inputs deliberately refused; prior LFM 127/127 and Qwen2 53/53, broader variants incomplete. |
| C06-R4 | ACCEPTED | Native incremental JSONL detokenize-stream with per-token reversible bytes and complete UTF-8 text, explicit malformed/incomplete terminal error, ordinary raw detokenize and token-count; verified actual pinned Tiny, LFM2.5, SmolLM and Qwen2.5 across split scalars, whitespace/newlines and 16 refusal/count cases each. Other tokenizer families tracked by C06-R1/R3. |
| C06-R5 | PARTIAL | Unified tokenize-model/detokenize plus native token-count, metadata fingerprint and JSONL stream; Smol/Qwen explicit BOS policies, LFM chat tokenize; native Python client and token APIs local, HTTP tokenizer/general templates incomplete. |
| C06-R6 | ACCEPTED | Native tokenizer-info header-only inspection binds exact metadata revision and template SHA; independent actual Tiny/LFM/Smol/Qwen metadata parsing verifies hashes, mutation tests reject revision reuse; retained context cache full verified model SHA binds tokenizer/template bytes. No model payload-loaded claim. Unsupported tokenizer schemes separately tracked in C06-R1. |
| C07-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R2 | PARTIAL | Native exact LFM, SmolLM and Qwen2 plain system/user/assistant template contracts; Qwen actual 19/19 byte/ID render and 13/13 policy refusals, tools and broader roles absent. |
| C07-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R4 | PARTIAL | LFM, SmolLM and Qwen2 chat render/tokenize and actual completion; truncation/override not universal. |
| C07-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C07-R6 | PARTIAL | 127 exact LFM cases, 25 SmolLM and 19 Qwen plain-chat rendered byte/token sequences, actual Qwen greedy greeting incl EOS exact; generic Jinja, tool/agent templates not verified. |
| C08-R1 | PARTIAL | sampling.blood seeded plus listed filters fixed order; adjustable order and cross-model acceptance incomplete. |
| C08-R2 | PARTIAL | penalties, bias, ban, EOS, exact stop implemented; DRY/Mirostat/XTC/dynamic temp missing. |
| C08-R3 | PARTIAL | sampling_cli JSONL, stop bytes, tokens, finish reason, deadline and top-logprobs; model-specific cap still narrow. |
| C08-R4 | PARTIAL | Native finite token trie with actual Tiny/LFM generation and exact Tiny boolean/string-enum schema subset; general GBNF/JSON Schema/streaming absent. |
| C08-R5 | PARTIAL | stochastic.blood exact discrete law and actual held-out serial trial; full stochastic spec/quality still open. |
| C08-R6 | ACCEPTED | Native sample-ids preflight checks every exposed parameter/duplicates/conflicts/model token limits before mapping, progressive bounded header-only actual consumed graph roles/tokenizer checks, mapped header identity binding, requested/effective profile with inactive greedy filters and validated budgets. Actual Tiny and official dense LFM preflight/runtime profiles exactly match; 18 argument and 4 header refusals per model, two real runtime and two preflight cases each. Broader sampler methods/models separately tracked. |
| C09-R1 | PARTIAL | CPU fit/context limits and actual SmolLM 512-token raw prompt under context1024; no full model range/retrieval quality/rope scaling acceptance. |
| C09-R2 | PARTIAL | F32 paged store and Q4/Q8 trial; Q4 divergence, Q8 single trial does not qualify, other precision absent. |
| C09-R3 | PARTIAL | existing exact prefix reuse and state identity; tenant/model server isolation and eviction incomplete. |
| C09-R4 | PARTIAL | existing explicit checkpoint/restore and page constraints; shift/sliding and full range missing. |
| C09-R5 | ACCEPTED | Native explicit owner-private 0600 executable/model/mode-bound V2 snapshot, atomic no-replace durable publication, monotonic rollback, bounded 32 snapshots/2GiB retention, exact inventory CAS, durable tombstone then unlink and retry, no by-default persistence. Actual full LFM exact rollback token, same-engine check, erase/replayed invalidation, stale revision/quota/symlink refusals. Legacy V1 readable with identity limitation; optional encryption unqualified, use independent encrypted volume. |
| C09-R6 | PARTIAL | existing local restart parity, exact cache identity; full context lattice unqualified. |
| C10-R1 | PARTIAL | Actual Linux x64 and ARM64 CPU reference/native CI; actual Windows x64 and macOS ARM64 CPU generation; Windows capacity regression and Mac installed session/native host regressions passed. Broader architecture/device matrix incomplete. |
| C10-R2 | PARTIAL | Linux explicit generic CPU build tested on capable host and optimized default remains; older CPUs/ISA runtime dispatch ladder not fully validated. |
| C10-R3 | PARTIAL | Linux ARM Features and existing procfs quota/memory observations; other platform values explicitly unavailable, NUMA/heterogeneous incomplete. |
| C10-R4 | PARTIAL | explicit thread request/clamp; separate phases/priority/affinity options incomplete. |
| C10-R5 | PARTIAL | Native retained-FD SHA and target-guarded Mac/Win host memory observer probe with exact ABI IR; actual macOS ARM64 and Windows x64 native memory observation passed; Windows and Mac actual ordinary admission/refusal/recovery and generation passed (Mac installed proof separated from compiler). Broader platform and device qualification open. |
| C10-R6 | PARTIAL | Actual Linux x64 and ARM64 CPU reference generation, installed package and shared/static C ABI; actual Windows x64 and macOS ARM64 CPU reference generation; Windows admission tests and Mac installed session/native host tests passed; Mac/Windows CLI packages, Windows exact ABI exports and full matrix incomplete. |
| C11-R1 | PARTIAL | OpenCL native source with Windows/macOS fixed target-specific loader and actual Linux no-platform refusal; cross-target IR verified. Physical GPU execution unqualified; other accelerator backends unsupported. |
| C11-R2 | PARTIAL | existing topology/CPU refusal and probe; real heterogeneous qualification open. |
| C11-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C11-R4 | PARTIAL | capabilities CLI lists narrowed actual evidence, not full hardware ABI/operator matrix. |
| C11-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C11-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C12-R1 | PARTIAL | unified generate strict options and explicit profile config; remaining flags/transport modes open. |
| C12-R2 | PARTIAL | unified --threads, existing OpenCL graph CLI/CPU mode; full backend, affinity and device syntax missing. |
| C12-R3 | PARTIAL | unified context, existing chunk/prefill and separate KV trial; all other flags not generalized. |
| C12-R4 | PARTIAL | existing mmap session/placement/graph budgets; no unified full memory/load flag contract. |
| C12-R5 | PARTIAL | existing exact speculation modes, seed/deadline/power/trace and profiles; draft model/device and complete flag contract remain. |
| C12-R6 | ACCEPTED | Native preset-catalog exposes balanced/max-performance/quiet/battery/exact/low-memory/manual and legacy fast; eight actual Tiny applied profiles, explicit single-worker override of unsupported four-worker defaults, unknown preset/flag refusal. Advanced native feature-flags discovery, no implicit mode or driver fallback; not performance, energy or acoustic certification. |
| C13-R1 | PARTIAL | CPU weights/state/scratch/headroom fit estimate, actual observed memory upper bound; GPU estimates/SSD not included. |
| C13-R2 | PARTIAL | unified CPU admission, existing explicit context and generator limits; multi-request/placement not integrated. |
| C13-R3 | ACCEPTED | Native immutable CPU plan receipt binds exact model, executable, hardware class/affinity, driver-none and requested/effective config, conservative allocation and reasons, rechecks live memory; exact copied Tiny receipt/ordinary generation parity and 12 identity/config/refusal checks. Unsupported GPU/MoE placement explicitly refuses, not physical-device qualification. |
| C13-R4 | PARTIAL | existing calibration routes, graph/worker mode selection; portable saved tuning incomplete. |
| C13-R5 | PARTIAL | existing fail-closed CPU/pressure and ownership boundaries; broad runtime telemetry not complete. |
| C13-R6 | PARTIAL | existing phase/thermal/power commands; real laptop energy and policies not qualified. |
| C14-R1 | PARTIAL | unified generate, model-info, tokenize-model, detokenize, doctor, score, plan, quant commands; many user verbs remain. |
| C14-R2 | ACCEPTED | Unified native generate with one explicit argv/file/stdin text, argv/file/stdin raw token source plus interactive terminal, IDs/text/JSON/JSONL output, separated stderr logs and proper exits. Actual exact Tiny and Qwen 12 structured combinations per model, 2 text outputs, 11 negative paths, 2 redirected and 1 real PTY interactive turns each. Other family text/streaming limitations separately tracked. |
| C14-R3 | ACCEPTED | Native help, -h/-V/--completion aliases, 186 commands with equivalent per-command help forms; explicit defaults/typed errors/early lexical rejection, 16 negative cases, actual default/explicit exact token parity; Bash generated real completion, Zsh registration and callback validated (UI compadd observed via stub). Stable public contract; developer probes retain experimental status. |
| C14-R4 | PARTIAL | actual sampled token output, explicit deadline; native interactive terminal UX not complete. |
| C14-R5 | ACCEPTED | Native CLI contract v1.0 with 186 unique native verbs, 188 syntax forms, 21 stable workflows; exact help/alias/dispatch parity, 20 direct stable commands and real serve-local via installed SDK; 6 malformed refusals. TUI optional and absent; no runtime UI dependency. |
| C14-R6 | PARTIAL | Native exact CPU dry-run validates trusted hash, input vocabulary/mode/context/threads, model graph roles and observed resource allocation with concrete remedy, explicit CPU driver-none/GPU unqualified. Actual Tiny, Qwen2, dense LFM and Smol and six invalid data/mode/hash/role refusals. Qwen3 actual new dry-run hosted recheck pending. |
| C15-R1 | PARTIAL | Authenticated native raw health/models/capabilities and fixed exact Tiny /v1/models; no dynamic model selection or full readiness contract. |
| C15-R2 | PARTIAL | Actual raw-token OpenAI completion wire subset with genuine incremental SSE, disconnect cancellation and valid finish semantics for pinned Tiny only. Chat, general text and broad API/SDK support absent. |
| C15-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C15-R4 | PARTIAL | Native bounded auth/header/body/inference deadline, true incremental SSE peer disconnect and model-mutation error; full hard cancellation/concurrency/protocol scope incomplete. |
| C15-R5 | PARTIAL | Actual Tiny streamed completion and finite constrained JSON/raw grammar CLI; service schema-constrained streaming/tools/reasoning absent. |
| C15-R6 | ACCEPTED | Versioned OpenAPI 3.1 exact native six method/path contract with offline docs; actual 32 Tiny/Qwen and 16 full MoE request checks, Tiny SSE and explicit unsupported optional NDJSON/Ollama/Kobold. Hosted MoE 52934669409 and Qwen 52934669485 passed. |
| C16-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R3 | PARTIAL | Local authenticated exact model/raw completion endpoint; no actual coding agent integration or context requirements qualification. |
| C16-R4 | PARTIAL | Native finite structured output and raw generation only; FIM/tool and genuine agent loop absent. |
| C16-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C16-R6 | ACCEPTED | Offline source-build/installed SDK 0.0.1 and 0.0.2 guides, actual pure native CLI and authenticated HTTP/SSE tests; supported client versions and honest external agent/third-party limitations. Actual Codex/Claude agent tasks held separately by C16-R1/R3. |
| C17-R1 | PARTIAL | Actual fixed Tiny, pinned Qwen2.5 and official MoE mapped once in native HTTP, serial requests and bounded exit; actual Qwen2 A→B→A state isolation. Dynamic load/unload/TTL lifecycle absent. |
| C17-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R4 | PARTIAL | Native independent request sessions and old exact-prefix state; no service-level reuse or multi-user owned cache. |
| C17-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C17-R6 | PARTIAL | Bounded serial HTTP limits and startup readiness, existing memory admission/recovery; no multi-model graceful drain/restart state. |
| C18-R1 | PARTIAL | Native seven-export row codec/version/GGUF preflight C ABI v1, caller ownership and transactional outputs; model/context/sampler handles and lifecycle absent. |
| C18-R2 | PARTIAL | Linux x64/ARM64 native shared and static artifacts, generated C header and foreign consumer; exact Linux shared export allowlist and 80 threaded ctypes codec roundtrips; Mac ARM64 shared/static C and ctypes passed (52920297545); Windows DLL actual version, codec/80 threaded roundtrips, exact GGUF prefix and pointer/transaction tests pass, but five extra unprefixed runtime aliases violate strict export gate. Model ABI separately open. |
| C18-R3 | ACCEPTED | Dependency-free Python wheel 0.0.1 built and installed offline; actual native CLI/tokenizer/count/generate/digest refusal, loopback models/health/raw/text/SSE and bad-bearer refusal passed; no engine/weights bundled. Optional other bindings follow stable ABI. |
| C18-R4 | PARTIAL | ABI row codecs/preflight and capability flags only; no batch inference/tokenizer/embedding/callback API. |
| C18-R5 | ACCEPTED | SDK 0.0.2 explicit CLI/HTTP API major and protocol negotiation, incompatible future peer refuses before generation, deprecation/ABI version policy, offline examples, actual 0.0.1 and 0.0.2 wheels on same integrated native v1; zero runtime package dependencies. |
| C18-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C19-R4 | PARTIAL | scoring.blood native target probabilities and rank; no classification-specific architecture. |
| C19-R5 | PARTIAL | native teacher-forced scoring; FIM/classifier model paths absent. |
| C19-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C20-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C21-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C22-R1 | PARTIAL | Pinned benchmark matrix plus actual matched resident HTTP Tiny CPU benchmark and 3-way signed SIMD optimization (15/15 exact); actual full MoE 10/10 resident completed-task exact boundary, native 1.89/2.36s vs llama.cpp .33/.39s; actual pinned Qwen2.5 resident raw 15/15 measured pairs exact (slower than llama.cpp); broader device/concurrent/sustained engine-phase evidence incomplete. |
| C22-R2 | PARTIAL | Native score teacher-forced rank/probability/PPL and Llama score IDs; full logit export and per-layer oracle broader comparisons incomplete. |
| C22-R3 | PARTIAL | Native teacher-forced perplexity and aligned logit KL/MSE/cosine; actual SmolLM full 49152-logit q8zen4 witness max absolute 9e-7, KL 4.065e-14; broader contexts/model and task quality incomplete. |
| C22-R4 | PARTIAL | Existing phase/telemetry/transfer and power unknown semantics; real hardware/concurrency not qualified. |
| C22-R5 | ACCEPTED | Versioned authored native-token corpus by manifest and harness digest, precise prompt IDs/seeds/quant identity and matched requested settings, explicit mismatched timing/context caveats; actual frozen Tiny resident rerun 15/15 exact and retained failed optimization receipt. Representative task quality tracked in C22-R3. |
| C22-R6 | ACCEPTED | Actual model-info, inspect-gguf, tensor quant-row, doctor, benchmark 5 exact pairs with native allowlisted redacted report, real CPU calibration certificate/recheck and actual official LFM bounded 60 layer rows with token/path redaction. Benchmark uses local self binary only; no hidden remote run. |
| C23-R1 | PARTIAL | Local-only, no hidden network/cloud; no independently qualified general service/TLS yet. |
| C23-R2 | PARTIAL | Native loopback authentication, strict limits and exact OpenAI subset with no secret logging; scoped roles/full key management/rate limiting/TLS absent. |
| C23-R3 | ACCEPTED | docs/THREAT-MODEL.md covers each required untrusted surface, trust/authority, existing defensive tests and residual risks; no arbitrary deserialization, model/template code, external media or untrusted plugin execution in admitted workflows. Fuzz/security certification separately C23-R6. |
| C23-R4 | PARTIAL | Existing strict refusal/cancellation/recovery and native hash; physical device loss/restart gates open. |
| C23-R5 | PARTIAL | Read-only nofollow source, owner-scoped local checkpoints; no full platform sandboxing. |
| C23-R6 | PARTIAL | existing local privacy and limits; full cross-platform/security qualification incomplete. |
| C24-R1 | ACCEPTED | Native doctor and authenticated active service diagnostics report engine/build SHA/model/actual configuration, native runtime, public CPU class and explicit CPU driver-none/device null, redacted paths/credentials/prompts. Actual Tiny scalar/Q8A, Qwen and full official MoE (hosted 52936249654) descriptors and API checks green; physical GPU execution tracked separately. |
| C24-R2 | PARTIAL | existing phase timing and host counters; physical GPU sensors unavailable. |
| C24-R3 | PARTIAL | Native health/ready and capability endpoints with serial request bounds; no IDs, queue latency/Prometheus or broad metrics. |
| C24-R4 | PARTIAL | existing explicit unknown and driver enumeration; broad error codes/diagnostics incomplete. |
| C24-R5 | PARTIAL | existing exact identity/qualification; full profiling/multi-OS validation incomplete. |
| C24-R6 | PARTIAL | Native doctor JSON and CLI memory/phase/status, explicit no physical GPU; UI and complete decision explanations open. |
| C25-R1 | PARTIAL | Actual local unsigned Linux x64/ARM64, macOS ARM64, Windows x64 native packages and reference tests; signatures, releases and other architectures incomplete. |
| C25-R2 | PARTIAL | Pinned native development archives and source-build/manual install for Windows x64, macOS ARM64, Linux x64/ARM64; one-command signed download and release not yet implemented. |
| C25-R3 | PARTIAL | Local native packages and installed SDK wheel actual; no OS package manager or OCI acceptance. |
| C25-R4 | PARTIAL | Linux x64/ARM64 toolchain pins and actual reference tests; Windows/macOS ABI/driver/older ISA floor missing. |
| C25-R5 | PARTIAL | Existing archive hash and same-built-binary packaging reproducibility; signed SBOM/update/rollback absent. |
| C25-R6 | ACCEPTED | Native CPU archives separate from weights and optional SDK; actual fresh installed exact generation on Linux x64/ARM64, macOS ARM64 and Windows x64, 1.34–1.54 MB desktop portable ZIPs, no Python/Node/GPU SDK runtime. Broader platform/accelerator packs and signed release tracked C25-R1/R3/R5. |
| C26-R1 | PARTIAL | Native versioned support-matrix binds exact model/target/mode/operation and evidence; full operator/device/architecture matrix and automatic expansion not yet complete. |
| C26-R2 | ACCEPTED | Native versioned support-matrix emits all seven explicit status tiers (installed, source/build, synthetic, compile-only, experimental/partial, unsupported, hardware-blocked), evidence and negative limits per record, unknown combinations unqualified; no current availability inference. Wider registry coverage in C26-R1. |
| C26-R3 | ACCEPTED | Generated support docs, searchable JSON and --capabilities; actual Tiny scalar, Q8A, Qwen and full official MoE active descriptor matches exact model digest, backend, arithmetic and limits. Authenticated capabilities, /models and health agree; hosted MoE 52934669409 and Qwen 52934669485 passed. |
| C26-R4 | PARTIAL | Actual Linux x64 and ARM64 GitHub Actions run green with 300 native tests and real CPU model/reference operations; physical GPU, Mac/Win install and broader model/agent qualification missing. |
| C26-R5 | PARTIAL | existing pinned manifests and SHA; candidate release promotion/certification missing. |
| C26-R6 | ACCEPTED | Explicit metadata-only upstream review tool, official GitHub exact revisions/tree inventory, actual 129 llama.cpp changes and OpenCL/Vulkan header baselines, classified review-only candidates; no source/weight downloads or auto-upgrades. |
| C27-R1 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R2 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R3 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R4 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C27-R6 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C28-R1 | PARTIAL | Existing greedy lookup/off/adaptive and stochastic diagnostic; no separate draft artifacts or MTP. |
| C28-R2 | PARTIAL | Existing proposal/commit trace; separate draft device/KV/provenance absent. |
| C28-R3 | PARTIAL | Existing ordinary/paged GQA and selectable prefill, fused, graph modes; alternate attention variants absent. |
| C28-R4 | PARTIAL | Existing CPU expert cache, forecast and graph/placement controls; physical GPU/SSD qualification open. |
| C28-R5 | PARTIAL | Explicit FP32 vs q8a mode; existing calibration and clear unsupported modes; diverse precision policy open. |
| C28-R6 | PARTIAL | Versioned native feature-flags exposes 79 unified, sampler and explicit experimental controls, shared typed bounds and runtime state for successful ordinary generation, input/output receipt. Real Tiny default/explicit requested vs active context/arithmetic, five refusals and actual greedy stochastic-inactive state. Legacy probes still mixed route-specific reporting, no complete active state. |
| C29-R1 | ACCEPTED | Native named persistent scoped profiles bind exact model digest, observed CPU hardware class/affinity and usage, CAS create/bind/list/edit/clone/remove/import/export, unique exact selection and actual effective source precedence. Actual Tiny raw/text with two one-CPU affinities, no ambiguity/identity fallback; sealed backup and older unbound settings remain compatible. Linux observed CPU scope; wider OS/device qualification separate. |
| C29-R2 | ACCEPTED | Native immutable CPU embedding calibration certificate binds verified model SHA, exact executable SHA/pinned toolchain, observed hardware class digest and CPU-only driver state, workload metrics and numeric parity; actual same-identity check, different same-count CPU affinity, changed digest and overwrite refused, no automatic application. GPU calibration remains separate C11. |
| C29-R3 | PARTIAL | Existing bounded calibration choices; no full persistent tune/apply rollback. |
| C29-R4 | ACCEPTED | Actual immutable named profile revisions, exact rollback and sealed backup/restore; bound profile export and runtime override not persisted. Explicit missing-scope defaults only under declared defaults policy; wrong model/SHA/hardware, ambiguity, invalid or corrupted registry, admission failure refuse, never silent fallback. Actual exact Tiny output and two affinity classes, stale/tamper and damaged seal refusal. |
| C29-R5 | OPEN | No sufficient evidence recorded; retain exact requirements in REQUIREMENTS.md. |
| C29-R6 | ACCEPTED | Native named-profile explicit approval + digest-bound share/check/run against exact model, binary, observed CPU class and explicit settings; no alias, paths, raw host identifiers or prompts. Actual Tiny copied snapshot exact output and seven refusals including stale revision, distinct same-count CPU, model/binary mismatch and overrides. Integrity, not signature or live revocation; Linux CPU scoped. |
| C30-R1 | PARTIAL | Versioned narrow C ABI plus capability/format/model catalogs; complete model/backend/operator ABI contract absent. |
| C30-R2 | PARTIAL | existing graph/scheduler/ownership modules; generalized cross-platform plugin architecture incomplete. |
| C30-R3 | ACCEPTED | Four deterministic extension templates (family, codec, backend, client) with generated manifests, reference fixtures and explicit acceptance contract, standalone native BLOOD check/test/build/execute for three, actual independent Python client unit, validators reject tampering/symlinks/forged support. Synthetic scaffolds not architecture/GPU qualification. |
| C30-R4 | ACCEPTED | Documented explicit upgrade/deprecation and state-format lifecycle, exact immutable archives/source manifest, actual old-to-new installed native Tiny/model/profile/catalog migration, sealed old rollback, official dense old checkpoint both versions exact tokens and prior state unchanged, incompatible future state refuses without lock mutation. Old/new installed SDK and final candidate shared C ABI with old 40-threaded/trap consumer green. No public release or cross-OS blanket compatibility inferred. |
| C30-R5 | ACCEPTED | Automated deterministic dependency/notice checksum lock, rejects unknown action/artifact/runtime pins, immutable BLOOD compiler/direct CI artifact digests, optional SDK build-only packages, no mandatory accelerator runtime; actual lock/mutation tests and offline CI check. OS-transitive SBOM separately unqualified. |
| C30-R6 | ACCEPTED | Public compatibility issue template gives exact unsupported-combination vocabulary, evidence tier, commit/model/target/flags and redacted disposable reproduction; development/security guidance and closed-contribution policy retained. |
