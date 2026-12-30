# S10 — Adaptive execution planner

**Status:** planned, not implemented. Canonical authority: [PLAN.md v8](../PLAN.md), sections 1, 2, 6 and G3. Conceptual planner contract; no claims of an already implemented or superior strategy.

## 1. Goal and non-goals

Select the cheapest feasible execution schedule for each interaction phase and routed layer, under measured CPU/GPU/transfer contention, memory constraints and current conditions. Minimize valid-token critical-path latency and avoid slowdowns from rigid partitioning. The scheduler must not cost more than it saves and must preserve native model semantics. A qualified optimized fixed baseline remains the fallback and comparison.

Do not introduce a general-purpose compiler, ML-trained scheduler, per-token exhaustive combinatorial search or hidden expert approximation. No policy assumes GPU is intrinsically faster, always uses both processors, or promises 10× performance. More complex prediction, expert-cache and thermal control should be staged, not prerequisites.

## 2. Dependencies and ownership

- S01 controls evaluation and reproducibility; S02 supplies versioned `HardwareProfile` and measured independent/simultaneous compute, memory, transfer latency/throughput. S03/S04 define immutable model and legal graph/routes; S05 supplies current `BudgetSnapshot`, required reservations and leases; S06/S07 kernel registry and capability/cost entries; S08 executes plans and commits transactions.
- S09 delivers correctness-qualified legal templates and fixed hybrid results, including serial/overlap evidence. S10 owns candidate selection only. S11 supplies actual cache utility/placement policy, S12 predictive prefetch, S13 prefill chunk selection, S14 context state, S15 draft depth, S16 thermal telemetry/policy inputs, S17 recovery and distribution. Initially use static residency and current observable budgets; expose interfaces for later components without circular completion gates.

## 3. Technical design

### 3.1 Inputs and immutable constraints

A planning context includes `ModelIdentity`, phase (prefill/decode; verify later), actual token/group shape and context length, exact route work list once known, `HardwareProfile` version/validity, kernel availability and shape costs, live residency/memory generations, `BudgetSnapshot`, measured queue/transfer contention, policy mode and coarse power/thermal signal. Distinguish current observable free capacity from maximum advertised capacity. Treat unknown sensor/measurement as unavailable/uncertain, not zero latency or free bandwidth. Numerical policy and native routing are constraints, never optimization knobs.

`ExecutionPlan` contains stable plan ID, selected legal template and kernel IDs, explicit expert/device assignments and copy/merge dependencies, required reservations/fences, predicted duration and confidence, calibrated profile version and reason. Executor revalidates resources and generation-tagged leases before submission. The planner does not allocate/free, mutate state or change an in-flight plan; S05 and S08 commit/rollback at defined safe boundaries.

### 3.2 Candidate enumeration and feasibility

Enumerate a small finite set from S09: CPU-only; GPU resident when fit; bounded transfer-and-execute; static CPU/GPU hybrid; legal layer/group offload; UMA only after separate qualification. For a routed layer, derive candidate partitions from actual resident experts and measured cold compute/copy costs. Start with resident→GPU, nonresident→CPU, calibrated threshold subsets and the fixed previous best; cap alternatives rather than enumerating all 2^k partitions. Include baseline even when profile is stale. Filter every candidate by kernel/shape/numerical support, context and mandatory memory/scratch/staging, capacity across shared vs discrete pools, dependency feasibility and cancellation/recovery constraints. Reject if required reservations cannot be made. Do not select expert substitution or quantization changes to satisfy fit.

### 3.3 Cost function: dependency graph, not utilization

Represent each candidate's nodes and resource lanes with measured estimates by shape, phase, active expert count, backend, residency, worker count and transfer size. For each node, earliest start is the latest completed predecessor and lane availability; estimate finish with calibrated duration adjusted for measured simultaneous CPU/GPU/copy interference and enqueue cost. Sum/overlap only according to legal event chains; add transfer setup, actual quantized bytes and required activation/result copies, cache misses, merge and planner overhead. CPU work may begin early if input is ready. In a simplified independent hybrid case estimate dispatch + max(T_cpu lane, T_gpu/copy lane) + merge, not the sum of fully independent work; if branches share a bandwidth constraint, model the measured contention. Prefer actual concurrent measurements to static peak FLOPs.

Minimize predicted critical-path time subject to exactness and memory/headroom. Where energy sensors and policy support exist, use a bounded latency/energy objective with explicit mode and user/OS constraints (S16); missing energy is not fabricated. Use deterministic tie-break toward simpler/stable schedule. Penalize low-confidence estimates and switching/migration cost; compare against current/fixed validated plan. Store predicted vs observed trace for offline diagnosis.

