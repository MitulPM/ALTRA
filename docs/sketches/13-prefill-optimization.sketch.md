# S13 — Prefill optimization: draft BLOOD implementation

Source: [S13 specification](../specs/13-prefill-optimization.md), [plan v8](../PLAN.md).
Planning-only BLOOD v0.0.28-style sketch. Hypothetical project/kernel interfaces, not verified SDK calls or compilable code. No tests or benchmarks executed.

## Records

```blood
pub struct PrefillRequest {
    pub model: ModelIdentity
    pub sequence: SequenceId
    pub context: ContextIdentity
    pub tokens: Vec<TokenId>
    pub positions: Vec<Position>
    pub output_budget: u64
    pub admitted_context: u64
    pub cancel: CancellationId
}
pub struct PrefillChunkPlan {
    pub token_range: CheckedRange
    pub kernel: KernelKey
    pub execution: ExecutionPlan
    pub predicted_critical_ns: u64
    pub required_scratch: PhysicalBytesByPool
    pub state_growth: PhysicalBytesByPool
    pub group_native_routes: bool
    pub transfer_mode: MoveMode
}
pub struct GroupItem {
    pub token_offset: u64
    pub native_route_slot: u64
    pub expert: ExpertId
    pub native_weight: Weight
}
pub struct ExpertGroups {
    pub items: Vec<GroupItem>
    pub segments: Vec<Segment>
    pub inverse: Vec<RoutePosition>
}
pub struct PrefillReceipt {
    pub input_tokens: u64
    pub reused_prefix_tokens: u64
    pub processed_tokens: u64
    pub committed_generation: Generation
    pub last_logits: Option<LogitsRef>
    pub timings: Vec<TraceRecord>
}
```

S05 owns workspace/state leases. S14 manages compatible exact state. S08 executor alone commits or rolls back StepTransaction; S13 assembles plans, does not expose incomplete logits/state.

## Validate and choose legal chunks

```blood
priv fn validate_request(req: PrefillRequest, adapter: Adapter) -> Result<(), EngineError> {
    require(req.tokens.len() == req.positions.len())?
    require(req.model == req.context.model)?
    adapter.validate_tokens_positions_and_empty_prompt(req.tokens, req.positions)?
    require(checked_add(req.tokens.len(), req.output_budget)? <= req.admitted_context)?
    require(req.admitted_context <= adapter.native_context_limit(req.model))?
    return .Ok(())
}
priv fn choose_chunk(req: PrefillRequest, from: u64, max_chunk: u64, snapshot: BudgetSnapshot,
                     profile: HardwareProfile) -> Result<PrefillChunkPlan, EngineError> {
    let plans: Vec<PrefillChunkPlan> = []
    let tail = req.tokens.len() - from
    for length in bounded_calibrated_chunk_sizes_including_one(profile, req.model) {
        let n = std.num.min(length, std.num.min(tail, max_chunk))
        if n == 0 { continue }
        for graph in legal_native_prefill_graphs(req.model, n) {
            let mandatory = context.exact_additional_state_bytes(from, n, req.context)?
            let scratch = graph.checked_scratch_bytes(n)?
            if !snapshot.can_reserve_step(mandatory, scratch) { continue }
            let .Some(cost) = profile.predict_request_critical_time(graph, from, n, tail) else { continue }
            plans.push(build_plan(n, graph, cost, mandatory, scratch)?)
        }
    }
    if plans.is_empty() { return .Err(.ContextOrWorkspaceRefused) }
    return choose_lowest_critical_time_then_scratch(move plans)
}
```

Admission reserves full context envelope before work. Incremental page materialization consumes that claim; shrinking chunk changes workspace, never admitted context or tokens.

## Native grouping and execution

