# S14 — Attention and context management: draft BLOOD implementation

Source: [S14 specification](../specs/14-attention-context-management.md), [plan v8](../PLAN.md).
Planning-only BLOOD v0.0.28-inspired snippets; not compilable or verified. Types/adapter methods below are draft interfaces, not SDK assertions. No source files or execution.

## Exact identity and state records

```blood
pub struct ContextIdentity {
    pub model: ModelIdentity
    pub tokenizer: Digest
    pub template: Digest
    pub adapter: Digest
    pub position_contract: Digest
    pub context_config: Digest
    pub numerical_mode: NumericalMode
    pub state_format: Digest
}
pub struct PageRef {
    pub layer: u64
    pub token_start: u64
    pub token_count: u64
    pub geometry: KvGeometry
    pub format: NumericalMode
    pub lease: MemoryLease
    pub generation: Generation
    pub completed: FenceId
}
pub struct RecurrentStateRef {
    pub checkpoint_position: u64
    pub format: Digest
    pub lease: MemoryLease
    pub generation: Generation
    pub completed: FenceId
}
pub enum NativeLayerState {
    Kv { pages: Vec<PageRef> }
    Recurrent { checkpoint: RecurrentStateRef }
}
pub struct SequenceState {
    pub sequence: SequenceId
    pub context: ContextIdentity
    pub committed_count: u64
    pub generation: Generation
    pub transaction_id: TransactionId
    pub layers: Vec<NativeLayerState>
}
pub struct PrefixIdentity {
    pub session: SessionId
    pub context: ContextIdentity
    pub digest_index: Digest
    pub tokens: Vec<TokenId>
    pub positions: Vec<Position>
}
pub struct PrefixHandle {
    priv identity: PrefixIdentity
    priv state: SequenceState
    priv final_logits: Option<LogitsRef>
}
```

These are logical ownership records; MemoryLease is manager-issued, not fabricable/copyable. Prefix state owns retained read refs; S08 alone publishes or rolls back transaction state. This design needs real lease/adapter package verification before implementation.

## Native state budgeting and lookup

