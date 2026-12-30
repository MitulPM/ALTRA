# S12 — Predictive data movement

Status: proposed, v8; no implementation or qualification claimed.
Primary gate: G4.

## Goal and non-goals

Reduce avoidable stalls by bringing exact model weights to an eligible execution lane before their actual deadline, whenever the expected savings exceed the cost. Coordinate CPU work, SSD-backed reads, host staging, GPU copies and device compute under actual measured contention. Prediction only affects placement; neither routing nor quantization is modified.

Do not require predictive transfer for a correct baseline, assume SSD is a fast execution tier, page attention state to disk per token, pin unrestricted host RAM, or transfer from an unvalidated artifact. Do not promise zero stalls. Initial scope is one backend and one local request.

## Dependencies and interfaces

S02 HardwareProfile provides isolated and concurrent bandwidth, copy setup, storage latency, topology and uncertainty. S03 supplies immutable WeightRef/TensorDesc and model identity. S05 owns staging leases/physical budgets. S07/S08 define actual device queues, checked copy operations and graph events. S09 fixed hybrid supplies on-demand and CPU fallback paths. S11 owns promotion/eviction and ready-state lookup; S12 may only request publication through it. S10 may coordinate lanes; simple fixed-priority queue works without adaptation. S13/S15 may disclose prospective token groups, without manufacturing routes.

TransferRequest records ExpertKey or WeightRef, source/destination tier, validated byte range, lease generation, deadline estimate, class (mandatory or speculative), predicted probability/usefulness, measured cost estimate and cancellation token. TransferReceipt records actual bytes, start/end and dispatch times, error/cancellation, fence identity and stalled consumer duration. S05 decides whether destination and staging reservations are feasible. S08 consumes only a verified Ready lease or explicit permitted alternative.

## Technical design

### Establish the on-demand reference

Memory-map validated GGUF; measure normal page cache/demand paging first. A miss may select the exact CPU kernel if useful, or reserve destination memory and execute a required transfer. On discrete hardware, copy immutable weights via bounded reusable staging when direct transfer cannot use the mapping safely; on shared-memory hardware, compare eligible direct access to costly duplicates. Verify offset, extent, alignment, layout and generation before submission. Do not imply that memory mapped bytes are resident or pinned.

Required reads/copies have priority and reservations. Keep copy descriptors bounded; preallocate a small aligned pool for one transfer or a double buffer only if justified. Async completion passes a fence to S08/S11; wait on specific dependencies rather than device-wide barriers. Separate logical lanes from physical engines: a backend without independent queues cannot promise overlap.

### Deadline-based speculative admission

Start with simple phase-aware frequency/recency and measured past behavior; predict likely useful expert bundles or upcoming necessary layers. A predictor must never overwrite the actual model's router output. For each predicted transfer, derive conservative earliest completion from queue backlog, source readiness, concurrent bandwidth, setup latency, destination reservation and uncertainty. Deadline is the estimated time when a graph consumer needs the bytes. Admit only when:

- destination and staging leases fit a fresh BudgetSnapshot;
- expected completion plus uncertainty margin is before the deadline;
- priority traffic and CPU/GPU compute reserve remain protected, including transfers from other cache consumers;
- expected benefit is positive: P(reuse before expiry) × estimated avoidable critical-path wait − unhidden movement, packing, bandwidth opportunity cost and eviction impact;
- predicted benefit exceeds an empirically determined margin.

Use bounded pending count and bytes, coarse priorities and stable ordering; stop speculation when queues back up, thermal throughput drops or estimates become stale. Deduplicate in-flight requests by expert identity, layout and generation. Upgrade a speculative request to mandatory if the real router asks for its bytes. If a miss remains slower than the exact CPU branch, let the executor choose the legal alternative while preserving the correct merge; record any wasted movement.

Compare one-layer-ahead deterministic prefetch (where graph dependencies permit) to historical-frequency and recency prediction, then optional adjacent-layer predictors trained/calibrated on separate traces. No heavy online optimizer, no unbounded lookahead. Verify all benefits on held-out traces and actual workloads. Prefill and decode need distinct prediction horizons because token group reuse and deadlines differ.

### Storage policy

Use OS paging by default. Investigate aligned async reads/read-ahead only when observed page faults and SSD waits dominate. Distinguish mapping page cache occupancy from actual physical resident bytes; avoid duplicated oversized buffers. Read into validated ranges or safely bounded staging on compatible devices; no assumption of direct SSD→GPU transfer. Measure cold versus warmed file state, read amplification, fault counts, SSD throughput and system contention. Statically avoid per-token SSD KV traffic. Existing model files are the read-only authority; persistent transformed caches, if any, need an identity and bounded policy defined with S03/S05.

## Failure and recovery

Cancellation marks work obsolete, cancels pending descriptors where possible, and defers resource release for submitted work until completion or confirmed backend teardown. Late results can publish only if identity, generation, reservation and owner are still live; otherwise discard and release. Short reads, truncation, I/O errors or integrity mismatch are explicit errors, not partial expert loads. Staging exhaustion suppresses speculative work first; mandatory infeasibility routes to correct CPU if affordable or fails safely. Driver loss invalidates related fences/leases and invokes S17 recovery. Never use cancelled/freed memory as a destination. Record degraded mode with reason and preserve committed state.

## Experiment and acceptance

Hold model, actual route trace, phase, physical memory cap and hardware/power configuration constant. Compare demand-only, synchronous copy, one-stage async, double-buffer, priority-controlled predictions and feature-off. Report requested/useful/wasted bytes, deadline hit rate, actual transfer overlap, p95 queue wait and critical-path stall, throughput/TTFT, peak staging memory, energy per valid token when measurable, and pressure/thermal regressions. More bytes moved is not success. Use an offline future-aware replay estimate only as an upper-bound diagnostic; not a real runtime benchmark.

- [ ] S12-AC01: native route and numerical outputs unchanged with prediction on/off; required transfers complete before consumer reads.
- [ ] S12-AC02: no over-budget staging/cache, unchecked range, duplicate in-flight allocation or stale completion; generation/fence tests.
- [ ] S12-AC03: mandatory requests meet precedence rules during speculative backlog; starvation and cancellation tests.
- [ ] S12-AC04: inject short reads, I/O failures, deadline miss, allocation refusal and device loss; safely fallback or explicitly fail.
- [ ] S12-AC05: matched laptop cold/warm runs verify actual overlap and end-to-end benefit beyond measurement noise; cloud checks alone insufficient.
- [ ] S12-AC06: demand-only remains supported; choose prediction depth, buffer counts and direct/read-ahead strategy from measured outcomes.

Evidence: S01 manifests, queue/fence timelines, bounded accounting snapshots, replay and paired actual runs. Sources: [Fate](https://arxiv.org/abs/2502.12224), [APEX](https://arxiv.org/abs/2608.11688), [FreeToken](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [llama.cpp MoE cache](https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md).