```blood
priv fn group_experts(routes: Vec<Vec<NativeRoute>>, valid_tokens: u64, top_k: u64)
                     -> Result<ExpertGroups, EngineError> {
    let capacity = checked_mul(valid_tokens, top_k)?
    require(routes.len() == valid_tokens)?
    require(total_actual_route_entries(routes)? <= capacity)?
    let items = Vec.with_capacity<GroupItem>(capacity)
    for token_offset in 0..valid_tokens {
        for slot in 0..routes[token_offset].len() {
            let r = validate_native_route(routes[token_offset][slot])?
            items.push(GroupItem { token_offset, native_route_slot: slot,
                                  expert: r.expert, native_weight: r.weight })
        }
    }
    stable_sort_by_expert_then_token_then_route_slot(mut items)?
    let segments = segment_nonempty_experts(items)?
    let inverse = exact_inverse_permutation(items)?
    return .Ok(ExpertGroups { items: move items, segments: move segments, inverse: move inverse })
}
priv fn append_layer_expert_nodes(mut graph: GraphBuilder, groups: ExpertGroups,
        activations: TensorRef, routes: Vec<Vec<NativeRoute>>, plan: ExecutionPlan)
        -> Result<(), EngineError> {
    for segment in groups.segments {
        let exact_weights = model_loader.bundle_ref(plan.model, segment.expert)?
        let selected = legal_group_kernel_or_singletons(exact_weights, segment.length, plan)?
        let values = graph.gather_token_activations(activations, segment)?
        let result = graph.add_native_expert_ops(selected, values, exact_weights)?
        graph.scatter_route_slots(result, segment, groups.inverse)?
    }
    graph.add_declared_model_reduction(routes)? // original slot order, weights && semantics
    return .Ok(())
}
pub fn prefill(req: PrefillRequest, adapter: Adapter, mut memory: MemoryManager,
                mut executor: Executor) -> Result<PrefillReceipt, EngineError> {
    validate_request(req, adapter)?
    let admission = memory.admit_full_context(req.model, req.admitted_context, req.output_budget)?
    let prefix = context.find_compatible_prefix(req.sequence, req.context, req.tokens, req.positions)?
    let starting = executor.restore_verified_state_or_reset(prefix, admission)?
    let from = starting.committed_position
    require(from <= req.tokens.len())?
    let counters = PrefillReceipt.new(req.tokens.len(), from)
    let limit = req.tokens.len() - from
    while from < req.tokens.len() {
        if cancelled(req.cancel) { return cancel_at_committed_boundary(counters) }
        let plan = choose_chunk(req, from, limit, memory.fresh_snapshot(), current_profile())?
        let reservation = match memory.try_reserve_step_workspace(plan.required_scratch, admission) {
            .Ok(lease) => lease
            .Err(_) => {
                if plan.token_range.length <= 1 { return .Err(.WorkspaceRefused) }
                limit = plan.token_range.length - 1
                continue
            }
        }
        let end = checked_add(from, plan.token_range.length)?
        let graph = executor.build_native_prefill_graph(
            req.tokens[from..end], req.positions[from..end], plan.execution,
            grouping_callback_if_qualified())?
        let tx_request = build_step_request(req.sequence, executor.current_generation(), graph,
                                            move reservation, plan.token_range)?
        let outcome = executor.execute_step(move tx_request)
        if outcome.has_error_and_rollback_receipt() {
            return recover_exact_committed_boundary_or_fail(outcome, counters)
        }
        let commit = outcome.require_verified_commit()?
        require(commit.range.start == from && commit.range.length == plan.token_range.length)?
        from = end
        counters.processed_tokens += commit.range.length
        counters.committed_generation = commit.generation
        counters.last_logits = commit.valid_logits
        context.offer_committed_prefix_only(commit)?
        counters.timings.push(commit.profile)
    }
    require(from == req.tokens.len())?
    // Full-prefix hits may require exact replay of required suffix if final logits not retained.
    return executor.valid_prefill_receipt_or_required_replay(move counters)
}
```

Before graph submission, error paths retire untransferred scratch ownership; after submission S08 resolves graph/fences and state before any retry. Group/transfer optimizations retain off modes. Never count warm reused tokens as processed throughput; report TTFT only upon first verified decode output.

## Planned BLOOD-style tests (not run)

```blood
test "S13-AC01 native parity" { assert fixture.serial_and_chunked_logits_greedy_at_same_positions() }
test "S13-AC02 grouped route parity" {
    assert fixture.singleton_empty_multiple_routes_tails_and_padding_preserve_exact_slots()
}
test "S13-AC03 resource limits" {
    assert fixture.oversized_context_refused_smaller_chunk_without_input_truncation()
}
test "S13-AC04 state reuse" {
    assert fixture.exact_mismatch_cold_append_recurrent_replay_and_full_prefix_logits()
}
test "S13-AC05 faults" {
    assert fixture.cancel_or_device_fail_requires_rollback_no_incomplete_state_or_output()
}
test "S13-AC06 measured laptop" {
    assert qualification.same_model_context_512_2k_8k_longest_cold_warm_feature_off_and_on()
}
```

Use BenchmarkManifest; report TTFT, actual processed/reused tokens, grouping cost, transfer waits, p95 and physical allocation. Candidate sizes, crossover and buffer counts remain empirical.