### 3.4 Three time scales and safe feedback

- Setup: profile relevant microkernel shapes, actual link and simultaneous work; compile small candidate templates/lookup ranges, keyed to hardware/driver/compiler, model/format/kernel version, context/power profile and calibration schema. Reject corrupt/stale configurations; no broad background auto-tuning.
- Request admission: query current budgets, model/context fit, phase and supported lanes; choose baseline resources and reserve required state. When memory becomes constrained, reduce optional work or reject before swapping.
- Per-layer decode: cheap bounded scoring or table lookup with actual native route/cache state. Enforce an explicit bounded candidate count and measure planner time; if budget expires, choose the best fully validated candidate or fixed fallback. For initial planning, set a measured overhead target (provisionally below 1% median valid-step latency), revise only from profiling and do not trade correctness for this target.

Maintain rolling residual/latency estimates from completed traces by key, with minimum observations, robust smoothing and outlier/missing-value handling. Distinguish warmup, thermal saturation, pressure and independent phases. Apply hysteresis/dwell to avoid oscillating on adjacent layer/token noise; switch only when predicted benefit exceeds measured transition cost plus margin. If errors or low confidence rise, return to validated stable baseline; perform limited optional exploration only under explicit benchmark mode/bounded budgets, never during a fragile user request. Re-evaluate at phase/budget boundaries; optional cache, prefetch, draft and thermal policies expose bounded cost impacts from later specs, not independent competing decision loops.

## 4. Implementation sequence

1. Freeze legal fixed schedules, schema and metrics after S09; replay measured traces to implement/filter candidates and compare cost estimates without changing engine behavior.
2. Implement setup selection and request admission using current model/device profile; prove infeasible/stale inputs choose fallback or refuse.
3. Add bounded per-layer candidate scoring with actual route/residency and dependency cost; compare end-to-end against best qualified fixed policy.
4. Add rolling feedback and hysteresis; verify stable behavior under context growth, induced bounded pressure and thermal changes on real laptop. Later consume only qualified S11/S12/S15/S16 signals.

## 5. Failure and recovery

Missing/stale profile uses known legal fixed baseline with fresh admission; no profile extrapolation masquerading as evidence. No legal candidate means explicit refusal or S17 safe recovery. Changed budget, device loss or stale generation invalidates unsubmitted plan; do not move leases still in use. Cancel/fail transaction at S08 boundary and recover from committed state only. Corrupt traces or sensor loss disable corresponding adaptive input, not model execution. Never bypass OS/device protection.

## 6. Metrics, ablations and acceptance

Measure prediction error by phase/shape, p50/p95 planner overhead, plan switches, fallback reasons, actual deadline/stall and critical-path estimates, valid throughput/TTFT/tail latency, energy where possible, memory and quality. Compare CPU-only, GPU-only when legal, transfer-only, best static hybrid, setup-only selection, per-layer selection and feedback/hysteresis on/off; use calibration/evaluation prompt separation and S01 paired sustained protocol. Require repeatable useful improvement over best fixed baseline under relevant conditions (v8 provisional ~5% threshold); if not, keep static mode and document rejection.

- [ ] S10-AC01 — Finite candidate and feasibility tests reject unsupported kernels/routes/format, stale leases, over-budget plans and illegal topology; exact route never mutates.
- [ ] S10-AC02 — Cost reconstruction correctly models dependency serialization and measured concurrent interference; compare predicted/observed rather than assuming overlap.
- [ ] S10-AC03 — Bounded per-layer scoring, reproducible tie behavior and profile invalidation/fallback tested; overhead target measured on real host.
- [ ] S10-AC04 — Pressure, profile/sensor loss, cancellation and device failure preserve transaction state and refuse impossible requests safely; policy remains stable.
- [ ] S10-AC05 — Actual laptop matched ablations against strongest qualified fixed paths and reference quality determine whether adaptive is retained; no synthetic-only success claim.

## 7. Evidence and open decisions

Save profile schema and fixture, candidate decisions/rejection reasons, trace replay, calibration/evaluation separation, quality and paired integrated results. Actual cost crossover, topology, hysteresis and candidate cap await measurement; no planning speculation substitutes for these. References: [Fiddler](https://proceedings.iclr.cc/paper_files/paper/2025/file/8cd1ce03ea58b3d7dfd809e4d42f08ea-Paper-Conference.pdf), [FreeToken](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [Zwaan memory planning](https://github.com/zwaan-labs/zwaan-inference/blob/main/docs/architecture/memory-planning.md), [Keyhole](https://github.com/iTroy0/Keyhole/blob/main/docs/architecture.md). Review license compatibility before reuse.
