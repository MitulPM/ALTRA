# S12 — Predictive data movement: draft BLOOD implementation

Source: [S12 specification](../specs/12-predictive-data-movement.md), [plan v8](../PLAN.md).
Planning-only BLOOD v0.0.28-style sketch, not compilable. Project interfaces and native/SDK calls are hypothetical, unverified. No source or execution.

## Records and ownership

```blood
pub enum Priority { Mandatory, Speculative }
pub enum TransferStage { Pending, Submitted, Completed, Obsolete }
pub struct TransferRequest {
    pub id: TransferId
    pub source: WeightRef
    pub tensor: TensorDesc
    pub byte_range: CheckedRange
    pub key: ExpertKey
    pub publication: Generation
    priv dest: MemoryLease
    pub priority: Priority
    pub deadline_ns: u64
    pub probability: f64
    pub expected_saved_ms: f64
    pub estimate_epoch: ProfileEpoch
    pub cancel_token: CancellationId
}
pub struct PendingTransfer {
    pub request: TransferRequest
    pub stage: TransferStage
    priv staging: Option<MemoryLease>
    pub fence: Option<FenceId>
    pub obsolete: bool
}
pub struct TransferReceipt {
    pub id: TransferId
    pub key: ExpertKey
    pub actual_bytes: u64
    pub queued_ns: u64
    pub duration_ns: u64
    pub fence: Option<FenceId>
    pub outcome: CopyOutcome
    pub critical_wait_ns: u64
}
pub struct TransferQueue {
    priv mandatory: BoundedQueue<TransferId>
    priv speculative: BoundedQueue<TransferId>
    priv by_publication: Map<PublicationRef, PendingTransfer>
    pub policy: MovePolicy
    pub max_pending: u64
    pub max_outstanding_physical: PhysicalBytesByPool
}
```

S11 exclusively publishes cache entries. S05 validates lease IDs/generations and releases only after all refs/fences retire. S08 consumes only valid ready leases and owns StepTransaction. Predictions may never modify native expert routes.

## Deadline, admission, completion

