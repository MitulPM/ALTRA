# S15 — Adaptive speculative decoding: draft BLOOD implementation

Source: [S15 specification](../specs/15-speculative-decoding.md), [plan v8](../PLAN.md).
Planning-only BLOOD v0.0.28-inspired pseudocode; unverified draft adapters, not compilable code. No build, model load, tests or benchmark.

## Records and policy

```blood
pub enum DraftMethod { Off, Lookup, NativeMtp, SeparateModel }
pub enum VerifyMode { Greedy, QualifiedRejectionSampling }
pub struct DraftProposal {
    pub method: DraftMethod
    pub identity: Digest
    pub target_model: ModelIdentity
    pub base_generation: Generation
    pub history_identity: Digest
    pub tokens: Vec<TokenId>
    pub sampled_laws: Vec<Distribution>
    pub verification_mode: VerifyMode
    pub workspace: PhysicalBytes
}
pub struct VerificationResult {
    pub accepted_draft_count: u64
    pub attempted_draft_count: u64
    pub valid_tokens: Vec<TokenId>
    pub commit: VerifiedCommit
    pub rollback_receipt: Option<RollbackReceipt>
    pub timing: TraceRecord
}
pub struct CandidateCost {
    pub method: DraftMethod
    pub depth: u64
    pub expected_committed: f64
    pub unhidden_ms: f64
    pub workspace: PhysicalBytes
    pub expected_expert_union: u64
}
pub struct SpecPolicy {
    pub mode: VerifyMode
    pub method: DraftMethod
    pub max_depth: u64
    pub fixed_depth: Option<u64>
    priv enabled_methods: Vec<DraftMethod>
}
```

S14 exposes exact checkpoints/rollback-compatible state and S08 owns StepTransaction commit/rollback. S05 owns all model/scratch leases and retires only after refs and fences. S15 returns target-verified choices, never emits uncommitted draft output.

## Draft choice and verification

