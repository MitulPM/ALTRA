# S08 implementation sketch — Graph execution runtime

**Unimplemented BLOOD v0.0.28-inspired sketch.** [Specification S08](../specs/08-graph-execution-runtime.md) · [PLAN v8](../PLAN.md). Syntax follows bundled BLOOD guidance where practical. All engine/kernel/GPU and transaction calls described here are hypothetical, not compiled or tested.

## Graph, plan and sole commit authority

S04 owns native model math, routing and graph state; S05 validates generation-tagged memory leases and reference/fence retirement; S06/S07 supply qualified kernels. S09/S10 only propose execution plans; S11/S12 only supply placement/prefetch. S14/S15 supply state/verification contracts. S08 exclusively owns `StepTransaction` begin, rollback, commit and emission of committed tokens. No other module may publish unverified output.

```blood
pub struct GraphNode {
    pub node_id: u64
    pub op: OpID
    pub reads: Vec<TensorID>
    pub writes: Vec<TensorID>
    pub dependency_ids: Vec<u64>
    pub state_contract: StateContract
}

pub struct PlanNode {
    pub graph_node_id: u64
    pub kernel: KernelKey
    pub lane: LaneID
    pub dependencies: Vec<u64>
    pub scratch_bytes: u64
}

pub struct ExecutionPlan {
    pub plan_id: u64
    pub identity: ModelIdentity
    pub phase: Phase
    pub shape: WorkShape
    pub nodes: Vec<PlanNode>
    pub memory: MemoryRequirements
    pub budget_generation: u64
}

pub struct CommittedState {
    pub identity: ModelIdentity
    pub position: u64
    pub revision: u64
    pub context: ContextHandle
    pub rng: RngState
}

priv enum TransactionStatus {
    Pending
    Failed
    Canceled
    Committed
}

linear struct StepTransaction {
    priv attempt_id: u64
    priv base_revision: u64
    priv tentative: TentativeState
    priv pending_fences: Vec<Fence>
    priv retained: Vec<MemoryLease>
    priv completed_nodes: Vec<u64>
    priv buffered_output: Vec<Token>
    priv status: TransactionStatus
}
```

`ModelIdentity` binds artifact + execution policy. Model recurrence edges read only declared prior committed state; graph within a step is acyclic. Native router creates bounded work expansions tied to adapter's route ID and merge order, not new arbitrary work.

## Structural validation and memory admission

```blood
pub fn validate_graph(description: GraphDescription, identity: ModelIdentity)
    -> Result<ValidatedGraph, EngineError> {
    return try {
        if description.identity != identity { fail .WrongIdentity }
        check_unique_nodes_complete_producers(description)?
        for node in description.nodes {
            check_supported_op_shapes_and_format(node)?
            check_tensor_size_math_and_recurrence_contract(node)?
        }
        check_acyclic_within_step(description)?
        immutable_validated_graph(description)
    }
}

priv fn validate_plan(graph: ValidatedGraph, plan: ExecutionPlan,
                     budget: BudgetSnapshot, mut manager: MemoryManager)
    -> ValidatedPlan fails { EngineError } {
    if graph.identity != plan.identity { fail .WrongIdentity }
    graph.verify_same_mathematical_work(plan)?
    check_kernel_support_and_numbers(plan)?
    check_dependency_dag_including_moves(plan)?
    let live = conservative_buffer_lifetimes(plan)?
    check_alias_with_no_unfinished_readers(live)?
    let reservations = manager.reserve_required_state(plan.memory, budget)?
    return validated_plan(plan, move reservations, live)
}
```

Baseline serial CPU topological execution needs no GPU or later planner. Explicit graph dependencies and completion events gate consumers; GPU/device wait may be enqueued before predecessor is host-observed complete only when producer event exists and input lease retained. Live arenas require proved alias legality, no input overwrite while read pending. Graph cache identity includes model/plan/shape/backend/layout/kernel and leased allocation generation; relocation or dynamic route invalidates capture.

## Transactional execution and failure

