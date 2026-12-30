# S09 — Hybrid CPU/GPU execution

**Status:** planned, not implemented. Canonical authority: [PLAN.md v8](../PLAN.md), sections 1–4 and G3. Conceptual design only; actual runtime API and laptop device are unqualified.

## 1. Goal and non-goals

Establish a correct, measured static hybrid baseline on a real laptop: the CPU and one GPU cooperate on the same sequence, concurrently executing eligible work rather than simply splitting a fixed fraction of model layers. Make it possible to evaluate whether a CPU-computed cold expert is faster than retrieving its weight into VRAM. Demonstrate actual critical-path overlap and transparent fallback, independent of adaptive caching or a future planner.

First use the chosen model's native mixture-of-experts graph if the candidate qualifies. Dense models may use coarse legal layer partitioning or CPU-only/device-resident execution; a dense FFN must not be approximated as an MoE. Do not alter routed expert IDs/weights, omit work, add multi-GPU/distributed inference, promise a single fixed CPU/GPU percentage, or assume both processors should be busy for every token.

## 2. Dependencies and ownership

- S01 and S02 provide matched comparison and simultaneous resource measurements; S03/S04 identify weights, graph and native routing/reduction behavior. S05 owns placement leases, byte budgets and staging. S06/S07 provide compatible CPU/GPU kernels and explicit asynchronous fence/status contracts; S08 runs the dependency graph and commits tokens/state.
- S09 owns the legal schedule templates and fixed policy that exercise their correctness and measured overlap. S10 later chooses among schedules; S11 swaps/adapts cache placements, S12 predicts future movement, S13 groups larger prefill work, S14 handles context pressure, S15 adds speculative groups, and S16 provides closed-loop thermal policy. None is a prerequisite for fixed hybrid execution. If real GPU access is absent, implementation qualification is held rather than simulated.

## 3. Technical design

### 3.1 Legal execution templates and stable placement

Expose fixed `ExecutionPlan` variants for CPU-only, all-resident GPU where fit, layer/group offload with bounded transfers, and MoE hybrid. UMA direct-access is a candidate only where hardware and S05 budgets qualify. Each template records the model and numerical policy, graph/positions, tensor and operator eligibility, weights/inputs/output destinations, expected scratch, transfer sequence and required fences. Admission must check model fit including context, not just sum parameter size. CPU/GPU operator numerics must independently pass S04; reject ambiguous mixed precision.

Choose a fixed legal residency set for the first hybrid implementation, using measured calibration or deterministic test fixtures. Use S05 leases with model/tensor/layout identity. Immutable host-mapped GGUF remains the source of truth; don't copy every weight into redundant memory pools. Reserve non-evictable active buffers and minimal mandatory dense/shared state, current activation, CPU/GPU output, staging and context. Do not assume all layers are resident if VRAM is insufficient. Phase-specific placement remains an experiment for S11.

### 3.2 Native MoE work partition

At a routed layer, complete the native router and top-k selection using the adapter's exact routes, scores and tie behavior. Build a stable compact work list (`token position`, `expert ID`, `routing weight`, `input reference`, `output slot`) for every required expert computation. Group equal experts only if the model operation permits shared weight reuse; preserve a mapping back to original token/expert order. The executor may choose device for an expert, not change whether it is executed.

The initial static policy assigns resident qualified expert weights to GPU and eligible nonresident experts to CPU; for a tested explicit variant, transfer a missing expert for GPU computation if budget and placement permits. Shared/dense branches, attention and norm follow the model DAG and legal device placement. If router runs on GPU and CPU needs route info or activations, copy only necessary data and respect its producer fence. If CPU route or downstream merge is on GPU, model the output/control transfer too. All branches consume the same model-defined input activation, never stale copies.

Submit eligible independent CPU work early to bounded persistent workers; submit GPU-resident work and required bounded copies/compute using events. No artificial global synchronization between independent branches; wait at the real merge edge. Branch work does not overrun staging slots or overwrite outputs. Record actual start/finish and waits. Every route is executed exactly once per committed step; attempt IDs prevent late completions or retries from contributing twice. Merge expert outputs with original routing weights, model-defined shared/residual terms and deterministic ordering where required. No load-balancing change may alter the model's graph.

