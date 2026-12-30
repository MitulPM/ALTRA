# S11 — Expert cache and memory placement

Status: proposed, v8; no implementation or qualification claimed.
Primary gate: G4. Baseline placement is needed in G3; advanced policies remain optional.

## Goal and non-goals

Reduce the time that native MoE execution waits for nonresident weights across CPU RAM and dedicated GPU VRAM, without changing selected experts, quantization, activation arithmetic contracts, or committed token semantics. Optimize critical-path time avoided per allocated byte, rather than cache hit percentage. Retain one immutable GGUF weight source and only useful transformed or device-resident copies.

Do not introduce approximate routing, a second unrestricted model copy, fine-grained prediction that requires a large auxiliary model, or a fixed CPU/GPU split. On UMA, treat physical memory and bandwidth as shared rather than pretending RAM and VRAM are separate.

## Dependencies and interfaces

- S03/S04: validated WeightRef and TensorDesc, ModelIdentity, architecture-native router and immutable source.
- S02: HardwareProfile with concurrent-lane bandwidth and transfer characteristics.
- S05: BudgetSnapshot, aligned arenas, checked MemoryLease allocation and fencing.
- S06–S09: device-specific kernels, executable graph and fixed hybrid reference path. Basic resident/static placement is sufficient before dynamic caching.
- S10: optional ExecutionPlan selection, accepts real cache residency and cost observations. S11 must work with a fixed scheduler too.
- S12 consumes admissible promotion requests; S14/S15 compete for spare cache memory via S05. Neither is a prerequisite for baseline S11.

Conceptual ExpertKey = (ModelIdentity, layer, expert identity, tensor bundle identity, packed format, KernelKey layout, device). CacheEntry records source, bytes by physical pool, current lease generation, state, access and phase histories, projected service cost, completion fence, eviction eligibility. The native router supplies an authoritative ExpertDemand containing layer, expert indices, weights and token groups. The cache cannot return replacement expert indices. Record hits only when a compatible ready lease is actually consumed; a pending upload is a miss/wait, not a ready hit.

## Technical design

1. Establish a fixed resident expert set, sufficient to qualify exact hybrid correctness and benchmark cold/hot paths. Keep model-wide mandatory tensors and active graph state outside the discretionary cache.
2. Implement one memory-bounded pool for optional device-resident expert entries, with LRU and frequency-only policies as controlled baselines. Use bundle-level placement initially unless architecture measurements justify independent tensor movement. Use identical immutable quantized weights for CPU fallback, GPU transfer, or cached GPU execution. Packed layout transforms must preserve the declared numerical contract and carry a versioned key.
3. Adopt probation/protected tiers. New entries enter probation; repeated benefits promote to protected; cap protection so changing workload cannot permanently freeze placement. Track statistics independently for prefill and decode and for each layer. Compare global pools, per-layer quotas and a hybrid policy; do not assume per-layer quotas improve latency.
4. For candidate entry i over a bounded horizon, estimate expected value in milliseconds:

   V(i) = expected_reuses(i) × max(0, best_legal_uncached_critical_time(i) − resident_critical_time(i)) − promotion_cost(i) − eviction_disruption(i).

   Rank by V(i) / physical_bytes(i); do not promote negative-value entries. Uncached time is the minimum *feasible* alternative, such as CPU compute concurrent with GPU work or transfer-and-execute, with current contention and graph merge dependencies. Promotion cost accounts for unhidden transfer/setup/packing, not merely nominal PCIe throughput. Avoid double-counting overlap; update estimates from S08/S10 traces at stable boundaries. For replacement compare the candidate's value with the combined value of eligible evictees plus migration cost, require a hysteresis margin, and use deterministic ties. The estimate is heuristic; offline replay validates whether it helps.
5. Use state transitions Absent → Reserved → Loading → Ready → Retiring → Absent; failed/cancelled loads cannot become Ready. In-flight graph operations take read leases and release only after verified device completion; promotion deduplicates by compatible key. Eviction retires only unpinned entries with no pending writer/reader fences. A monotonically advancing generation prevents stale completions from publishing to a reused slot. Immutable source remains available.
6. Resource admission: S05 reserves mandatory state first, including context growth, scratch and staging. S11 requests discretionary physical bytes; revocation shrinks only at safe boundaries, prioritizing low-value unpinned entries. Inflight pressure backpressures new admissions. KV pages and prefix reuse share marginal-benefit accounting, not unconditional eviction priority; refuse infeasible context rather than overcommitting or swapping.
7. Export compact TraceRecord counters (phase, layer, hashed internal expert IDs if needed, state, byte count, predicted versus actual cost, stall/overlap, promotion/eviction outcome). Do not log prompt text or token contents by default. Replay traces from distinct held-out requests against identical byte caps and workload phases.

## Failure and recovery

Cache identity mismatch invalidates the entry; use immutable reference weights and a legal fallback. Allocation refusal leaves existing state untouched. Device loss invalidates device leases; S17 decides whether state and memory permit a verified fallback/replay. Do not reassign a fence-owned slot before backend completion or confirmed context teardown. Cancellation discards incomplete publications, fences active work, and leaves committed sequence state unchanged. On corrupted transforms, reject the packed entry and revalidate source; do not silently change model. Memory pressure may force evictions or admission refusal but never hidden context truncation.

## Experiment and acceptance

Fixed cache-off, LRU, frequency, probation/protected, value-weighted, and offline future-aware replay oracle must use identical eligible tensors, byte accounting and route traces. Oracle is a nondeployable comparison, not latency proof. Use S01 manifest and paired tests; measure expert hit count, critical-path cache wait, CPU fallback time, transfers and waste, peak physical RAM/VRAM, p50/p95 token time, sustained valid tokens/sec. Include shifting workloads, near-capacity budgets and thermal conditions. Adopt adaptive policy only if improvement survives repeated real runs (approximately 5% provisional threshold where applicable) with understood regressions.

- [ ] S11-AC01: cache hits/misses and evictions preserve routed expert IDs/weights and reference output contract in cold/hot tests.
- [ ] S11-AC02: no duplicate or unaccounted physical allocation, stale identity, or eviction while a lease or fence is active.
- [ ] S11-AC03: bounded cache shrinks safely under synthetic pressure; infeasible requests return an explicit outcome.
- [ ] S11-AC04: capacity-matched replay compares all baseline policies and oracle, with policy/trace provenance and no evaluation-data fitting.
- [ ] S11-AC05: real supported laptop execution compares end-to-end latency and memory under identical quality; no GPU qualification from cloud CPU.
- [ ] S11-AC06: policy remains selectable/off and fallback behavior is covered after cancelled load, generation rollover and failed migration.

Evidence: replay traces, manifest, per-pool accounting, correctness logs, paired latency reports. Decide tier sizes, horizon and admission margin empirically; baseline remains if gains absent.

Prior art: [Keyhole](https://github.com/iTroy0/Keyhole/blob/main/docs/architecture.md), [FreeToken cache investigation](https://github.com/FlashML-org/FreeToken/issues/174), [llama.cpp MoE cache](https://github.com/ggml-org/llama.cpp/blob/master/docs/moe-cache.md). Review licenses before borrowing implementation.
