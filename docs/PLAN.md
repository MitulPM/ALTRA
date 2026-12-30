# Laptop inference engine — canonical plan v8
**Status:** planning complete for the first experimental implementation. Code remains paused pending explicit authorization. This file supersedes earlier drafts; revise it based on measured results.

**Objective:** maximize sustained, quality-preserving local inference on ordinary laptops. CPU, GPU, RAM, VRAM and SSD form one coordinated system. Optimize measured bottlenecks, not feature count. The aim is to challenge the strongest specialized engines, not merely beat a scalar baseline.

**Initial scope:** Linux x86-64 (including CachyOS), one local sequence, one qualified GPU backend, one model family first. CPU+dGPU is the first intended heterogeneous path; UMA/iGPU gets its own qualification. Laptop hardware specifications and actual GPU access are not yet established. Do not presume they match the cloud host.

## 1. Critical-path execution planner
- Discover topology, shared vs discrete memory, available ISA, actual bandwidth, clocks, thermal/power state and memory pressure.
- Calibrate quantized kernel latency by tensor shape, active experts, token count and backend. Measure CPU, GPU, transfer and SSD independently **and concurrently**. Store versioned hardware/model profiles.
- Compile a small set of legal execution schedules: CPU-only, GPU-resident, transfer-and-execute, hybrid CPU/GPU experts, group/layer offload, and UMA direct access where supported.
- Predict each schedule's completion time from the actual dependency graph, not GPU utilization. For a hybrid layer, estimate dispatch + max(CPU branch, GPU/transfer branch on critical path) + merge, including measured contention, transfer setup and cache state.
- Select the cheapest feasible schedule. During decoding, use bounded candidate evaluation / lookup rather than expensive per-token global search; start CPU work early when beneficial. Retain exact native routing and reductions.
- Three time scales: hardware calibration at setup; resource and context admission per request; cheap per-layer decisions plus rolling feedback. Use hysteresis, exploration only within bounded budgets, and safe fallback on uncertain predictions, pressure, device loss or throttling.
- Seek 10× less avoidable waiting, not a promised 10× end-to-end speedup. Profile actual stalls; a 10× total speedup requires eliminating nearly all existing runtime.

