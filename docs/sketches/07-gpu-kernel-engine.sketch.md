# S07 implementation sketch — GPU kernel engine

**Unimplemented BLOOD v0.0.28-inspired sketch.** [Specification S07](../specs/07-gpu-kernel-engine.md) · [PLAN v8](../PLAN.md). Uses bundled BLOOD syntax conventions, but native SDK/FFI, kernel adapter and manager calls are hypothetical. No compilation, GPU access, tests or benchmarks performed.

## Checked native boundaries

S02 provides real device/driver profile; S03/S04 define validated tensors and operator semantics. S05 owns physical allocation, lease ID/generation, refs/fences and accounting. S08 alone owns committed `StepTransaction` state and token publication. Qualify exactly one actual laptop GPU/backend; CPU-only fallback remains independent. No CUDA/Vulkan/HIP portability promised.

```blood
pub struct GpuCapabilities {
    pub device_id: DeviceID
    pub backend: BackendID
    pub driver_build: str
    pub native_arch: str
    pub supported_ops: OpSet
    pub memory_topology: MemoryTopology
    pub compiler_abi: AbiVersion
}

pub struct GpuKernelEntry {
    pub key: KernelKey
    pub layout_version: u64
    pub numerical_policy: NumericalPolicy
    pub scratch_formula: ScratchFormula
    pub capture_eligible: bool
}

pub struct GpuRequest {
    pub identity: ModelIdentity
    pub kernel_key: KernelKey
    pub shape: WorkShape
    pub weight_desc: TensorDesc
    pub reads: Vec<MemoryLease>
    pub writes: Vec<MemoryLease>
    pub scratch: MemoryLease
    pub waits: Vec<Fence>
    pub stream_id: u64
}

pub struct CopyRequest {
    pub source: MemoryLease
    pub destination: MemoryLease
    pub source_offset: u64
    pub destination_offset: u64
    pub byte_count: u64
    pub waits: Vec<Fence>
    pub direction: CopyDirection
    pub queue_id: u64
}

pub struct GpuCompletion {
    pub fence: Fence
    pub device_epoch: u64
    pub output_generations: Vec<u64>
    pub trace: TraceRecord
}
```

Native interfaces expose opaque handles only after qualified ABI, device identity and ownership checks. Use native calls below as abstract operations to be selected after real hardware availability and license verification. No unsupported pointers exposed to planner.

## Async transfer and launch

```blood
pub fn open_gpu(profile: HardwareProfile) -> Result<GpuBackend, EngineError> {
    return try {
        let caps = discover_actual_device_and_driver(profile)?
        require_qualified_device_abi_and_license(caps, profile)?
        new_backend(caps)
    }
}

pub fn enqueue_copy(req: CopyRequest, mut backend: GpuBackend,
                    mut manager: MemoryManager) -> Result<GpuCompletion, EngineError> {
    return try {
        if req.byte_count == 0 { fail .BadCopyExtent }
        let views = manager.retain_copy_views(req.source, req.destination)?
        check_bounds_without_overflow(views, req.source_offset, req.destination_offset, req.byte_count)?
        check_copy_direction_and_alias(views, req.direction)?
        backend.validate_waits_queue_and_epoch(req.waits, req.queue_id)?
        manager.require_staging_reservation(req.byte_count)?
        let fence = manager.create_pending_fence(views.retire_handles)?
        // Native submission owns references until event completion or proved-safe teardown.
        backend.enqueue_checked_copy(move views, req, fence)?
        completion_for_copy(req, fence, backend.epoch)
    }
}

pub fn enqueue_kernel(req: GpuRequest, mut backend: GpuBackend,
                      mut manager: MemoryManager, registry: KernelRegistry)
    -> Result<GpuCompletion, EngineError> {
    return try {
        let entry = registry.qualified_gpu_entry(req.kernel_key, backend.caps, req.shape)?
        check_identity_policy_and_scratch(req, entry)?
        let views = manager.retain_kernel_views(req.reads, req.writes, req.scratch)?
        check_extents_strides_alignment_alias(views, req.shape)?
        backend.validate_waits_queue_and_epoch(req.waits, req.stream_id)?
        let fence = manager.create_pending_fence(views.retire_handles)?
        backend.enqueue_checked_kernel(move views, req, entry, fence)?
        completion_for_kernel(req, fence, backend.epoch)
    }
}
```