```blood
pub fn execute_step(mut exec: Executor, plan: ExecutionPlan, request: StepRequest)
    -> Result<CommittedStep, EngineError> {
    let validated = try validate_plan(exec.graph, plan, exec.manager.snapshot(), mut exec.manager)
    match move validated {
        .Err(error) => return .Err(error)
        .Ok(v) => {
            let tx = exec.begin_private_transaction(move v, request)
            let outcome = try run_nodes(mut exec, mut tx, request)
            match move outcome {
                .Ok(output) => {
                    tx.buffered_output = output
                    return exec.commit_then_publish(move tx)
                }
                .Err(error) => {
                    exec.rollback(move tx, error)
                    return .Err(error)
                }
            }
        }
    }
}

priv fn run_nodes(mut exec: Executor, mut tx: StepTransaction, request: StepRequest)
    -> Vec<Token> fails { EngineError } {
    while !exec.all_required_nodes_complete(tx) {
        if request.cancel.is_set() { fail .Canceled }
        let ready = exec.ready_up_to_available_queue_slots(tx)?
        for node in ready {
            exec.require_dependency_completion_or_valid_event(node, tx)?
            let bound = exec.manager.retain_node_views(node, tx.attempt_id)?
            let receipt = exec.submit_qualified(node, move bound, tx.attempt_id)?
            tx.record_pending(receipt)
        }
        let progress = exec.wait_for_progress_or_cancel(tx.pending_fences, request.cancel)?
        for receipt in progress {
            exec.require_attempt_generation_epoch(receipt, tx)?
            tx.record_completion_once(receipt)?
            exec.manager.release_after_completed_fence(receipt)?
        }
        exec.require_progress_or_known_pending(tx)?
    }
    exec.validate_all_fences_and_tentative_native_state(tx)?
    return exec.verify_and_sample_private_output(mut tx, request)?
}
```

`commit_then_publish` atomically checks expected committed revision and exact verified accepted token/state/position/RNG advancement; moves tentative state and commit receipt into authoritative state then emits only committed buffered output. On commit validation failure, it must internally roll back before returning failure, not discard live ownership. No retry can republish an already committed receipt. `rollback` stops admitting attempt, drains pending work or invalidates lost device through S07, discards tentative output/state, retires references only on proven fence/teardown; previous committed state remains unchanged. Retry CPU through fresh legal plan and valid state, otherwise explicit failure. Rejected draft verification supplied by S15 uses this same transaction boundary rather than a second commit owner.

## Fusion, traces and tests

Enable optional capture/fusion only after ordinary correct graph path; compare same precision/model in ablation. Capture identity invalidates on changed layout, state shape, dependencies or epoch; don't force dynamic routing into static graph. `TraceRecord` contains node/kernel/plan/attempt ID, queue/fence waits, start/finish, copy bytes, allocation and commit/fallback outcome with measured device-host clock correlation; bounded trace drops counted; private prompts excluded. `BenchmarkManifest` pins identities and actual device. S08 is the single executor of all movement/kernel steps.

| ID | Intended assertion, not run |
|---|---|
| S08-AC01 | Invalid DAG cycles, missing producer, wrong state identity, unsupported op/shape reject; actual CPU reference generation and frozen logits. |
| S08-AC02 | Stale lease, live-reader alias, invalid generation and overbudget fixtures; no reuse while references/fences live. |
| S08-AC03 | Actual laptop GPU DAG copy→compute→merge has required events and model quality/greedy parity; incomplete fence can't permit consumption. |
| S08-AC04 | Node failure, cancellation, late duplicate completion, commit revision mismatch, rejection/device loss; prior state preserved or explicit discard; no partial output/double emit. |
| S08-AC05 | Ordinary/unfused vs captured/fused parity and whole-token gain; changed binding/shape/epoch invalidates recipe, feature-off available. |
| S08-AC06 | Reconstruct critical path and memory from versioned trace, quantify bounded profiling overhead and record dropped diagnostics without prompt exposure. |
