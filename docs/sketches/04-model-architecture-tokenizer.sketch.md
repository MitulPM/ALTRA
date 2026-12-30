# S04 — Model architecture and tokenizer implementation sketch

**Reference:** [S04](../specs/04-model-architecture-tokenizer.md) · [Plan v8](../PLAN.md). **Design only:** BLOOD v0.0.28-style pseudocode; no compilation or actual model execution. Tokenizer, template, math and executor adapters are hypothetical. The candidate family is contingent on the pinned artifact and upstream source.

## Architecture and execution identity

```blood
pub struct ArchitectureDesc {
    pub adapter_id: Digest
    pub context_limit: u64
    pub layers: Vec<LayerDesc>
    pub embedding: WeightBinding
    pub output_head: WeightBinding
    pub vocabulary_size: u64
    pub state_slots: Vec<StateSlotDesc>
    pub operator_contracts: Vec<OperatorContract>
    pub routing: Option<RoutingContract>
    pub numerical_mode: NumericalMode
}
pub struct TokenizerSpec {
    pub identity: Digest
    pub vocabulary_size: u64
    pub config: TokenizerConfig
    pub special: SpecialTokenPolicy
    pub template: TemplateSpec
    pub template_identity: Digest
}
pub struct NativeSequenceState {
    pub model: ModelIdentity
    pub session_id: SessionId
    pub revision: u64
    pub committed_position: u64
    pub token_ids: Vec<u64>
    pub native_slots: Vec<StateHandle>
    pub sampler: SamplerState
}
pub struct RouterOutput {
    pub token_position: u64
    pub layer: u64
    pub expert_ids: Vec<u64>
    pub combine_weights: Vec<f32>
}
pub fn bind_architecture(mut model: LoadedModel, pinned: ReferenceArchitecture,
    numerical_mode: NumericalMode) -> Result<ArchitectureDesc, EngineError> {
    if model.identity.architecture_id != pinned.architecture_id {
        return .Err(.UnsupportedArchitecture)
    }
    let config = verify_required_metadata(model.metadata, pinned)?
    let desc = build_exact_layer_sequence(config, model.tensors, pinned)?
    for op in desc.operator_contracts {
        validate_tensor_binding_layout_shape(model.tensors, op)?
        require_supported_reference_operator(op)?
    }
    verify_native_state_semantics(desc, pinned)?
    verify_numeric_mode(numerical_mode, pinned)?
    let tok = validated_tokenizer(model.metadata, pinned)?
    // Finalize identity before S03 publishes real execution WeightRefs.
    finalize_model_execution_identity(mut model, desc.adapter_id,
        tok.identity, tok.template_identity, numerical_mode)?
    .Ok(desc)
}
pub fn encode_prompt(tok: TokenizerSpec, input: [ChatMessage])
    -> Result<Vec<u64>, EngineError> {
    validate_supported_template(tok.template)?
    let rendered = render_bounded_pinned_template(tok.template, input)?
    let ids = tokenizer_adapter.encode_exact(tok.config, rendered, tok.special)?
    for id in ids {
        if id >= tok.vocabulary_size { return .Err(.InvalidToken) }
    }
    validate_exact_special_token_policy(ids, tok.special)?
    .Ok(ids)
}
```

Layer order, dimensions, normalization epsilon, masks/position encoding, attention/convolution/recurrent state, activations, exact router and combine policies, tied weights and logits derive from the pinned reference. Do not guess LFM2.5 model constants: short-convolution plus grouped attention and MoE families require their own exact state/operator contracts. Tokenizer/template identity is hashed independently; special token policy must distinguish literal content and template tokens.

## Native reference graph and exact greedy path

