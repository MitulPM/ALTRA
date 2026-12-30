# S06 implementation sketch — CPU kernel engine

**Unimplemented BLOOD v0.0.28-inspired sketch.** [Specification S06](../specs/06-cpu-kernel-engine.md) · [PLAN v8](../PLAN.md). Syntax follows the bundled BLOOD skill where practical; engine, pool, format and SIMD adapter signatures below are hypothetical, not verified package APIs. No compilation, tests or benchmarks performed.

## Data contracts and boundaries

S03 validates tensor metadata and immutable weight bytes; S04 owns numerical semantics and routing; S05 validates ID/generation and owns ref/fence retirement. S08 alone handles `StepTransaction` commit/rollback and publish. A CPU kernel only writes tentative output, never directly mutates model state or emits tokens.

```blood
pub struct CpuShape {
    pub m: u64
    pub n: u64
    pub k: u64
    pub input_stride: u64
    pub output_stride: u64
    pub activation_type: ScalarType
    pub weight_layout: LayoutVersion
}

pub struct CpuKernelEntry {
    pub key: KernelKey
    pub required_isa: IsaSet
    pub accumulator: NumericalPolicy
    pub scratch_formula: ScratchFormula
    pub operation: KernelFunction
    pub profile_id: Option<u64>
}

pub struct CpuCall {
    pub identity: ModelIdentity
    pub weight_desc: TensorDesc
    pub source: WeightRef
    pub input: MemoryLease
    pub output: MemoryLease
    pub scratch: MemoryLease
    pub shape: CpuShape
    pub numerics: NumericalPolicy
    pub worker_limit: u64
    pub cancel: CancelFlag
}

pub struct CpuCompletion {
    pub output_generation: u64
    pub fence: Fence
    pub trace: TraceRecord
}
```

Actual mixed GGUF tensor block descriptor selects each exact format; Q4_K_M file name is not a universal format. Registry declares shape legality, alignment/tail, scratch, required ISA **and OS vector support**, numerics and calibrated cost. S05 retains immutable input and exclusive tentative output leases across worker lifetime.

## Reference and packed SIMD math

```blood
priv fn validate(call: CpuCall, entry: CpuKernelEntry, mut manager: MemoryManager)
    -> ValidatedCpuCall fails { EngineError } {
    if call.identity != call.source.identity { fail .WrongIdentity }
    check_tensor_extent_and_strides(call.weight_desc, call.source, call.shape)?
    check_shape_numerics_isa(entry, call.shape, call.numerics)?
    // Read and exclusive write references remain alive through completion fence.
    let bound = manager.retain_cpu_views(call.source, call.input, call.output, call.scratch)?
    check_alias_and_range_contract(bound, call.shape)?
    return validated_call(call, move bound)
}

priv fn scalar_dot(weights: [u8], activation: [f32], desc: TensorDesc,
                   policy: NumericalPolicy) -> f32 fails { EngineError } {
    let accum = policy.reference_accumulator()
    for block in validated_format_blocks(weights, desc)? {
        let decoded = reference_decode_exact_format(block, desc.format)?
        let n: u64 = valid_element_count(block, activation.len())?
        for j in 0..n {
            accum.add_mul(decoded[j], activation[block.start + j], policy)?
        }
    }
    return accum.finalize(policy)
}

priv fn packed_dot(weights: [u8], activation: [f32], entry: CpuKernelEntry,
                   desc: TensorDesc) -> f32 fails { EngineError } {
    let accum = qualified_vector_accumulator(entry)?
    for block in validated_format_blocks(weights, desc)? {
        // Hypothetical native adapter; exact format scale/min/zero-point, safe tail loads.
        let packed = load_packed_valid_block(block)?
        let active = load_only_valid_lanes(activation, block)?
        accum.fused_unpack_scale_dot(packed, active, entry)?
        accum.verify_or_widen_checked()?
    }
    return accum.finalize_qualified_reduction(entry.accumulator)
}
```

