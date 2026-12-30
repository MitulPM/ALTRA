# S09 implementation sketch — Hybrid CPU/GPU execution

**Unimplemented BLOOD v0.0.28-inspired sketch.** [Specification S09](../specs/09-hybrid-cpu-gpu-execution.md) · [PLAN v8](../PLAN.md). Syntax follows the bundled BLOOD skill where practical; all engine, native SDK, FFI and platform APIs are hypothetical, not verified package signatures. No compilation, GPU access, tests, or benchmarks performed.

## Scope and contracts

S04's native router is the authority. S05 validates and retires generation-tagged leases, S06/S07 qualify device kernels, S08 exclusively owns `StepTransaction` and commit/publish. S09 constructs static legal templates and exact route work; it does not write committed state. S10 will choose templates. S11–S16 advanced policies are not prerequisites. Quant format and numerical policy are part of execution identity.

```blood
pub enum PlacementPolicy {
    CpuOnly
    ResidentGpu
    FixedLayerOffload
    FixedExpertHybrid
    FixedExpertTransfer
    FixedExpertHybridSerial
}

pub struct ExpertWork {
    pub route_index: u64
    pub token_position: u64
    pub expert_id: u64
    pub route_weight: f32
    pub source_activation: MemoryLease
    pub weight: WeightRef
    pub output_slot: u64
}

pub struct DeviceAssignment {
    pub route_index: u64
    pub target: DeviceID
    pub kernel: KernelKey
    pub moves: Vec<CopyDependency>
}

pub struct HybridPlan {
    pub identity: ModelIdentity
    pub policy: PlacementPolicy
    pub assignments: Vec<DeviceAssignment>
    pub merge_order: Vec<u64>
    pub requirements: MemoryRequirements
    pub budget_generation: u64
}
```

All descriptor IDs include attempt/generation where applicable. No layer split or expert residency ratio is hard-coded. Build a fixed placement keyed to actual model identity and measured eligible device profile. CPU-only works without GPU. Resident GPU only when actual memory admission and model ops permit. Actual GPU and CPU lanes are not assumed concurrent merely because both exist.

## Exact work partition and graph expansion

```blood
priv fn make_work(routes: [NativeRoute], ctx: LayerContext) -> Vec<ExpertWork>
    fails { EngineError } {
    ctx.adapter.validate_route_contract(routes)?
    let work = Vec.with_capacity<ExpertWork>(routes.len())
    // Source order from model, authoritative top-k and tie rules, no substitute expert.
    for i in 0..routes.len() {
        let route = routes[i]
        let weight = ctx.weights.lookup_exact(route.expert_id)?
        let slot = ctx.reserve_expert_output_slot(i)?
        work.push(.{
            route_index: i, token_position: route.token_position,
            expert_id: route.expert_id, route_weight: route.weight,
            source_activation: ctx.activation_for(route.token_position)?,
            weight: weight, output_slot: slot
        })
    }
    return work
}

pub fn plan_fixed(ctx: LayerContext, work: [ExpertWork],
                  policy: PlacementPolicy, budget: BudgetSnapshot)
    -> Result<HybridPlan, EngineError> {
    return try {
        let assignments: Vec<DeviceAssignment> = []
        for item in work {
            let residency = ctx.placement.validated_residency(item.weight)?
            let choice = ctx.legal_fixed_assignment(policy, item, residency)?
            // Includes required producer→route→copy→expert→merge dependencies.
            assignments.push(ctx.qualify_kernel_and_moves(item, choice)?)
        }
        let merge_order = ctx.adapter.native_merge_order(work)?
        ctx.validate_exact_route_coverage(work, assignments, merge_order)?
        let requirements = ctx.estimate_complete_peak( assignments )?
        ctx.manager.can_admit(requirements, budget)?
        .{ identity: ctx.identity, policy: policy,
           assignments: assignments, merge_order: merge_order,
           requirements: requirements, budget_generation: budget.generation }
    }
}
```