```blood
priv fn route_exact(x: TensorView, layer: LayerDesc, contract: RoutingContract,
    lease: MemoryLease, position: u64) -> Result<RouterOutput, EngineError> {
    let raw = reference_router_score(x, layer.router_weight, contract, lease)?
    let scores = apply_native_router_transform(raw, contract)?
    let selected = native_top_k_with_reference_tie_rule(scores, contract.top_k)?
    let weights = native_combine_weight_rule(scores, selected, contract)?
    .Ok(RouterOutput {
        token_position: position
        layer: layer.id
        expert_ids: selected
        combine_weights: weights
    })
}
pub fn reference_layer(mut candidate: CandidateState, x: TensorView,
    layer: LayerDesc, lease: MemoryLease, position: u64)
    -> Result<TensorHandle, EngineError> {
    let hidden = reference_norm(x, layer.norm, lease)?
    let mixed = match layer.sequence_mixer {
        .Attention(a) => exact_attention_and_update_candidate(mut candidate,
            hidden, a, position, lease)
        .ShortConvolution(c) => exact_conv_and_update_candidate(mut candidate,
            hidden, c, position, lease)
        .NativeRecurrent(r) => exact_recurrent_and_update_candidate(mut candidate,
            hidden, r, position, lease)
    }?
    let residual = reference_native_residual(x, mixed, layer)?
    if layer.feedforward is .Moe(moe) {
        let route = route_exact(residual, layer, moe.routing, lease, position)?
        let parts: Vec<ExpertContribution> = []
        for i in 0..route.expert_ids.len() {
            let id = route.expert_ids[i]
            let y = reference_expert(residual, moe.expert(id), lease)?
            parts.push(contribution(id, route.combine_weights[i], y))
        }
        return native_merge_all_experts_and_shared_paths(parts, residual, moe, lease)
    }
    reference_dense_feedforward(residual, layer.feedforward, lease)
}
pub fn build_reference_step(desc: ArchitectureDesc, token: u64, position: u64,
    candidate: CandidateState) -> Result<ExecutionPlan, EngineError> {
    if token >= desc.vocabulary_size || position >= desc.context_limit {
        return .Err(.InvalidTokenOrContext)
    }
    // Logical operations are exact; executor owns mutation, placement and commit.
    logical_embedding_native_layers_and_output_plan(desc, token, position, candidate)
}
pub fn generate_greedy(mut executor: Executor, model: LoadedModel,
    desc: ArchitectureDesc, tok: TokenizerSpec, prompt: [ChatMessage],
    max_new: u64, cancel: Cancellation) -> Result<GenerationReceipt, EngineError> {
    let ids = encode_prompt(tok, prompt)?
    let end = checked_add_u64(ids.len(), max_new)?
    if end > desc.context_limit { return .Err(.ContextRefused) }
    executor.admit_context(model.identity, end)?
    executor.prefill_reference_atomic(ids, cancel)?
    let out: Vec<u64> = []
    while out.len() < max_new {
        if cancel.requested() { return .Err(.Cancelled) }
        let logits = executor.committed_logits_view()?
        let token = greedy_argmax_with_reference_tie_rule(logits)?
        let plan = executor.prepare_reference_plan(desc, token)?
        // S08 alone opens/commits/rolls back StepTransaction including state,
        // token/position, and sampler authority; no candidate is published here.
        let committed = executor.execute_and_commit_step(plan, cancel)?
        out.push(committed.token_id)
        if is_eos(committed.token_id, tok.special) { break }
    }
    .Ok(receipt_from_committed_tokens(out))
}
```

The first generated token uses logits from successful prefill. Each next published token is associated with a successful commit and correct native state update; if native terminal semantics require a different finalization, the pinned adapter must explicitly encode it. Optimized S06–S10 scheduling never changes router selections, weights, order-sensitive reductions or state semantics. S04 only emits logical plans and writes isolated candidate state under executor authority. The initial scalar reference runner is a minimal S08-compatible execution/transaction boundary, not a dependency on the full optimizer. Establish tolerances against reference before measuring optimized kernels; exact packed math, reference F32 and optimized reductions have separately declared numeric contracts.

## Intended tests (not executed)

```blood
test "S04-AC01 exact architecture contract" {
    assert selected_artifact_tensor_inventory_matches_pinned_reference()
    assert wrong_layer_shape_or_architecture_or_state_slot_rejected()
}
test "S04-AC02 tokenizer and template parity" {
    for c in unicode_code_whitespace_special_and_multiturn_cases() {
        assert fixture_token_ids(c) == pinned_reference_token_ids(c)
    }
    assert no_duplicate_bos_and_eos()
}
test "S04-AC03 mathematical and routing parity" {
    assert deterministic_operator_fixtures_match()
    assert native_router_ids_and_original_weights_match_reference()
    assert all_selected_and_shared_experts_contribute()
    assert planned_real_logit_tolerance_declared_before_optimization()
}
test "S04-AC04 genuine CPU generation qualification pending" {
    assert future_real_checkpoint_run_requires_verified_eos_and_token_budget()
    assert speculation_disabled_for_reference_baseline()
}
test "S04-AC05 failed step preserves committed state" {
    assert cancelled_or_failed_execution_publishes_no_candidate()
    assert state_identity_mismatch_or_context_overflow_refused()
}
test "S04-AC06 optimized CPU quality verification pending" {
    assert future_quality_gate_compares_reference_scalar_optimized_and_competitor()
    assert synthetic_fixture_and_real_run_evidence_are_distinct()
}
```

**Sequence:** pin actual architecture/reference → tokenizer and tiny numerical/state fixtures → selected checkpoint reference CPU prefill and generation → S06 optimized CPU with identical semantics → S08 optimized graph and S09 GPU/hybrid. S04-AC04/06 require actual inference and remain pending.
