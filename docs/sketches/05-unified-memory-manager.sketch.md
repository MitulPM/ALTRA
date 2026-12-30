# S05 — Unified memory manager implementation sketch

**Reference:** [S05](../specs/05-unified-memory-manager.md) · [Plan v8](../PLAN.md). **Design only:** BLOOD v0.0.28-style pseudocode, not compiled. Allocation, lock, mapping, fence, driver and OS adapters are hypothetical. The memory manager owns allocation lifetime/reservations, not semantic StepTransaction commit/rollback (executor authority, S08).

## Pool accounting and admission

```blood
pub enum AllocationState {
    Reserved
    Allocated
    Valid
    PendingTransfer
    Retired
    Freed
}
pub struct PoolBudget {
    pub pool: PoolId
    pub observed_incremental_available: Option<u64>
    pub engine_hard_cap: u64
    pub charged_committed: u64
    pub outstanding_reservations: u64
    pub unreflected_growth: u64
    pub protected_headroom: u64
}
pub struct BudgetSnapshot {
    pub generation: u64
    pub observed_at_ns: u64
    pub pools: Vec<PoolBudget>
    pub pinned_used: u64
    pub pinned_limit: u64
    pub mapped_virtual_bytes: u64
    pub observed_mapping_residency: Option<u64>
    pub uncertain: bool
}
pub struct MemoryLease {
    pub allocation_id: AllocationId
    pub generation: u64
    pub offset: u64
    pub byte_len: u64
    pub rights: AccessRights
    pub domain: MemoryDomain
    priv lease_token: LeaseToken
}
priv struct AllocationEntry {
    id: AllocationId
    generation: u64
    storage: StorageHandle
    pool: PoolId
    bytes: u64
    owner_refs: u64
    active_leases: u64
    fences: Vec<FenceId>
    state: AllocationState
    purpose: AllocationPurpose
    mandatory: bool
}
priv fn sat_sub(a: u64, b: u64) -> u64 {
    if b >= a { 0 } else { a - b }
}
priv fn admissible_increment(pool: PoolBudget) -> u64 {
    // Observed availability already reflects current committed residency.
    let .Some(available) = pool.observed_incremental_available else { return 0 }
    let external = sat_sub(sat_sub(sat_sub(available, pool.protected_headroom),
        pool.outstanding_reservations), pool.unreflected_growth)
    let internal = sat_sub(sat_sub(pool.engine_hard_cap, pool.charged_committed),
        pool.outstanding_reservations)
    std.num.min(external, internal)
}
pub fn reserve(mut manager: MemoryManager, request: RequestPeak,
    expected_generation: u64) -> Result<Reservation, EngineError> {
    // Serialized under manager authority: compare/snapshot/check/reserve as one action.
    refresh_observed_budgets(mut manager)?
    if expected_generation != manager.snapshot.generation { return .Err(.StaleBudget) }
    let charges = calculate_unique_physical_pool_peak_checked(request, manager.topology)?
    for charge in charges {
        let pool = find_pool(manager.snapshot.pools, charge.pool)?
        if charge.increment > admissible_increment(pool) { return .Err(.ContextRefused) }
    }
    if request.pinned_increment > sat_sub(manager.snapshot.pinned_limit,
        manager.pinned_used_and_reserved) { return .Err(.PinBudgetExceeded) }
    register_reservation_and_advance_generation(mut manager, charges, request)
}
```

A dGPU copy charges host and VRAM separately; UMA charges each unique backing allocation to its one shared physical pool and independently checks device mapping/quota constraints. Pinned bytes are RAM already charged, plus a restricted pin quota. Track mapped reservation, observed residency, file-cache pages, telemetry and committed engine allocations separately. Include all simultaneously alive target/source representations, aligned scratch, mandatory context/state, driver overhead and safety headroom. Unknown availability returns no newly authorized increment until qualified conservative admission is available; CPU baseline discovery does not depend on GPU. Sampling uses observation epochs to avoid counting newly committed allocations as both present and unreflected. Reservation is authority, not a promise of OS allocation success.

## Leases, operations, migration and reclamation

