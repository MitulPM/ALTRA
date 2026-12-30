# S11 — Expert cache and memory placement: draft BLOOD implementation

Source: [S11 specification](../specs/11-expert-cache-memory-placement.md), [plan v8](../PLAN.md).
Planning-only BLOOD v0.0.28-inspired pseudocode. Project records, manager, SDK and graph adapter methods are hypothetical; not verified to compile. No actual source or tests executed.

## Records and boundary

```blood
pub struct ExpertKey {
    pub model: ModelIdentity
    pub layer: u64
    pub expert: ExpertId
    pub bundle: BundleIdentity
    pub quant: QuantFormat
    pub layout: KernelKey
    pub device: DeviceId
}
pub struct ExpertDemand {
    pub key: ExpertKey
    pub weights: Vec<WeightRef>
    pub routes: Vec<NativeRoute>
    pub phase: Phase
}
pub enum CacheStage { Reserved, Loading, Ready, Retiring }
pub enum Tier { Probation, Protected }
pub enum CacheMode { Off, Fixed, Lru, Frequency, TwoTier, ValueWeighted }
pub struct CacheEntry {
    pub key: ExpertKey
    priv allocation: MemoryLease
    pub publication: Generation
    pub stage: CacheStage
    pub tier: Tier
    priv source: Vec<WeightRef>
    pub bytes: PhysicalBytesByPool
    pub load_fence: Option<FenceId>
}
pub struct CacheBorrow {
    pub key: ExpertKey
    priv read_lease: MemoryLease
    pub ready_dependency: FenceId
}
pub struct ExpertCache {
    pub mode: CacheMode
    priv entries: Map<ExpertKey, CacheEntry>
    priv history: BoundedRouteStats
    priv next_publication: u64
    priv discretionary_limit: PhysicalBytesByPool
    priv protected_limit: PhysicalBytesByPool
}
```

S08 executor owns StepTransaction and consumes read leases only after ready dependency. S11 owns cache publication, not sequence state. S05 authorizes all physical reservations and retires owner references and fences independently; no manually copied lease handles.

## Lookup, scoring and promotion