`legal_fixed_assignment`: with fixed expert hybrid, resident supported weights execute GPU; CPU-compatible cold experts execute CPU. Fixed transfer variant may instead qualify an explicit bounded weight transfer to GPU, including copy destination and dependency fences. Validate actual weight shape/format, numerical compatibility, source generation and actual device capabilities. Do not silently reroute if a required operator lacks a legal implementation; refuse or return a separately admitted CPU-only plan. Host-mapped immutable GGUF remains source of truth; charge pinned staging and VRAM through S05. UMA validation is separate.

```blood
pub fn graph_for_layer(ctx: LayerContext, work: [ExpertWork], plan: HybridPlan)
    -> GraphExpansion fails { EngineError } {
    ctx.require_identity_and_budget(plan.identity, plan.budget_generation)?
    ctx.validate_exact_route_coverage(work, plan.assignments, plan.merge_order)?
    let expansion = ctx.graph_builder()
    for assignment in plan.assignments {
        let item = work[assignment.route_index]
        // Native work item's activation and weight are immutable for this attempt.
        let dependencies = expansion.add_checked_copies(assignment.moves)?
        expansion.add_expert(item, assignment.kernel, assignment.target, dependencies)?
    }
    // Serial diagnostic only adds edges; never alters route/output computation.
    if plan.policy == .FixedExpertHybridSerial {
        expansion.add_serial_branch_edges()?
    }
    expansion.add_exact_merge(plan.merge_order, ctx.native_merge_contract)?
    return expansion.finish_validated()
}
```

S08 binds tentative output/input leases and dispatches CPU and GPU work only when source/fence dependency valid. Independent CPU branch submits early to persistent bounded workers; GPU branch uses actual copy and compute events. Producer route/activation transfers and CPU result transfers are included in graph. Merge waits on all required expert outputs and rejects wrong attempt IDs, stale generations, duplicates, omissions and reorder errors; adapter supplies weighted expert reduction and shared/residual terms, then executor commits only verified tokens.

## Failure, trace and intended evidence

```blood
pub struct HybridLayerTrace {
    pub identity: ModelIdentity
    pub plan_id: u64
    pub attempt_id: u64
    pub expected_routes: u64
    pub completed_unique_routes: u64
    pub cpu_compute_ns: u64
    pub gpu_compute_ns: u64
    pub transfer_bytes: u64
    pub merge_wait_ns: u64
    pub critical_path_ns: u64
    pub observed_overlap_ns: Option<u64>
}
```

Trace derives actual host/device-event correlation from S02/S08, marks missing data unavailable; distinguish dispatch, activation copies, weight transfer, CPU/GPU work, merge and resource contention. Compare serialized vs actual overlapped execution and strongest fixed placements at identical quality. Do not infer overlap from queue count. On failed transfer or expert, S08 stops dependent work, drains/invalidates fences, rolls back tentative attempt; fresh admission permits CPU-only replay from last committed state. No duplicate contributions or publication from discarded attempt.

| ID | Intended test, not run |
|---|---|
| S09-AC01 | CPU and supported GPU resident/offload templates actual model parity; illegal topology, precision or resource refusal before submission. |
| S09-AC02 | Mixed, single, shared and all-cold expert routes plus exact model outputs; duplicate/missing/changed routing weight/late completion rejected; deterministic native merge. |
| S09-AC03 | Real laptop timeline: measure copy and compute dependencies plus actual overlap/contended bandwidth; no fabricated benefit on cloud or unavailable GPU. |
| S09-AC04 | Fault/cancel while GPU and CPU branches are in flight; no partial commit, no premature lease release; fresh CPU-only fallback if admissible, otherwise explicit failure. |
| S09-AC05 | Matched fixed variants and forced serial feature ablation traceable under short and sustained workload; fixed choices remain selectable by S10. |