```blood
priv fn choose_candidate(policy: SpecPolicy, state: SequenceState, snapshot: BudgetSnapshot,
                          profile: HardwareProfile, remain: u64) -> Result<CandidateCost, EngineError> {
    let base = estimate_regular_decode(state, profile)
    if policy.method == .Off || remain == 0 || snapshot.pressure_high { return .Ok(base) }
    let best = base
    for method in policy.enabled_methods {
        for depth in 1..checked_add(min(policy.max_depth, remain), 1)? {
            if !qualified_method_for_target(method, policy.mode, state) { continue }
            let cost = estimate_candidate(method, depth, state, profile)?
            if cost.expected_committed <= 0 || !finite_cost(cost) { continue }
            if !workspace_fits_without_evicting_required_state(cost.workspace, snapshot) { continue }
            if cost.unhidden_ms / cost.expected_committed + measured_hysteresis_ms() <
               best.unhidden_ms / best.expected_committed {
                best = cost
            }
        }
    }
    return .Ok(best)
}
priv fn draw_proposal(candidate: CandidateCost, state: SequenceState, budget: u64)
    -> Result<DraftProposal, EngineError> {
    let p = match candidate.method {
        .Lookup => bounded_exact_history_lookup(state, candidate.depth, budget)?
        .NativeMtp => qualified_native_draft(state, candidate.depth, budget)?
        .SeparateModel => qualified_license_compatible_draft(state, candidate.depth, budget)?
        .Off => empty_proposal(state)
    }
    require(p.base_generation == state.generation && p.target_model == state.context.model)?
    require(p.history_identity == exact_history_identity(state))?
    return .Ok(move p)
}
priv fn residual_law(p: Distribution, q: Distribution) -> Result<Distribution, EngineError> {
    require(p.domain == q.domain && normalized_finite(p) && normalized_finite(q))?
    let positive = Vec.with_capacity<f64>(p.values.len())
    let mass: f64 = 0
    for i in 0..p.values.len() {
        let v = std.num.max(0.0, p.values[i] - q.values[i])
        positive.push(v)
        mass += v
    }
    // A numerically impossible rejection or invalid residual disables method; never improvise.
    require(mass > 0 && finite(mass))?
    return .Ok(normalize_checked(move positive, mass)?)
}
priv fn verify_choice(proposal: DraftProposal, i: u64, target: Distribution,
                      mut rng: QualifiedSampler) -> Result<Choice, EngineError> {
    let x = proposal.tokens[i]
    if proposal.verification_mode == .Greedy {
        let y = target.argmax_declared_tie()
        return .Ok(if y == x { .Accept(x) } else { .RejectEmit(y) })
    }
    require(qualified_proposal_density_algorithm(proposal.method))?
    let q = proposal.sampled_laws[i]
    require(normalized_finite(target) && normalized_finite(q) && q.domain == target.domain)?
    require(q.probability(x)? > 0)?
    let prob = std.num.min(1.0, target.probability(x)? / q.probability(x)?)
    if rng.uniform_unit() < prob { return .Ok(.Accept(x)) }
    return .Ok(.RejectEmit(rng.sample(residual_law(target, q)?)?))
}
pub fn decode_step(state: SequenceState, policy: SpecPolicy, remain: u64,
                   mut executor: Executor, mut memory: MemoryManager)
                   -> Result<VerificationResult, EngineError> {
    let candidate = choose_candidate(policy, state, memory.fresh_snapshot(), profile(), remain)?
    if candidate.method == .Off { return executor.regular_verified_step(state, remain) }
    let proposal = draw_proposal(candidate, state, remain)?
    if proposal.tokens.is_empty() { return executor.regular_verified_step(state, remain) }
    let request = build_verification_request(state, proposal, candidate)?
    // S08 owns transaction; callback consumes target laws conditioned on accepted prefix.
    return executor.execute_verified_transaction(request, verify_proposal_callback)
}
priv fn verify_proposal_callback(mut staged: TargetVerification, proposal: DraftProposal,
                                 remain: u64, mut rng: QualifiedSampler)
                                 -> Result<CommitIntent, EngineError> {
    let valid = Vec.with_capacity<TokenId>(remaining_bounded(remain))
    let accepted: u64 = 0
    for i in 0..proposal.tokens.len() {
        if valid.len() == remain || ended_at_eos(valid) { break }
        let law = staged.native_target_law_at(i, valid)? // causal state, never independent tokens
        match verify_choice(proposal, i, law, mut rng)? {
            .Accept(token) => { valid.push(token)
                               accepted += 1 }
            .RejectEmit(token) => { valid.push(token)
                                   return .Ok(staged.intent_discard_tail_and_advance_or_mark_pending(move valid, accepted)?) }
        }
    }
    if accepted == proposal.tokens.len() && valid.len() < remain && !ended_at_eos(valid) {
        if staged.exact_bonus_law_available() {
            valid.push(staged.sample_bonus_according_to_mode(mut rng)?)
        }
    }
    return .Ok(staged.intent_discard_tail_and_advance_or_mark_pending(move valid, accepted)?)
}
```

All probability transforms/conditionals must match the actual proposal law and target sampler. Draft suggestions from deterministic lookup remain greedy-only until a compatible stochastic law is proven. Rejected suffix and correction/bonus state handled by verified replay/pending-token contract; RNG cannot be indiscriminately rewound. Failed callback returns explicit error and executor resolves transaction before target-only retry.

## Planned BLOOD-style tests (not run)

```blood
test "S15-AC01 greedy exactness" {
    assert fixture.first_late_all_accept_empty_proposal_eos_length_match_target()
}
test "S15-AC02 sampling correctness" {
    assert qualification.stochastic_explicitly_unsupported_or_proven_laws()
    assert fixture.finite_distribution_support_zero_residual_and_empirical_target_match()
}
test "S15-AC03 rollback" {
    assert fixture.rejected_tail_recurrent_rng_cancel_restart_leave_committed_semantics()
}
test "S15-AC04 resource pressure" {
    assert fixture.low_memory_or_expensive_cold_expert_union_reduces_depth_or_disables()
    assert fixture.native_target_routes_unchanged_and_draft_lease_bounded()
}
test "S15-AC05 matched performance" {
    assert qualification.real_laptop_no_spec_fixed_depth_adaptive_compare_valid_tokens()
}
test "S15-AC06 provenance" {
    assert fixture.feature_off_and_supported_methods_identified()
    assert qualification.no_synthetic_acceptance_or_cloud_gpu_qualification_claim()
}
```

Measure valid output throughput, p95 emission gap, actual accepted positions, expert union, memory, rollback cost and quality. Separate synthetic overhead diagnostics from actual generation. Advance from lookup to native MTP and only then compatible extra draft when measured.