Backend abstract submit calls queue dependency event waits, native copy/launch then record completion event. If any SDK error occurs, distinguish not submitted, known pending or invalid device; return failure with owned references/event status still tracked. A recorded event isn't completed. Manager retires only after known fences and refs, or device teardown proof. Never guess stale device pointers are safe.

## Packed kernel shape and memory policy

```blood
priv fn packed_output_tile(tile: OutputTile, inputs: DeviceViews,
                           entry: GpuKernelEntry) fails { EngineError } {
    let accum = native_qualified_accumulator(entry)?
    for block in validated_weight_blocks(tile, inputs)? {
        let packed = native_load_packed_valid_extent(block)?
        let active = native_load_activation_valid_lanes(inputs, tile, block)?
        accum.native_fused_unpack_scaled_dot(packed, active, entry)?
    }
    let output = accum.finalize_qualified_reduction(entry)?
    native_store_disjoint_valid_output(tile, output)?
}
```

Above is the intended tile logic, not an actual native GPU shader. Prefill variant tests tiled GEMM, shared/local tile staging with required native barriers and correct tails; tensor-core path only when format and architecture support it. Mixed Q4_K_M tensors use actual format decoder. Avoid fully expanded weights, retain intermediates device-local, copy only needed outputs or control. S05 bounds staging and charges pinned/VRAM/shared allocations; UMA topology separate. Compare serial vs event-based overlap; actual timestamps required.

## Kernel cache and failure

```blood
priv fn binary_key(entry: GpuKernelEntry, caps: GpuCapabilities, model: ModelIdentity)
    -> KernelBinaryKey {
    return make_binary_identity(entry.key, entry.layout_version, caps, model)
}

pub fn invalidate_backend(mut backend: GpuBackend, mut manager: MemoryManager)
    -> Result<(), EngineError> {
    return try {
        backend.stop_new_submissions()
        if backend.can_prove_pending_events() {
            backend.drain_known_pending()?
        } else {
            manager.invalidate_device_epoch(backend.epoch)
            backend.supported_device_teardown()?
        }
        manager.retire_only_proved_safe()
    }
}
```

Validate cached native binary metadata and content-integrity using approved qualified mechanism; key driver/architecture/compiler ABI/model execution/layout and build version. Corrupt/stale cache is discarded; no unchecked load, no cryptographic claims for unaudited library. S08 captures ordinary stable execution later, not required. On failed GPU step, executor discards tentative attempt and can re-admit CPU-only from compatible committed state. S02 profiles actual copy/kernel shapes independently and concurrently, S09 requests bounded lanes, S10 consumes profile data; `BenchmarkManifest` pins actual hardware/build. Trace device/stream event, bytes, memory and fence outcomes; no private prompts.

## Intended tests mapped to acceptance (not run)

| ID | Planned assertion |
|---|---|
| S07-AC01 | Actual laptop GPU pinned backend ABI: allocate, copy, known kernel, result, release. Unsupported device/driver explicit; license review. |
| S07-AC02 | Invalid range, stale lease, wrong epoch, failed enqueue and corrupted/mismatched native cache; no buffer reused before safe fence/teardown. |
| S07-AC03 | Packed/native format operator vectors then actual chosen-model output/logits/greedy parity at frozen numerical settings. |
| S07-AC04 | Resident fit and bounded streamed path on real laptop; correct RAM/VRAM/staging accounting and measured actual overlap or negative result. |
| S07-AC05 | Inject cancellation, allocation/transfer/device failure; S08 publishes only committed tokens, CPU re-admission from valid state or explicit request failure. |
| S07-AC06 | Matched shape/transfer and token-latency ablations, actual hardware and driver identified; no simulated GPU evidence counted. |