```blood
pub fn try_borrow(cache: ExpertCache, demand: ExpertDemand, mut memory: MemoryManager)
    -> Result<Option<CacheBorrow>, EngineError> {
    require_native_demand_from_adapter(demand)?
    let .Some(entry) = cache.entries.get_view(demand.key) else { return .Ok(.None) }
    if entry.stage != .Ready { return .Ok(.None) }
    if !immutable_source_identity_matches(entry.source, demand.weights) {
        return .Err(.IdentityMismatch)
    }
    let .Some(fence) = entry.load_fence else { return .Ok(.None) }
    if !memory.is_verified_complete(fence) { return .Ok(.None) }
    let read = memory.retain_read(entry.allocation.id, entry.allocation.generation)?
    return .Ok(.Some(CacheBorrow { key: demand.key, read_lease: move read, ready_dependency: fence }))
}
priv fn projected_value(cache: ExpertCache, key: ExpertKey, phase: Phase,
                        hardware: HardwareProfile, plan: ExecutionPlan) -> Option<f64> {
    let reuse = cache.history.expected_references(key, phase, bounded_horizon())
    let .Some(uncached_ms) = plan.best_legal_uncached_critical_ms(key, hardware) else { return .None }
    let .Some(resident_ms) = plan.resident_critical_ms(key, hardware) else { return .None }
    if estimates_stale_or_uncertain(uncached_ms, resident_ms, hardware) { return .None }
    let saved = std.num.max(0.0, uncached_ms - resident_ms)
    return .Some(reuse * saved - unhidden_move_and_pack_ms(key) - expected_eviction_disruption(key))
}
priv fn select_victims(cache: ExpertCache, required: PhysicalBytesByPool,
                       score: f64, snapshot: BudgetSnapshot, memory: MemoryManager)
                       -> Result<Vec<PublicationRef>, EngineError> {
    let eligible = cache.entries_eligible_for_retirement(memory, snapshot)
    // Candidate order uses V / actual physical bytes, stable deterministic key on ties.
    let ranked = rank_lowest_value_first(eligible, cache.mode)
    let victims = choose_bounded_until_each_pool_fits(ranked, required, snapshot)?
    if cache.mode == .ValueWeighted && score <= combined_retained_value(victims) + migration_margin() {
        return .Err(.NoPositiveGain)
    }
    return .Ok(move victims)
}
pub fn request_promotion(mut cache: ExpertCache, demand: ExpertDemand,
                        mut memory: MemoryManager, mut transfers: TransferQueue,
                        hardware: HardwareProfile, plan: ExecutionPlan)
                        -> Result<Option<Generation>, EngineError> {
    if cache.mode == .Off { return .Ok(.None) }
    if cache.entries.contains(demand.key) { return .Ok(cache.current_publication(demand.key)) }
    let bytes = exact_layout_physical_bytes(demand.key, demand.weights)?
    let score = projected_value(cache, demand.key, demand.phase, hardware, plan) ?? 0.0
    if cache.mode == .ValueWeighted && score <= 0 { return .Ok(.None) }
    let snapshot = memory.fresh_snapshot()
    if !discretionary_fits(bytes, snapshot, cache.discretionary_limit) {
        let victims = select_victims(cache, bytes, score, snapshot, memory)?
        // Manager rechecks eligible ref/fence conditions atomically; never credit unreclaimed bytes.
        cache.retire_eligible_batch(mut memory, victims)?
    }
    let publication = checked_add(cache.next_publication, 1)?
    cache.next_publication = publication
    let allocation = memory.try_reserve(bytes, .Discretionary)?
    let entry = CacheEntry { key: demand.key, allocation: move allocation, publication,
        stage: .Reserved, tier: .Probation, source: demand.weights, bytes, load_fence: .None }
    // In a serialized cache controller, install only if absent; drop unused reservation on duplicate.
    cache.install_reserved_or_release(mut memory, move entry)?
    match transfers.enqueue_from_cache(cache, demand.key, publication) {
        .Ok(_) => return .Ok(.Some(publication))
        .Err(e) => { cache.retire_exact(mut memory, demand.key, publication)?
                     return .Err(e) }
    }
}
pub fn copy_submitted(mut cache: ExpertCache, key: ExpertKey, publication: Generation,
                      fence: FenceId, memory: MemoryManager) -> Result<(), EngineError> {
    let entry = cache.require_exact_stage(key, publication, .Reserved)?
    require(memory.owns_submitted_write_fence(entry.allocation, fence))?
    cache.mark_loading(key, publication, fence)?
    return .Ok(())
}
pub fn copy_complete(mut cache: ExpertCache, key: ExpertKey, publication: Generation,
                     lease_generation: Generation, outcome: CopyOutcome,
                     mut memory: MemoryManager) -> Result<(), EngineError> {
    let .Some(entry) = cache.match_exact(key, publication, lease_generation) else { return .Ok(()) }
    if outcome.success && entry.stage == .Loading &&
       memory.valid(entry.allocation) && memory.is_verified_complete(entry.load_fence) &&
       validate_transform_contract(entry) {
        cache.mark_ready(key, publication)?
    } else { cache.retire_exact(mut memory, key, publication)? }
    return .Ok(())
}
pub fn observe_use(mut cache: ExpertCache, key: ExpertKey, phase: Phase, receipt: TraceRecord) {
    cache.history.record_actual_ready_use_or_miss(key, phase, receipt)
    if receipt.actual_ready_use && cache.history.repeated_positive_value(key) {
        cache.promote_tier_with_hysteresis(key, cache.protected_limit)
    }
}
pub fn retire_exact(mut cache: ExpertCache, mut memory: MemoryManager, key: ExpertKey,
                     publication: Generation) -> Result<(), EngineError> {
    let e = cache.remove_exact_from_admissible_lookup(key, publication)?
    // Owner retirement is immediate; allocator reuse awaits all reader/writer refs AND fences.
    memory.release_owner(move e.allocation)?
    return .Ok(())
}
pub fn relieve_pressure(mut cache: ExpertCache, mut memory: MemoryManager,
                         mut transfers: TransferQueue, snapshot: BudgetSnapshot)
                         -> Result<(), EngineError> {
    transfers.cancel_unsubmitted_speculation()
    for victim in cache.lowest_value_eligible(snapshot, memory) {
        retire_exact(mut cache, mut memory, victim.key, victim.publication)?
    }
    if !memory.mandatory_admission_ok() { return .Err(.PressureRefusal) }
    return .Ok(())
}
```

On invalid source, retire and request exact CPU fallback or explicit refusal. No native route edits. Hardware/profile and actual lane contention determine the cost estimates. S11 is not a prerequisite for fixed hybrid.

## Planned BLOOD-style tests (not run)

```blood
test "S11-AC01 native route/output parity" { assert fixture.cold_hot_evict_unchanged_route_and_logits() }
test "S11-AC02 owner/fence identity" {
    assert fixture.pending_reader_and_writer_fence_prevent_reclaim()
    assert fixture.duplicate_admission_and_stale_generation_cannot_publish()
}
test "S11-AC03 pressure" { assert fixture.shrink_only_eligible_or_explicit_refusal() }
test "S11-AC04 capacity matched replay" {
    assert fixture.heldout_routes_equal_budgets_lru_frequency_two_tier_value_and_offline_oracle()
}
test "S11-AC05 actual laptop" { assert qualification.matched_real_gpu_model_quality_and_latency_memory() }
test "S11-AC06 feature off && faults" {
    assert fixture.off_cancelled_load_generation_rollover_failed_migration_exact_or_refused()
}
```

Report cache wait, useful and wasted movement, p95, sustained valid tokens/sec and peak physical allocations using BenchmarkManifest. Cache score, horizon, hysteresis and physical partition are empirical.
