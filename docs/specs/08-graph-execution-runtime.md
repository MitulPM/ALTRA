# S08 — Graph execution runtime

**Status:** planned, not implemented. Canonical authority: [PLAN.md v8](../PLAN.md), sections 3–6, G1–G3. The names used here are language-neutral design contracts.

## 1. Goal and non-goals

Execute the model-defined operator dependency graph correctly and predictably with bounded memory, minimal unnecessary dispatch/synchronization, and transactional token/state ownership. Support a simple CPU-only reference from the beginning and one qualified GPU path when available; the same executor later accepts fixed or adaptive heterogeneous plans. Optimize useful work on the critical path, not count of fused operators.

Initially handle one model family, one sequence and one local CLI request; no throughput server, distributed collectives, generic ML graph language, arbitrary model/plugin execution, or automatic approximation. Do not force graph capture or persistent megakernels onto dynamic routed-expert dependencies.

## 2. Dependencies and ownership

- S03 immutable validated model tensors; S04 adapter/tokenization, operator graph, model-specific numerical and state contract; S05 memory budgets, leases and buffer reuse; S06 scalar/CPU kernels, S07 qualified GPU kernels and copy/compute fence API.
- S01/S02 provide metrics and measured profiles. Initial CPU execution must not await GPU qualification; GPU graph extension follows S07. S09/S10 supply legal `ExecutionPlan` variants; S11/S12 provide residency/prefetch hints, S13 chunk policy, S14 context-state storage, S15 transactional verify/reject behavior, S17 packaging and recovery qualification. Do not give later planners authority to change semantics.

## 3. Technical design

### 3.1 Compile a bounded model DAG

Model adapter supplies an ordered DAG by operation, input/output tensor and state descriptors, dependencies and legal backend kernels. The graph is trusted only after structural validation: supported operators, exact shapes and formats, no missing producer, overflow-checked byte sizing, acyclicity within each forward step, and explicit recurrence edges to committed state. Router output creates data-dependent work lists at runtime; compile a bounded expansion template validated against expert count/top-k and shape contracts. Preserve native routing and reductions; no fixed list of presumed experts.

Represent execution as `ExecutionPlan` containing ModelIdentity, config/numerical policy, phase and context shape, plan/kernel IDs, graph nodes, device/stream target, memory/transfer requirements, dependency edges and safe commit boundaries. Baseline plan is linear/serial CPU with no speculative operations. Later plans may exploit independent branches but only across verified dependency edges. Compile reusable shape-aware metadata once, invalidate on model, backend, format, context policy or kernel version change; avoid recompiling for each token when legal.

### 3.2 Leases, liveness and scheduling

For each node declare read/write sets, required scratch, output shape and lifetime. Calculate live intervals conservatively; allocate reusable aligned arenas with S05, use generation-tagged `MemoryLease` references and retain read leases until all completion fences signal. In-place aliasing requires operator-proven legality and no unfinished reader. Immutable model weights never become writable scratch. Charge packing, staging and workspace to the correct physical pool. Validate the plan against current `BudgetSnapshot`; allocate or reserve mandatory state before launching; refuse impossible context instead of swapping to death.

A ready queue holds only operations whose dependencies are met; dispatch via qualified `KernelKey`. Use CPU ordering and device/stream event waits rather than host-wide barriers where backend supports it. Start independent branches early if legal, retain fence references until their consumers finish. Device results are transferred only if required for a consumer or final output. A bounded queue and strict ownership prevent unbounded pending work. Capture eligible contiguous stable GPU sections after validation; dynamic expert routing, buffer relocation and changing context may require ordinary launches or versioned recapture. Compare capture overhead against launch savings.

### 3.3 Transaction and state boundaries

`StepTransaction` owns all writes for one forward step (or later speculative segment): starting committed position/state version, planned writes, temporary leases, pending fences, output/logit validity and result status. The original state remains committed until all mandatory nodes finish and validation passes. Sampling/streaming only releases committed tokens under S04; no result is published from incomplete compute. S14 supplies native KV/recurrent-state checkpoint/replay policy; baseline simple state snapshots can be used only when memory fits. S15 later extends the same transaction for candidate verification; rejected drafts never leak intermediate KV/recurrent state or invalid RNG advancement.

