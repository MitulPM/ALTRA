# S10 implementation sketch — Adaptive execution planner

**Unimplemented BLOOD v0.0.28-inspired sketch.** [Specification S10](../specs/10-adaptive-execution-planner.md) · [PLAN v8](../PLAN.md). Syntax uses the bundled BLOOD skill conventions where practical. Engine helpers and backend functions are hypothetical; no compiler or hardware access, no test/benchmark or speed claim.

## Planning interface and candidate constraints

S09 produces fixed, validated schedule templates, S06/S07 kernel registry, S02 versioned measured `HardwareProfile`, S05 `BudgetSnapshot` and lease state, S08 executes and owns committed state. S10 is a bounded read-only chooser, not a memory allocator, graph mutator or model router. Identity binds immutable artifact and execution policy; retain native routing and exact graph.

```blood
pub struct PlanningInput {
    pub identity: ModelIdentity
    pub phase: Phase
    pub shape: WorkShape
    pub exact_work: Vec<ExpertWork>
    pub hardware: HardwareProfile
    pub budget: BudgetSnapshot
    pub residency: ResidencySnapshot
    pub prior_plan_id: Option<u64>
    pub policy: PlannerPolicy
}

pub struct CandidateCost {
    pub plan: ExecutionPlan
    pub critical_path_ns: u64
    pub uncertainty_ns: u64
    pub migration_ns: u64
    pub energy_uj: Option<u64>
}

pub struct Decision {
    pub selected: ExecutionPlan
    pub estimated_ns: Option<u64>
    pub candidate_count: u64
    pub profile_version: Option<u64>
    pub reason: PlanReason
}

pub struct PlannerLimits {
    pub max_candidates: u64
    pub max_decision_ns: u64
    pub min_switch_margin_ns: u64
    pub min_dwell_steps: u64
}
```

Candidate set: CPU-only, all-resident GPU only if fit, static hybrid, transfer/execute, legal layer/group offload; UMA only separately qualified. For each native routed layer, test resident→GPU/cold→CPU and a bounded number of calibrated transfer threshold sets; never enumerate all 2^k or alter expert routing. Previously validated fixed fallback always considered. A `CandidateCost` is an estimate; no fabricated zero for missing measurements.

## Finite legal selection and dependency cost

```blood
priv fn feasible(input: PlanningInput, plan: ExecutionPlan) -> bool {
    if plan.identity != input.identity { return false }
    if !same_exact_route_work(plan, input.exact_work) { return false }
    if !registry_qualifies_every_kernel(plan, input.hardware) { return false }
    if !valid_dependency_graph(plan) { return false }
    if !placement_matches_generations(plan, input.residency) { return false }
    return budget_admits_complete_plan(plan, input.budget)
}

priv fn critical_cost(input: PlanningInput, plan: ExecutionPlan)
    -> Option<CandidateCost> {
    let profile = matching_fresh_calibration(input.hardware, input.identity)
    let .Some(calibration) = profile else { return .None }
    let finish = Map.new<NodeID, u64>()
    let lane_ready = Map.new<LaneID, u64>()
    let uncertainty_ns: u64 = 0
    for node in plan.topological_nodes {
        let predecessor_ns = checked_latest_predecessor(node, finish)
        let ready_ns = std.num.max(predecessor_ns, lane_ready.lookup(node.lane) ?? 0u64)
        let estimate = calibration.lookup_shape_and_concurrent_resource_cost(node)
        let .Some(sample) = estimate else { return .None }
        // Include dispatch, transfer setup, actual bytes and measured shared bandwidth.
        let duration_ns = checked_duration_under_measured_contention(node, sample, plan)
        let end_ns = add_duration_checked(ready_ns, duration_ns)
        finish.insert(node.id, end_ns)
        lane_ready.insert(node.lane, end_ns)
        uncertainty_ns = add_uncertainty_checked(uncertainty_ns, sample)
    }
    return .Some(.{
        plan: plan, critical_path_ns: latest_sink_finish(finish),
        uncertainty_ns: uncertainty_ns, migration_ns: estimated_switch_cost(plan),
        energy_uj: calibrated_energy_if_observable(plan)
    })
}
```