```blood
pub fn allocate_reserved(mut manager: MemoryManager, reservation: Reservation,
    layout: AllocationLayout) -> Result<AllocationId, EngineError> {
    recheck_reservation_current_and_pressure(manager, reservation, layout)?
    let backing = allocator_adapter.allocate_aligned_bounded(layout)
    if backing.is_err() {
        release_reservation(mut manager, reservation)?
        return .Err(.AllocationFailed)
    }
    publish_allocation_and_convert_reserved_charge(mut manager, reservation, backing)
}
pub fn acquire(mut manager: MemoryManager, id: AllocationId, generation: u64,
    offset: u64, byte_len: u64, rights: AccessRights) -> Result<MemoryLease, EngineError> {
    let entry = lookup_entry(manager, id)?
    if entry.generation != generation || entry.state != .Valid {
        return .Err(.StaleOrUnavailableAllocation)
    }
    if offset > entry.bytes || byte_len > entry.bytes - offset {
        return .Err(.OutOfBounds)
    }
    if !rights_compatible_with_active_uses(entry, offset, byte_len, rights) {
        return .Err(.LeaseConflict)
    }
    grant_unique_lease_token_and_track_ref(mut manager, id, offset, byte_len, rights)
}
pub fn submit_use(mut manager: MemoryManager, lease: MemoryLease,
    operation: DeviceOperation) -> Result<FenceId, EngineError> {
    let live = validate_lease_token_generation_rights(manager, lease, operation)?
    let pending = register_in_flight_before_dispatch(mut manager, live)?
    let receipt = driver_adapter.submit(operation, live)
    attach_submission_or_partial_failure_fences(mut manager, pending, receipt)
}
pub fn retire(mut manager: MemoryManager, id: AllocationId, generation: u64)
    -> Result<(), EngineError> {
    validate_live_generation(manager, id, generation)?
    refuse_future_acquisitions_and_mark_retired(mut manager, id)
    reclaim_if_drained(mut manager, id)
}
priv fn reclaim_if_drained(mut manager: MemoryManager, id: AllocationId)
    -> Result<(), EngineError> {
    let e = lookup_entry(manager, id)?
    if e.state != .Retired || e.owner_refs != 0 || e.active_leases != 0 {
        return .Ok(())
    }
    if !all_fences_completed_or_safe_device_teardown(e.fences) { return .Ok(()) }
    allocator_adapter.release_once(e.storage)?
    unregister_and_uncharge_once(mut manager, id)
}
pub fn publish_migration(mut manager: MemoryManager, migration: Migration,
    cancel: Cancellation) -> Result<ResidencyEntry, EngineError> {
    // Reserve peak source + destination; source remains valid and protected.
    let source = acquire_source_read_lease(mut manager, migration)?
    let dest = reserve_and_allocate_unpublished_dest(mut manager, migration)?
    let result = submit_copy_and_wait_completed(mut manager, source, dest, cancel)
    if result.is_err() || !copy_proven_complete_and_current(result, migration) {
        retire_unpublished_destination_after_drain(mut manager, dest)?
        release_lease(mut manager, source)?
        return .Err(.MigrationFailed)
    }
    let entry = publish_destination_residency_atomically(mut manager, dest, migration)?
    release_lease(mut manager, source)?
    .Ok(entry)
}
pub fn relieve_pressure(mut manager: MemoryManager, observed: PressureObservation)
    -> Result<PressureResult, EngineError> {
    update_snapshot(mut manager, observed)?
    suspend_optional_prefetch_and_draft_reservations(mut manager)
    for proposal in policy_ranked_safe_evictions(manager) {
        if required_headroom_restored(manager) { break }
        if is_nonmandatory_and_all_uses_retired(manager, proposal) {
            retire(mut manager, proposal.id, proposal.generation)?
        }
    }
    if !required_headroom_restored(manager) { return .Err(.AdmissionPaused) }
    .Ok(current_pressure_result(manager))
}
```

Lease tokens are unforgeable handles; validate allocation ID, generation, range, access rights and domain each acquisition/use. Reference accounting covers owner, CPU readers, device transfers and asynchronous fences. CPU workers register equivalent completion witnesses. Disallow write races and destination visibility while pending. Retire blocks new acquisitions but existing holders retain legal lifetime. Explicit release is idempotent only for the same tracked token; stale/replayed releases never decrement another lease. Reclaim and uncharge only once after confirmed completion or safe backend teardown; never assume failed dispatch means nothing was submitted. Failed migrations preserve source and release destination/reservation after drain. Logical native state and emitted tokens are exclusively handled by executor StepTransaction; this sketch only supplies candidate allocations/reservations and physical residency. Mandatory context cannot be evicted by cache policy.

## Intended tests (not executed)

```blood
test "S05-AC01 accounting by physical pool and purpose" {
    assert uma_unique_backing_not_double_counted()
    assert pinned_bytes_pay_host_charge_and_pin_quota()
    assert mapped_virtual_and_resident_observations_separate()
}
test "S05-AC02 deterministic admission" {
    assert bounded_cpu_context_fixture_admitted()
    assert over_budget_and_conversion_peak_refused()
    assert protected_context_scratch_and_headroom_preserved()
}
test "S05-AC03 leases and fence lifetime" {
    assert stale_generation_or_out_of_bounds_or_write_race_rejected()
    assert retired_live_lease_not_reclaimed()
    assert late_fence_completion_releases_only_after_last_owner()
    assert future_actual_gpu_witness_required()
}
test "S05-AC04 rollback and partial device failure" {
    assert failed_allocation_releases_reservation_once()
    assert failed_copy_does_not_publish_destination()
    assert device_loss_requires_safe_completion_or_teardown_before_free()
}
test "S05-AC05 pressure protects logical state" {
    assert speculative_reservations_revoked_before_mandatory_state()
    assert no_safe_eviction_causes_explicit_refusal()
    assert no_source_model_experts_or_context_silently_dropped()
}
test "S05-AC06 real high-water qualification pending" {
    assert planned_trace_reports_unique_pool_bytes_separately_from_RSS_PSS()
    assert synthetic_faults_do_not_claim_real_gpu_qualification()
}
```

**Sequence:** CPU budget ledger/lease fixtures → read-only model mapping and native state reservations → actual S07 GPU and fence witnesses → S08 transaction integration → adaptive memory/cache/pressure policies. S05-AC03/06 require real target device verification; all tests here are planned.