Commit at an explicit safe boundary atomically advances appropriate state, position and accepted output sequence. Cancel/reject drains authorized writes, restores or discards tentative state, releases scratch, and returns failure/committed state identity. Partial failure never silently advances the token or retries after emission. CPU fallback may execute from the last valid checkpoint only after resource admission and numerical compatibility.

### 3.4 Fusion and traceability

Start with unfused graph. Compare validated local operator fusion such as norm/projection or activation/down-projection and graph replay with the original step at identical precision. Check liveness, register/scratch traffic, kernel shape constraints and numerical order; reject chains that save launches but cost more latency or degrade quality. `TraceRecord` contains plan/node/operator/backend, dependency start/finish, queue wait, copy bytes, scratch and phase, plus error/fallback/commit state; use monotonic time and explicitly handle device clock correlation. Keep bounded counters and sampling, no private prompt content by default.

## 4. Implementation sequence

1. Validate adapter DAG and implement serial CPU reference with baseline lease/state discipline; complete genuine generation and cancellation with S04/S06 before GPU dependency.
2. Add liveness/arena reuse and registry dispatch; build deterministic graph and numerical fixtures.
3. Integrate actual qualified GPU backend, copy dependencies and explicit fence ordering; verify ordinary launches and device-local intermediates.
4. Enable bounded ready queues and independent branches; compare capture/fusion to baseline only once exact graph behavior is proven.
5. Publish versioned execution, transaction and trace contracts for S09–S15.

## 5. Failure and recovery

Malformed or incompatible graph/plan, missing kernel, stale model or state ID, or resource refusal must stop before launch. If a node fails, stop admitting dependent work and revoke tentative state; drain/fence in-flight operations before freeing leases. On device loss, mark device ownership invalid and release only using supported teardown; allow readmission on CPU at valid committed state where possible, otherwise explicit request failure. Cancellation deadlines are observable, not fabricated; never reuse a buffer whose completion is unknown. Trace overflow drops diagnostics with count, not compute correctness.

## 6. Metrics and ablations

Compare serial reference, device-resident normal launches, bounded event-driven execution, arena reuse vs fresh allocations, capture vs ordinary dispatch, and each fusion on/off. Measure graph compile/recapture cost, launch count/time, barrier wait, bytes copied, peak live bytes, allocator calls, p50/p95 step latency, TTFT, sustained throughput, and trace overhead. Evaluate on separate calibration/evaluation prompts with matched model and numeric baseline; report correctness, not just performance.

## 7. Acceptance checklist

- [ ] S08-AC01 — Validated graph rejects malformed edges, unsupported shape/kernel and model/state mismatches; CPU-only serial path produces genuine correct model output.
- [ ] S08-AC02 — Leases, shape/liveness and alias checks prevent stale or in-flight memory reuse; live workspace fits an admitted budget.
- [ ] S08-AC03 — Real qualified GPU path honors copy/compute dependencies and fences; numerical/greedy output meets S04 baseline.
- [ ] S08-AC04 — Transactions handle failure, cancellation, context and state boundaries with no partial commit, stale output or leak; retry/fallback uses only valid state.
- [ ] S08-AC05 — Optional capture/fusion can be disabled and produces parity and repeatable whole-token benefits or is rejected.
- [ ] S08-AC06 — Versioned trace reconstructs critical-path stalls, node placement and memory without exposing private prompts; bounded profiling overhead measured.

## 8. Evidence and open decisions

Save graph fixture, node/lease/fence traces, deterministic parity and failure replay, plan profiles and fusion/capture ablations. Exact graph representation, arena layout and capture backend depend on actual model and hardware; no premature global graph compiler. References: [Llaminar](https://github.com/Llaminar/llaminar), [Pithos](https://github.com/benmaster82/Pithos), [llama.cpp](https://github.com/ggml-org/llama.cpp). Review licenses before reuse.