A simplified independent CPU and GPU/copy branch is dispatch + max(lane completion times) + merge. General DAG cost accounts real route/activation/result transfers and serial resource dependencies. `checked_duration_under_measured_contention` must be implemented from observed simultaneous data, not advertised bandwidth, independent sums or assumed overlap. Missing keys or arithmetic overflow fail prediction. Energy policy consumes only actual available observations; missing sensor must not become zero energy. Include uncertainty, power mode and switching cost rather than maximizing utilization.

```blood
pub fn choose(input: PlanningInput, limits: PlannerLimits, feedback: Feedback)
    -> Result<Decision, EngineError> needs { std.sys.Clock } {
    let start_ns = monotonic_now_ns()
    let baseline = best_known_fixed_legal(input)
    let .Some(fixed) = baseline else { return .Err(.NoFeasiblePlan) }
    let chosen = fixed
    let best_cost = critical_cost(input, fixed)
    let count: u64 = 0
    let candidates = bounded_candidates_from_templates(input, limits.max_candidates)
    for candidate in candidates {
        if count >= limits.max_candidates { break }
        if elapsed_checked(start_ns) >= limits.max_decision_ns { break }
        count += 1
        if feasible(input, candidate) {
            if critical_cost(input, candidate) is .Some(cost) {
                if defensible_improvement(cost, best_cost, feedback, limits) {
                    chosen = candidate
                    best_cost = .Some(cost)
                }
            }
        }
    }
    if !feasible(input, chosen) { return .Err(.StaleOrOverBudgetPlan) }
    return .Ok(decision_receipt(chosen, best_cost, count, input))
}
```

`defensible_improvement` checks confidence, migration/switch time, prior plan dwell, measured error and explicit margin; stable deterministic tie goes to simpler fixed or previous qualified plan. No optional exploration during a fragile ordinary request. Candidate-count/deadline checks are guardrails, not a promise of hard real-time bounds: each candidate must itself use bounded work, and measure wall-clock selection overhead. Initial provisional overhead target <1% median valid-step latency, revise from data. If profile after startup is invalid or absent, choose valid fixed baseline or refuse. Revalidate snapshot generation with S05 and S08 before actual submit; never mutate in-flight plans.

## Feedback and call sites

```blood
pub fn observe(mut feedback: Feedback, trace: TraceRecord, receipt: Decision) {
    if trace.committed && matching_plan_and_profile(trace, receipt) {
        // Robust rolling cost residual by phase, shape and resource condition.
        feedback.update_bounded_window(trace, receipt)
        if feedback.confidence_low() {
            feedback.prefer_valid_fixed = true
        }
    } else {
        feedback.record_failure_reason(trace)
    }
}
```

At setup, S02 measures actual kernel/transfer/copy concurrency and versions profile by model, hardware, driver and build. At request admission, S05 budgets actual context and mandatory state. At each safe S08 layer or phase boundary, select plan; optional S11/S12 cache/prefetch, S15 draft and S16 thermal signals may supply bounded costs only once qualified. Cancel, pressure or device loss invalidates unsubmitted decision; executor alone rolls back failed `StepTransaction` and can retry from committed state after fresh resource admission. Store trace with plan IDs, prediction residual, queue/transfer costs, memory generation, choice/fallback reason, no private prompts.

## Intended tests mapped to acceptance (not run)

| ID | Planned test / falsifiable assertion |
|---|---|
| S10-AC01 | Fixture candidate bound, unsupported kernel/numerics, invalid route mutation, illegal UMA/device, stale generation and insufficient mandatory reserve rejected; no illegal plan submitted. |
| S10-AC02 | Replay deterministic serial vs independent branches and shared-contended resource traces; compare estimated sink duration with actual independently measured trace; missing profile not guessed. |
| S10-AC03 | Fake clock/count budget, ties, valid fixed fallback after stale profile; actual laptop profiler overhead on/off measured separately from synthetic fixtures. |
| S10-AC04 | Rapid budget/thermal/sensor fluctuations, invalid device and cancel; hysteresis/dwell stable, no in-flight mutation; executor preserves committed state or reports explicit inability. |
| S10-AC05 | Real laptop held-out matched runs comparing strongest fixed, phase-only, adaptive + feedback and ablations; report any negative improvement and quality guards; retain fixed if no robust gain. |