Reference accumulator/order derives from S04 and independently verified format math, not a post-test convenience. SIMD lanes and final reductions must meet predefined numeric tolerance, tails and bounds. Never load beyond actual tensor or materialize entire dequantized weight matrix. If activation quantization changes, create distinct numerical mode; don't treat equivalent weight name as accuracy proof.

## Dispatch and worker ownership

```blood
priv fn select(call: CpuCall, registry: KernelRegistry, profile: HardwareProfile)
    -> CpuKernelEntry fails { EngineError } {
    let legal = registry.legal_cpu_entries(call.shape, call.weight_desc, call.numerics, profile)?
    let reference = legal.reference_entry()?
    if profile.is_stale() { return reference }
    return profile.cheapest_qualified_cpu(legal) ?? reference
}

pub fn submit_cpu(call: CpuCall, profile: HardwareProfile, registry: KernelRegistry,
                  mut manager: MemoryManager, mut pool: WorkerPool)
    -> Result<CpuCompletion, EngineError> {
    return try {
        let chosen = select(call, registry, profile)?
        let verified = validate(call, chosen, mut manager)?
        let workers = std.num.min(call.worker_limit, profile.qualified_cpu_workers())
        if workers == 0 { fail .NoWorkerCapacity }
        let ranges = partition_disjoint_output_rows(call.shape.m, workers, pool.bound())?
        let fence = manager.create_pending_fence(verified.retire_handles)?
        // Submission owns validated views; noncapturing workers use disjoint rows and scratch.
        pool.submit_owned_ranges(move verified, move ranges, chosen, fence, call.cancel)?
        .{ output_generation: call.output.generation, fence: fence,
           trace: queued_cpu_trace(call, chosen, workers, fence) }
    }
}
```

Worker pool abstract contract: no duplicate writable rows; private scratch, cancel between safe row boundaries, report checked errors. If submission or worker fails, no ambiguous pending fence freed; drain/cancel or quarantine owned references and notify S08. Keep retired buffers until all references and fence completions proven. Thread choices use actual calibration (physical cores/SMT/bandwidth, simultaneous GPU/copy contention). For larger token/group shapes, registry chooses blocked GEMM at measured crossover; reuse packed weight tiles across tokens, grouped only by exact routes, maintain output ordering. Compare direct layout vs optional transformed packing keyed by identity/tensor/format/ISA/layout/kernel build and S05 admission. Keep unfused and scalar fallback; exact precision changes get separate quality gate.

## Integration

S08 dispatches only validated registry entries. S09 invokes same CPU experts and native route outputs, no approximate variant. S02 calibrates keys, workers and concurrent-resource costs; S10 consumes qualified IDs. `BenchmarkManifest` binds exact model, quant, build and actual hardware; trace kernel ID, shape, workers, weight bytes, scratch, fence and duration without prompt content. No actual acceleration is implied by a sketch.

## Intended tests mapped to acceptance (not run)

| ID | Planned assertion |
|---|---|
| S06-AC01 | Registry covers required chosen-model formats/shapes; unsupported ISA, OS vector state, stride or kernel explicitly falls back or errors before native launch. |
| S06-AC02 | Independent packed decoder/dot fixtures for mixed formats, extreme scales, signs, alignment, vector tails, overflow; compare frozen tolerance. |
| S06-AC03 | Actual CPU-only generation/logits/greedy/task quality against S04 matched reference; synthetic microkernel not accepted as end-to-end. |
| S06-AC04 | Cancel between rows, failed worker submission, repeated requests, stale lease injection; no partial commit or reuse before fence/reference completion. |
| S06-AC05 | Repeated matched calibration vs held-out evaluation: scalar/SIMD, worker choices, direct/packed and fusion on/off; memory, bandwidth and valid token latency. |
| S06-AC06 | CPU-only baseline remains selectable/documented; cloud CPU evidence separate from actual laptop. |