```blood
priv fn kv_page_bytes(g: KvGeometry, tokens: u64) -> Result<u64, EngineError> {
    let elements = checked_mul(g.kv_heads, g.head_dimension)?
    let k = checked_mul(elements, g.key_element_bytes)?
    let v = checked_mul(elements, g.value_element_bytes)?
    let token_bytes = checked_add(k, v)?
    let bytes = checked_mul(token_bytes, tokens)?
    return .Ok(checked_add(align_checked(bytes, g.alignment)?, g.metadata_bytes)?)
}
priv fn required_native_state(adapter: Adapter, positions: u64) -> Result<PhysicalBytes, EngineError> {
    let total = PhysicalBytes.zero()
    for layer in 0..adapter.layer_count() {
        match adapter.native_state_kind(layer) {
            .Kv(geometry) => {
                let retained = adapter.required_window_positions(layer, positions)?
                total.add_checked(adapter.page_bytes_including_padding(geometry, retained)?)?
            }
            .Recurrent(layout) => { total.add_checked(layout.complete_state_bytes)? }
        }
    }
    return .Ok(move total)
}
priv fn prefix_matches(entry: PrefixHandle, req: PrefixIdentity, memory: MemoryManager) -> bool {
    if entry.identity.session != req.session || entry.identity.context != req.context {
        return false
    }
    let n = entry.state.committed_count
    if n > req.tokens.len() || n > req.positions.len() { return false }
    if entry.identity.tokens.len() != n || entry.identity.positions.len() != n { return false }
    for i in 0..n {
        if entry.identity.tokens[i] != req.tokens[i] || entry.identity.positions[i] != req.positions[i] {
            return false
        }
    }
    return adapter.complete_native_checkpoint(entry.state) &&
           memory.all_read_leases_and_fences_valid(entry.state.layers)
}
pub fn longest_compatible_prefix(index: PrefixIndex, req: PrefixIdentity,
                                 mut memory: MemoryManager) -> Result<Option<PrefixHandle>, EngineError> {
    // Index only narrows candidates; exact content+identity verification is authoritative.
    let candidates = index.bounded_candidates_longest_first(req)
    for candidate in candidates {
        if prefix_matches(candidate, req, memory) {
            return .Ok(.Some(memory.retain_prefix_owner_refs(candidate)?))
        }
    }
    return .Ok(.None)
}
pub fn stage_context_step(mut tx: StepTransaction, state: SequenceState, count: u64,
                          adapter: Adapter, mut memory: MemoryManager) -> Result<ContextDelta, EngineError> {
    require(tx.base_generation == state.generation)?
    let end = checked_add(state.committed_count, count)?
    require(end <= tx.admitted_context)?
    let claim = memory.reserve_state_growth_from_admission(
        tx.admission, required_native_state(adapter, end)?, state)?
    let delta = ContextDelta.new(claim)
    for layer in 0..adapter.layer_count() {
        match adapter.native_state_kind(layer) {
            .Kv(geometry) => {
                // New pages or copy-on-write of a partial immutable prefix page.
                delta.stage_kv_checked(memory, tx, layer, geometry, state, end)?
            }
            .Recurrent(layout) => {
                delta.stage_complete_recurrent_snapshot(memory, tx, layer, layout, state)?
            }
        }
    }
    tx.register_owned_delta(delta)?  // executor must retire delta on rollback
    return .Ok(tx.delta_view())
}
pub fn plan_native_attention(state: SequenceState, adapter: Adapter, layer: u64,
                             numerical_mode: NumericalMode, profile: HardwareProfile)
                             -> Result<KernelKey, EngineError> {
    require(state.context.numerical_mode == numerical_mode)?
    return adapter.qualified_same_semantics_kernel(layer, state, profile)
}
pub fn offer_committed_prefix(mut index: PrefixIndex, commit: VerifiedCommit,
                               identity: PrefixIdentity, mut memory: MemoryManager)
                               -> Result<(), EngineError> {
    require(commit.is_executor_verified)?
    require(identity.context == commit.state.context)?
    require(identity.tokens.len() == commit.state.committed_count)?
    if !memory.optional_prefix_budget_available(commit.state) { return .Ok(()) }
    let owner = memory.retain_prefix_owner_refs(commit.state)?
    index.insert_bounded_eligible_only(identity, move owner, commit.valid_logits)?
    return .Ok(())
}
```

Recovery contract: S08 discards staged suffix or restores verified checkpoint/replays exact history. Host-tier page movement uses exact identity and completed destination fence; no stale alias or premature reclaim. S05 accounts mandatory state, then optional prefix/expert budget jointly; SSD only explicit optional cold persistence. Any quantized mode needs distinct identity, kernel qualification and measured quality. No silent truncation.

## Planned BLOOD-style test sketches (not run)

```blood
test "S14-AC01 native parity" { assert fixture.native_attention_and_state_matches_reference() }
test "S14-AC02 exact prefix" {
    assert fixture.same_tokens_positions_and_context_hit()
    assert fixture.changed_model_mode_token_template_position_and_session_miss()
}
test "S14-AC03 state boundaries" {
    assert fixture.page_tail_window_recurrent_replay_and_rejected_suffix_exact()
}
test "S14-AC04 ownership" {
    assert fixture.stale_generation_and_pending_fence_cannot_publish()
    assert fixture.pressure_cancel_preserve_committed_or_explicit_refusal()
}
test "S14-AC05 conditional tiering" {
    assert qualification.host_or_persistence_explicitly_unsupported_or_real_laptop_integrity_restart()
}
test "S14-AC06 optional precision" {
    assert fixture.cross_mode_miss_and_native_selectable()
    assert qualification.optional_precision_has_separate_quality_latency_report()
}
test "S14-AC07 actual benefit" {
    assert qualification.matched_laptop_manifest_and_context_512_2k_8k_longest()
}
```

Collect TTFT, actual reused/processed tokens, context-growth p95, peak per-pool physical bytes, state movement and recomputation, exact parity and long-context task metrics. Deferred: page size, host tier, persistence, quantization mode and fused attention selection.