### 3.3 Critical-path evidence and static controls

Measure a routed layer as a DAG, including route dispatch, shared ops, host↔device activation/result transfers, GPU weight gather and CPU expert compute, overlap and merge. An idealized cost illustration is dispatch + max(CPU branch, GPU/copy branch) + merge only when independence/overlap actually holds; serial route/transfer dependencies and shared bandwidth contention must be added. Record simultaneous bandwidth/memory pressure; a GPU copy can slow CPU weight streaming and CPU workers can delay GPU submit. Expose branch timers, actual completed routes, resident/missing bytes, transfer setup and fence wait by layer and phase. Strictly distinguish GPU-only fit, transfer-and-run and true overlapping hybrid.

Static variants use user/developer-selected admitted policy and deterministic placement; no adaptive routing, speculative prefetch or cache scoring yet. Baselines remain available after S10/S11 for controlled ablations and recovery helpers. Use a forced serial branch-order run as a diagnostic of overlap; retain reference numerics.

## 4. Implementation sequence

1. Run CPU-only and eligible GPU-only model paths and verify route/reduction/state oracle. Validate one real laptop GPU and concurrent CPU/copy/GPU measurements.
2. Integrate one coarse offload/transfer path via checked memory leases; prove legal placement and matching results with timers.
3. Implement exact expert work list, deterministic static partition, independent CPU/GPU dispatch and merge for chosen MoE model; test single-active, mixed and all-cold route fixtures.
4. Run paired fixed policies across prompt and decode shapes, memory fit and pressure; compare serial vs concurrent. Record the best qualified fixed choice for S10, keeping CPU-only fallback.
5. Publish schedule templates and trace contract; proceed only if correct and measured, documenting where overlap is neutral or worse.

## 5. Failure and recovery

A plan with missing op, expert weight, invalid state or insufficient budgets is rejected before submission or safely readmitted at a step boundary. When transfer/kernel fails, stop dependents, fence or invalidate leases, discard tentative `StepTransaction`, and retry CPU-only from valid committed state if admitted; otherwise fail explicitly. Device loss, cancellation, pressure and duplicate/late completion tests must never permit missing/duplicate expert contribution or a partly committed token. No forced cache eviction while a branch has unfinished reads. Treat model incompatibility and hardware unavailable separately from a slow result.

## 6. Metrics and ablations

Compare CPU-only, GPU-all-resident if fits, exact GPU transfer-and-run, fixed hybrid, hybrid forced serial, and later S10 adaptive. Report TTFT, decode p50/p95 and sustained valid tokens/sec, per-layer route counts and critical-path timeline, branch wait, CPU/GPU time, actual overlap, bidirectional transfer bytes, resident/scratch peak, pressure and energy when measured. Keep identical model/quantization, context, sampling and quality. Alternating short/sustained tests use S01 protocol; no claim where competitor cannot fit or device unavailable.

## 7. Acceptance checklist

- [ ] S09-AC01 — CPU-only and each qualified GPU/offload template pass current model reference; unsupported/over-budget placement refuses safely.
- [ ] S09-AC02 — Mixed-route fixtures and real outputs verify every required expert executes once, with exact routing and model-defined merge/reduction.
- [ ] S09-AC03 — Real laptop timeline demonstrates CPU/GPU work and transfer dependencies, measured overlap and contention; report any negative result rather than inventing speedup.
- [ ] S09-AC04 — Cancellation, device/transfer failure and pressure preserve committed state and fence/lease correctness; explicit fallback or failure.
- [ ] S09-AC05 — Fixed static policies and serial ablation remain selectable, versioned and measured under matched short/long workloads for S10.

## 8. Evidence and open decisions

Retain candidate model/hash, route oracle, placement manifest, execution timeline, actual GPU qualification, memory and paired benchmark records. First residency set, CPU worker count, transfer route threshold and whether hybrid helps cannot be decided until measured. Relevant methods: [Fiddler](https://proceedings.iclr.cc/paper_files/paper/2025/file/8cd1ce03ea58b3d7dfd809e4d42f08ea-Paper-Conference.pdf), [FreeToken decode](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [Strata](https://github.com/Niko1221/Strata), [Keyhole](https://github.com/iTroy0/Keyhole). Verify license and model compatibility before reuse.