```blood
priv fn validate_source(req: TransferRequest, cache: ExpertCache, memory: MemoryManager)
                       -> Result<(), EngineError> {
    require(req.key.model == req.source.model_identity)?
    require(req.tensor.matches(req.source.desc))?
    model_loader.validate_immutable_mapping(req.source, req.byte_range)?
    require(req.byte_range.alignment_valid_for(req.tensor.layout))?
    memory.validate_write_grant(req.dest.id, req.dest.generation, req.byte_range.length)?
    cache.require_current_publication(req.key, req.publication)?
    return .Ok(())
}
priv fn estimate_finish(req: TransferRequest, profile: HardwareProfile, queue: TransferQueue)
                        -> Option<TransferEstimate> {
    let bw = profile.concurrent_bandwidth(current_compute_and_io_lanes())
    if bw <= 0 || profile.uncertain_or_stale { return .None }
    let delay = queue.mandatory_backlog_ms() + queue.nonpreemptible_inflight_ms()
    let cost = source_ready_wait(req) + setup_latency(req) + req.byte_range.length.to_f64() / bw
    return checked_deadline_estimate(delay, cost, profile.uncertainty_margin)
}
priv fn admit_prediction(req: TransferRequest, queue: TransferQueue, snapshot: BudgetSnapshot,
                          profile: HardwareProfile) -> bool {
    if queue.policy == .DemandOnly || snapshot.pressure_high || queue.full() { return false }
    if thermal_suppressed() || req.estimate_epoch != profile.epoch { return false }
    let .Some(finish) = estimate_finish(req, profile, queue) else { return false }
    if finish.time_ns >= req.deadline_ns { return false }
    let value = req.probability * req.expected_saved_ms - unhidden_copy_ms(req) -
                packing_ms(req) - contention_cost(req) - cache_eviction_cost(req)
    return finite(value) && value > measured_margin() &&
           discretionary_staging_can_fit(req, snapshot) &&
           mandatory_capacity_protected(req, queue, snapshot)
}
pub fn enqueue(mut queue: TransferQueue, move req: TransferRequest, cache: ExpertCache,
               mut memory: MemoryManager, profile: HardwareProfile) -> Result<TransferId, EngineError> {
    validate_source(req, cache, memory)?
    if queue.has_publication(req.key, req.publication) {
        let existing = queue.id_for_publication(req.key, req.publication)?
        if req.priority == .Mandatory { queue.promote_to_mandatory(existing)? }
        memory.release_duplicate_request_ref(move req.dest)?
        return .Ok(existing)
    }
    if req.priority == .Speculative && !admit_prediction(req, queue, memory.fresh_snapshot(), profile) {
        memory.release_owner(move req.dest)?
        return .Err(.DeferredPrediction)
    }
    if req.priority == .Mandatory {
        queue.cancel_unsubmitted_speculation_to_reserve(mut memory, req)?
        if queue.mandatory_full() { memory.release_owner(move req.dest)?
                                    return .Err(.Backpressure) }
    }
    let id = req.id
    queue.insert_bounded(move req, .Pending)?
    return .Ok(id)
}
pub fn submit_next(mut queue: TransferQueue, mut cache: ExpertCache, mut memory: MemoryManager,
                   mut backend: CopyBackend, profile: HardwareProfile)
                   -> Result<Option<TransferId>, EngineError> {
    let .Some(item) = queue.take_next_mandatory_else_admissible_prediction(profile) else { return .Ok(.None) }
    validate_source(item.request, cache, memory)?
    if cancelled(item.request.cancel_token) || item.obsolete {
        queue.discard_unsubmitted(mut memory, move item)?
        return .Ok(.None)
    }
    let policy = select_legal_copy_path(profile, item.request)?
    let staging = if policy.needs_staging {
        .Some(memory.try_reserve_aligned(item.request.byte_range.length, .Staging, item.request.priority)?)
    } else { .None }
    let dest_ref = memory.retain_write(item.request.dest)?
    // Atomic submission+fence registration avoids use-after-free if driver state is uncertain.
    let outcome = backend.submit_checked_and_register_fence(
        mut memory, item.request.source, item.request.byte_range, staging, dest_ref, policy)
    if !outcome.verified_submission {
        memory.resolve_or_quarantine(outcome, staging, dest_ref)?
        cache.fail_publication(mut memory, item.request.key, item.request.publication)?
        return .Err(.CopySubmissionFailed)
    }
    let id = item.request.id
    queue.mark_submitted(move item, staging, dest_ref, outcome.fence)?
    cache.copy_submitted(queue.key(id)?, queue.publication(id)?, outcome.fence, memory)?
    return .Ok(.Some(id))
}
pub fn complete(mut queue: TransferQueue, mut cache: ExpertCache, mut memory: MemoryManager,
                 receipt: TransferReceipt) -> Result<(), EngineError> {
    let .Some(item) = queue.take_exact_submitted(receipt.id, receipt.fence) else { return .Ok(()) }
    memory.observe_verified_fence_or_confirmed_teardown(receipt.fence)?
    let live = !item.obsolete && !cancelled(item.request.cancel_token) &&
               memory.valid(item.request.dest) && cache.matches(item.request.key, item.request.publication)
    let valid_bytes = receipt.actual_bytes == item.request.byte_range.length
    let result = if receipt.outcome.success && live && valid_bytes { .Success } else { .Failure }
    cache.copy_complete(item.request.key, item.request.publication, item.request.dest.generation,
                        result, mut memory)?
    memory.release_transfer_owner_refs(move item)?
    return .Ok(())
}
pub fn cancel(mut queue: TransferQueue, mut memory: MemoryManager, id: TransferId)
               -> Result<(), EngineError> {
    if queue.is_pending(id) { return queue.discard_pending_exact(mut memory, id) }
    queue.mark_obsolete(id)?
    // Backend cancellation request is not a completion fence.
    request_backend_cancel_if_supported(queue.fence(id)?)
    return .Ok(())
}
```

Optional prediction stops under pressure/thermal loss, and on device loss S17 resolves quarantined handles after confirmed teardown. Owned pending item/staging/dest failure paths must clean up or quarantine (including validation/queue insertion errors); mandatory source failure returns exact CPU fallback or explicit failure. OS paging remains default; aligned async storage only after evidence, not implicit SSD→GPU direct IO.

## Planned BLOOD-style tests (not run)

```blood
test "S12-AC01 ready dependency" { assert fixture.prediction_off_on_route_output_same_and_fence_before_read() }
test "S12-AC02 bounds && stale receipts" {
    assert fixture.invalid_range_duplicate_stale_generation_rejected_within_budget()
}
test "S12-AC03 precedence" { assert fixture.mandatory_priority_under_speculative_backlog_and_cancel() }
test "S12-AC04 fault injection" {
    assert fixture.short_read_io_error_deadline_alloc_device_loss_exact_or_explicit_failure()
}
test "S12-AC05 actual overlap" {
    assert qualification.laptop_manifest_cold_warm_p95_valid_throughput_and_timeline()
}
test "S12-AC06 demand only" { assert fixture.feature_off_exact_and_bounded() }
```

Measure actual overlap, deadline hits, useful/wasted bytes, p95 waits, physical staging and cold/warm I/O; compare synchronous, demand, async one/double buffer. Deferred parameters are empirical.