Sources: [Fiddler](https://proceedings.iclr.cc/paper_files/paper/2025/file/8cd1ce03ea58b3d7dfd809e4d42f08ea-Paper-Conference.pdf), [FreeToken](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [HeteroMoE](https://arxiv.org/abs/2611.40668).

## 2. Pressure-aware, cost-weighted memory hierarchy
A cache hit is worthless if it saves no time. Optimize **critical-path milliseconds avoided per byte**, not raw hit rate.

- Keep immutable model weights memory-mapped as the source of truth. Explicitly account for physical RAM, VRAM, pinned memory, page cache, KV, scratch, iGPU shared allocations and OS headroom; never double-count UMA.
- Preallocate aligned arenas and bounded transfer queues; maintain only useful transformed copies. Stable ownership, generation counters and transfer fences protect in-flight data. No speculative eviction of data used by active kernels.
- Maintain a small protected hot set plus a probationary cache. Rank promotions/evictions by predicted reuse × incremental critical-path time saved ÷ bytes, less migration/eviction cost. Include CPU fallback speed, probability of contention, upcoming context and expert layer. Compare global, per-layer and hybrid pools; choose measured winner.
- Use prefill and decode as separate workloads. Learn recent routing patterns from actual runs; start with simple frequency/recency, then test adjacent-layer predictions. Never alter the model's routed experts to improve hit rate. Admit speculative transfers only into spare bandwidth before deadline; cancel or deprioritize late predictions.
- Budget VRAM across expert slots, KV pages and scratch by marginal latency benefits. Reserve mandatory working state; grow/contract at safe execution boundaries, and preserve prefix state unless its eviction is explicitly necessary. Prefer graceful context refusal / release over swap storms or OS pressure.
- SSD backing is capacity assistance, not a fast tier: use demand paging by default, aligned asynchronous reads/read-ahead only with measured benefit. Avoid redundant pinned copies or frequent SSD churn.
- Trace replay test: compare LRU, frequency, protected hot set, cost-weighted policy and an offline future-aware oracle (upper bound, not production algorithm) on held-out prompts. Measure wasted prefetch bytes, stalls hidden, p95 latency, peak memory and migration cost. Reject optimizations that improve hit rate but not actual latency.

Sources: [Keyhole architecture](https://github.com/iTroy0/Keyhole/blob/main/docs/architecture.md), [FreeToken caching investigation](https://github.com/FlashML-org/FreeToken/issues/174), [Fate](https://arxiv.org/abs/2502.12224), [APEX](https://arxiv.org/abs/2608.11688).

## 3. Shape-specialized compute — bandwidth first, FLOPs second
Do not write a generic matmul engine and hope it wins. Distinguish memory-bound single-token decode, compute-bound prefill, and irregular MoE groups.

- Measure achievable memory bandwidth and arithmetic throughput for actual packed weights. Rank operators by total contribution to latency, not isolated microbenchmark speed.
- Maintain a reference scalar path and a small selectable set of quant kernels keyed by shape, storage format, ISA, GPU architecture and activation batch size. Start with GGUF Q4_K/Q8 and proven fused dequant-dot; test lookup-table mixed-precision kernels on CPU only for compatible formats and measured gains (T-MAC), tensor-core tile kernels on suitable GPUs (MARLIN-style).
- Decode: stream compressed weights directly into registers, unpack/dequantize within the dot-product loop, minimize activation traffic, aligned vector loads, cache-friendly row blocks, persistent worker threads with physical-core and memory-bandwidth-aware counts. Avoid allocating dequantized full-size weights.
- Prefill: switch at measured crossover to tiled GEMM, reuse weight tiles across tokens, shared-memory/register tiling and asynchronous staging; group routed tokens by expert to reuse weights. Avoid padding into enormous dense batches.
- Fuse only profitable operator chains: norm → projection, activation → down projection, residual epilogues, router/top-k where numerically compatible. Measure register pressure, occupancy, spills, and local/scratch traffic; compare ordinary fused launches, captured graphs and resident per-layer megakernels, not a blanket megakernel decision.
- Choose packed layout once per model/device where useful; bounded conversion cache keyed by model hash and kernel version. No extra permanent packed copy unless amortized startup and memory costs justify it.
- Verify subnormal/extreme values, tails, quant scales, accumulator range, output logits, model perplexity and task quality. Quantization format is fixed for speed comparisons; changed precision gets its own quality/performance frontier.
- Gate with achieved GB/s vs sustainable measured bandwidth, effective operations/s, p95 kernel and whole-token latency. The target is to approach real hardware limits, not chase advertised peak FLOPs.

Sources: [Pithos](https://github.com/benmaster82/Pithos), [T-MAC](https://github.com/microsoft/T-MAC), [MARLIN](https://arxiv.org/abs/2408.11743), [Llaminar](https://github.com/Llaminar/llaminar).

## 4. Prefill and context: do work only once
- Measure time-to-first-token on cold prompts, warm prefixes, tool-return appends and long contexts separately. Choose prefill chunk size by measured kernel crossover, workspace and pressure budget, not a fixed 512-token convention.
- Group tokens by the model's actual routed experts. Overlap full-layer/expert loading and useful computation using bounded staging buffers if measured bandwidth allows; compare single versus double buffers. Revert to smaller chunks when needed.
- Use architecture-native attention (FlashAttention-style fused attention where supported, sliding-window, MLA or recurrent state only when the model defines it); do not substitute an approximate architecture.
- Page KV storage, exact prefix-cache keys: model/checkpoint and tokenizer/template, exact token prefix and positions, context configuration, adapter and numerical mode. Reuse only verified compatible state; isolate sessions, bound memory, invalidate on change. Recurrent-state checkpoints need correct restore/replay rather than arbitrary truncation.
- Cold KV pages can move to host if exact retrieval beats recomputation / device residency trade-off, but full attention may make repeated transfers prohibitive. Use measured page access frequency; reserve SSD for explicit cold persistence, not per-token attention.
- Start with native precision KV. Evaluate Q8/Q4 and later asymmetric lower-bit schemes as distinct quality-qualified policies, not invisible defaults. Compare effective token capacity, bandwidth, retrieval accuracy, task quality and runtime; preserve recent state at appropriate precision if the scheme warrants it.
- Prompt-prefix and expert cache compete for memory: allocate by expected time saved per byte from real usage traces. A related conversation should not need to prefill all prior turns again.
- Acceptance: exact cache-on/off greedy equivalence where numerics permit, tolerance/logit checks, prefix mismatch, state rollback, restart if persistence enabled, pressure, long-context retrieval and timing on 512/2K/8K/long feasible contexts. Reject cache optimizations that steal more capacity than time saved.

Sources: [llama.cpp OpenCL performance guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md), [KIVI](https://arxiv.org/abs/2402.02750), [llama.cpp MoE cache](https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md).

## 5. Speculation: maximize accepted tokens per measured cost
- Begin with no speculation; add exact n-gram/prompt lookup for repeated code, documents and tool contexts. Next evaluate model-native MTP. Use a separate draft network or DFlash/EAGLE-family support only if compatible and the additional memory and runtime are justified.
- At each safe decision window estimate T(draft + verification + rejection recovery + memory/transfer penalties) divided by expected **committed output tokens**, including the valid extra target token only when emitted. Search a small range of depths including zero, and use the cheapest feasible choice.
- Maintain rolling acceptance by position and workload, plus actual verification kernel timings and unique routed-expert union per layer. A high-confidence draft activating many new cold experts may lose to a shorter draft. Prefer cost-aware proposal selection without changing target verification ([EcoSpec](https://arxiv.org/abs/2607.12696)).
- Choose draft placement using the same scheduler and memory manager. Do not let drafting evict the target's hot expert cache unnecessarily or saturate its CPU/PCIe lane. Provide bounded speculative KV/scratch reservations.
- Verify all committed tokens under the target model. Greedy must match the reference when numerical behavior matches; stochastic mode requires the correct distribution-preserving acceptance and residual sampling algorithm, not greedy acceptance masquerading as sampling. Roll back rejected token positions, recurrent/KV state, RNG state as required by the verified algorithm and pending transfers. Do not drop target experts.
- Auto-disable on low acceptance, expensive expert scattering, memory pressure or poor measured speed; re-evaluate conservatively rather than oscillating. Fixed-depth and disabled baselines must remain selectable.
- Measure exact generation / output distribution, accepted tokens per verification, latency per committed token, extra weight traffic, wasted speculative work, p95 inter-token gap, and energy/token across dialogue, coding/repetitive edit and reasoning. Synthetic acceptance runs can diagnose overhead but cannot count as valid output.

Sources: [llama.cpp speculative modes](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md), [EcoSpec](https://arxiv.org/abs/2607.12696).

## 6. Runtime: sustained laptop performance and a small engineering surface
**Control plane**: BLOOD for native orchestration and CPU kernels if its compiler, memory ownership, threading/SIMD, FFI, profiler and distribution qualify. Pin and verify the toolchain. Reuse licensed, proven GPU interfaces/kernels if needed; isolate unsafe FFI behind narrow checked bindings. Do not design a compiler, GPU API, quantization format or full UI as part of the first engine.

**Bounded architecture**
- Model adapter: validated GGUF metadata, tensor bounds and layouts, tokenizer/template, supported graph/state contract.
- Kernel registry: capability and shape predicates, numerical contract, scratch cost, measured dispatch profile.
- Memory manager: explicit ownership, byte budgets, placement leases, fences, state/version identity.
- Scheduler: finite legal candidates with latency, memory, thermal and energy estimates.
- Executor: run the dependency graph, commit verified tokens, restore/cancel correctly, release resources.
- Profiler: low-overhead counters and reproducible benchmark output; avoid logging private prompts/tokens by default.

Graph: GGUF → model adapter → planner ↔ memory/cache → CPU/GPU kernels → prefill/decode → verified tokens.

**Laptop-specific closed loop**
- Support an initial Linux CPU path and *one* actual GPU backend selected by available device and existing kernel quality; don't promise CUDA/Vulkan/HIP/Metal portability before qualification. On iGPUs treat memory bandwidth and capacity as shared; on dGPUs model separate VRAM and the actual PCIe link. Both may share thermal headroom with CPU.
- Read supported sensors at coarse intervals, not in the token hot path. Linux RAPL/AMDGPU hwmon/NVIDIA NVML where available; measure real clocks, power and runtime. Do not require root; do not change fan, voltage, hardware power limits or disable protection. When sensors are missing, use throughput and OS pressure signals; energy result is unavailable, not invented.
- Select a stable performance mode (default balanced; optional speed/energy modes). Reduce worker count, avoid wasteful drafts/prefetch or switch execution policy when thermal saturation makes cooperation slower. While plugged or on battery, compare sustained performance within user/OS power policy. Debounce transitions; never oscillate on single samples.
- Stop idle workers and release unused GPU resources where benefit exceeds restart cost. Backpressure interactive workload under pressure, gracefully refuse an impossible request, bound queues. Cancellation restores committed state or explicitly discards it; allocation/device loss falls back only if correctness and resource admission allow.
- Initially CLI and benchmark harness only, one local interactive sequence, no agent UI, network service, distributed inference or plugin platform. Compatible local API follows a proven engine.

Prior isolated proof: BLOOD 0.0.28 compiled and passed five synthetic CPU kernel tests; F32 SIMD matvec was about 5.1× faster than the scalar prototype in one run. This is not LLM inference, GPU proof, or competitor performance. Cloud CPU lacks a usable GPU. Actual laptop qualification is mandatory.

Sources: [Pithos thermal observations](https://github.com/benmaster82/Pithos), [Linux powercap](https://docs.kernel.org/power/powercap/powercap.html), [AMDGPU sensors](https://docs.kernel.org/gpu/amdgpu/thermal.html), [NVML](https://docs.nvidia.com/deploy/nvml-api/latest/index.html).

## 7. Evidence-driven development gates

| Gate | Deliverable | Acceptance / decision |
|---|---|---|
| G0 — baseline | Pin compiler, runtime competitor commits, hardware/driver, model/checkpoint hashes and exact benchmark prompts. Select a small dense fixture and a supported small MoE model, tentatively LFM2.5-8B-A1B Q4_K_M if licenses/artifacts and actual hardware qualify. | Current optimized llama.cpp and Pithos where supported run on the same machine; establish baseline output, performance and memory. No GPU claims from cloud CPU. |
| G1 — correct engine | Validated GGUF/tokenizer/model adapter, scalar reference and optimized CPU path, one genuine end-to-end generation. | Reference logits/greedy token comparison, quantized kernel oracle, malformed model rejection, context limits, cancel/restart. Compare against optimized competitor, not just our scalar path. |
| G2 — GPU proof | Native kernel ABI and one GPU backend, resident execution and explicit copy/compute lanes. | Actual laptop device: transfer, kernel, end-to-end parity; memory accounting, unsupported backend/driver fallback. |
| G3 — core hybrid | Expert placement and static CPU/GPU hybrid baseline, then bounded critical-path controller. | Profile actual overlap, cache/transfer/CPU stalls and overhead. Compare CPU-only, GPU-only when fits, fixed hybrid, adaptive. Reject scheduler if no robust benefit. |
| G4 — memory optimization | Cost-weighted cache, trace replay and bounded prefetch. | Compare LRU/frequency/hybrid policies, oracle bound and actual workflow. Pressure and cancellation tests; no altered routing. |
| G5 — context and prefill | Measured chunking, grouped kernels, KV and exact prefix reuse. | Cold/warm speed, 512/2K/8K and longer feasible context; cache identity, long-context quality, no hidden loss of state. |
| G6 — verified speculate | Lookup/MTP and optional supported draft, measured adaptive depth. | Improve committed-token latency against no speculation and fixed depth; correctness and actual quality, no synthetic acceptance counted. |
| G7 — laptop qualification | Sustained engine profile and packaging. Add a larger MoE stress candidate (e.g. Qwen-series 30–35B class only if fits), then another hardware class. | Compare against applicable S-tier engine builds (PolyStrata/Strata/Keyhole/RustingStrata/etc. on their supported models). No claim on untested hardware or formats. |

**Benchmark design**
- Same actual machine, model file and quantization, tokenizer/template, prompt set and hash, context, output-token budget, sampling parameters, cache state and power configuration. Pin commits and configuration. Test equivalent settings first; allow each engine its best supported configuration in a separately labelled comparison. Report incompatibility/failure, never assign fabricated zero speed.
- Ordinary tasks: short chat, code completion/edit, repeated agent-like tool append, long summarization and reasoning, plus deterministic math/kernel fixtures. Separate calibration prompts from evaluation prompts.
- Short runs: at least five paired/interleaved repeats after warmup; report individual results, median and spread. Separate cold startup/model load from warm inference. Sustained runs: at least 10 minutes or until performance/temperature settles, identical power mode and cooling conditions; alternate order to reduce bias. Then test background RAM/CPU usage and recovery. No unsafe hardware control.
- Primary metric: sustained **valid output tokens/sec** at matched model/quality for decode, plus time-to-complete fixed tasks (including prefill). Report TTFT, prefill rate, p50/p95 token latency, peak RSS/PSS/VRAM/shared allocations, bytes transferred, CPU/GPU time, idle footprint, startup latency, resident disk size and energy per token where measurable. Distinguish sensor-reported subsystem energy from system energy; no double-count of APU package.
- Quality gate: same model and quantization; logits/tolerances and greedy agreement relative to baseline, distribution correctness for sampling, representative task scores and long-context behavior. Do not call a new quant/approximation an engine-only speedup.
- Every advanced technique has feature-off ablation. Keep only changes whose benefit survives repeated measurements and whose regressions are understood (use ~5% as a practical provisional improvement threshold, not a claim of statistical significance). Report both speedups and slowdowns by workload. Use the measured profile to choose the next bottleneck.

**What we borrow from S-tier**
- PolyStrata/Strata: multi-tier experts, cooperative CPU/GPU and adaptive placement; Keyhole: placement budgets and separate phase hot sets.
- Pithos: specialized lightweight kernels, direct hardware path and thermal awareness; RustingStrata: calibrated dispatch/ISA and UMA alternatives; Zwaan: resource admission and transactional fallback.
- FreeToken: simultaneous-bandwidth partition, bounded cache/prefill and multiple execution choices; Llaminar: graph-local fusion and arena reuse; Lucebox: agent prefix/state reuse and compatible speculation.
- ik_llama.cpp: packed quant paths; KTransformers: CPU expert kernels/dispatch; llama.cpp: portability, mature GGUF, reference testing and current competitive cache/speculation support.
- Borrow methods and license-compatible implementation only. Review each dependency and model license before integration/distribution, record attribution, don't assume similar licenses. Keep source and benchmark reproducible.

**Deliberately avoid:** fixed split ratios, GPU-at-all-costs, repeated or unnecessary full-weight copies, unbounded caching, destructive page pressure, heavy runtime dependencies, speculative losses, approximate routing as default, premature new formats/multi-backend/GUI, and cherry-picked comparisons.

## 8. Planning stops here
The remaining high-impact decisions are empirical: actual hardware topology, model fit, kernel crossover, CPU/GPU simultaneous bandwidth, transfer latency, expert locality, heat, cache allocation and draft efficiency. More paper designs cannot resolve these. After approval, execute G0–G1 first and update this plan with the measured results. Only implement optimizations that address a demonstrated bottleneck. Treat a 10× improvement as a discovery ambition, not a forecast or acceptance claim.
