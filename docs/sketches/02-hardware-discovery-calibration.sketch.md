# S02 — Hardware discovery and calibration implementation sketch

**Reference:** [S02](../specs/02-hardware-discovery-calibration.md) · [Plan v8](../PLAN.md). **Design only:** BLOOD v0.0.28-style pseudocode, not compiled. Linux, GPU, storage and sensor adapters are hypothetical; no hardware measurements were taken.

## Discovery and profile

```blood
pub enum MemoryTopology {
    HostOnly
    Discrete { host_pool: PoolId, device_pool: PoolId }
    Shared { physical_pool: PoolId, device_cap: Option<u64> }
}
pub struct HardwareProfile {
    pub identity: HardwareIdentity
    pub cpu: CpuCapabilities
    pub allowed_affinity: Vec<u64>
    pub devices: Vec<DeviceCapabilities>
    pub pools: Vec<PhysicalPoolDescriptor>
    pub topology: MemoryTopology
    pub sensors: SensorAvailability
    pub driver_fingerprint: Digest
    pub environment_fingerprint: Digest
    pub observations: PressureObservation
}
pub struct CalibrationKey {
    pub hardware_identity: HardwareIdentity
    pub driver_fingerprint: Digest
    pub engine_revision: Digest
    pub kernel: KernelKey
    pub model: ModelIdentity
    pub active_experts: u64
    pub workers: u64
    pub concurrency: ConcurrencyMode
}
pub struct CalibrationSample {
    pub begin_ns: u64
    pub end_ns: u64
    pub completed_bytes: Option<u64>
    pub actual_operations: Option<u64>
    pub environment: PressureObservation
    pub device_completion_witness: Option<DeviceCompletion>
    pub valid: bool
}
pub struct CostProfile {
    pub key: CalibrationKey
    pub status: ProfileStatus
    pub samples: Vec<CalibrationSample>
    pub median_ns: Option<u64>
    pub p95_ns: Option<u64>
    pub applicability: ProfileBounds
    pub uncertainty: Option<f64>
    pub captured_at: u64
}
pub fn discover() -> Result<HardwareProfile, EngineError> {
    let cpu = linux_adapter.cpuid_and_os_enabled_vector_state()?
    let affinity = linux_adapter.effective_affinity_and_cgroup_limits()?
    let pools = linux_adapter.host_capacity_observation(affinity)?
    let selected = gpu_adapter.probe_optional_qualified_backend()
    let devices: Vec<DeviceCapabilities> = []
    let topology: MemoryTopology = .HostOnly
    if selected is .Ok(.Some(gpu)) {
        // A device descriptor alone is not proof: validate usable access and topology.
        if gpu.access_completed && gpu.backend_qualified {
            devices.push(gpu.capabilities)
            topology = classify_using_verified_topology(gpu, pools)?
        }
    }
    let sensors = sensor_adapter.discover_read_only()
    .Ok(profile_from_verified_observations(cpu, affinity, devices, pools,
        topology, sensors, linux_adapter.fingerprint()))
}
priv fn admit_profile(profile: CostProfile, desired: CalibrationKey,
    available: BudgetSnapshot) -> Result<CostEstimate, EngineError> {
    if !exact_profile_identity_matches(profile, desired) { return .Err(.StaleProfile) }
    if !contains_tested_bounds(profile.applicability, desired) {
        return .Err(.UnqualifiedCalibration)
    }
    if profile.status != .Qualified { return .Err(.UnqualifiedCalibration) }
    if !budget_allows_kernel(available, desired.kernel) { return .Err(.MemoryPressure) }
    estimate_from_measured_samples(profile, desired)
}
```

Use physical-pool identity to deduplicate UMA. CPU-only fallback retains a valid CPU profile when GPU access fails. Missing clocks, temperatures, energy or capacity metrics are explicit Option.None. Driver fingerprint, engine/kernel revision, artifact hash, phase, format, layout, shape, ISA/backend and batch all participate in qualification.

## Bounded calibration and runtime observations

```blood
pub fn calibrate(profile: HardwareProfile, request: CalibrationRequest,
    budget: BudgetSnapshot, cancel: Cancellation)
    -> Result<Vec<CostProfile>, EngineError> {
    let cases = enumerate_bounded_legal_cases(profile, request)
    let results: Vec<CostProfile> = []
    for case in cases {
        if cancel.requested() { return .Err(.Cancelled) }
        if !calibration_admissible(case, budget) {
            results.push(unqualified_profile(case, .MemoryPressure))
            continue
        }
        let lease = memory.reserve_calibration(case.required_bytes, budget)?
        let warmup = execute_and_wait_warmups(case, lease, cancel)
        let samples: Vec<CalibrationSample> = []
        if warmup.is_ok() {
            for i in 0..request.repetitions {
                if cancel.requested() || !safe_pressure_and_time_left(request) { break }
                let before = sensor_adapter.sample_optional()
                let t0 = clock_adapter.monotonic_ns()
                let receipt = run_completed_calibration_case(case, lease, cancel)
                let t1 = clock_adapter.monotonic_ns()
                let after = sensor_adapter.sample_optional()
                samples.push(record_sample(t0, t1, receipt, before, after))
                if receipt.is_err() { break }
            }
        }
        memory.retire_after_witnesses(move lease)?
        results.push(classify_and_summarize_samples(case, move samples, request))
    }
    .Ok(move results)
}
priv fn run_completed_calibration_case(case: CalibrationCase,
    lease: MemoryLease, cancel: Cancellation) -> Result<CalibrationReceipt, EngineError> {
    match case.mode {
        .CpuOnly => cpu_adapter.execute_and_join_workers(case, lease, cancel)
        .GpuOnly => gpu_adapter.dispatch_and_wait_completed(case, lease, cancel)
        .CopyOnly => gpu_adapter.copy_and_wait_completed(case, lease, cancel)
        .Joint => {
            let start = concurrency_adapter.new_barrier(case.required_lanes)?
            let cpu = cpu_adapter.submit_at_barrier(case, lease, start)
            let gpu = gpu_adapter.submit_at_barrier(case, lease, start)
            let copy = gpu_adapter.submit_copy_if_legal(case, lease, start)
            concurrency_adapter.release(start)?
            concurrency_adapter.await_all_completed(cpu, gpu, copy, cancel)
        }
        .Storage => storage_adapter.read_bounded_spans(case, lease)
    }
}
priv fn estimate_transfer_ns(profile: CostProfile, bytes: u64) -> Option<u64> {
    // The calibrated curve stores size classes and simultaneous-load state.
    if !within_measured_size_range(profile, bytes) { return .None }
    interpolate_neighbor_measured_transfer_times(profile, bytes)
}
pub fn observe_runtime(mut state: ProfileRuntime, now_ns: u64) {
    if now_ns < state.next_sample_ns { return }
    let observed = sensor_adapter.sample_optional()
    state.last_observation = observed
    state.next_sample_ns = checked_next_poll(now_ns, state.coarse_interval_ns)
    if stale_identity_or_resource_change(state) {
        mark_affected_profiles_stale(mut state)
    }
}
```

Calibration cases: packed CPU streams/matvec/GEMM, worker and batch sweep; GPU kernel and synchronization overhead by supported shape; pageable vs bounded pinned transfer size sweep and actual completion; joint CPU/GPU/PCIe or shared DRAM contention; mapped storage reads, sustained thermal state and ordinary background pressure. Estimate latency from measured completed intervals, not queue submission or nominal bandwidth. Adapters return receipts for partial submissions and drain/fence all submitted lanes even when another fails; no free until done. Profiles retain raw samples, sample count, timing units, applicability, sensor coverage, provenance and uncertainty. Incomplete calibrations never replace a qualified profile with a falsely fresh one. Calibration is not allowed in the token hot path. No root, fan, power-limit or voltage changes.

## Intended tests (not executed)

```blood
test "S02-AC01 classify topology without duplicate capacity" {
    assert topology_of(cpu_only_fixture()) == .HostOnly
    assert discrete_fixture_has_two_distinct_pools()
    assert qualified_uma_fixture_counts_one_physical_pool()
    assert phantom_device_is_not_admitted()
}
test "S02-AC02 CPU profile keys isolate workload and format" {
    assert profile_keys_cover_shape_workers_ISA_quant_and_phase()
    assert unsupported_kernel_creates_unqualified_profile()
}
test "S02-AC03 future device completion and overlap qualification" {
    assert submission_timestamp_is_not_completion_time()
    assert real_gpu_probe_and_joint_measurements_are_required()
}
test "S02-AC04 stale sensors and failed calibration degrade safely" {
    assert missing_sensor_is_none_not_zero()
    assert driver_or_budget_change_rejects_stale_plan()
    assert failed_gpu_path_preserves_cpu_profile()
}
test "S02-AC05 profiles trace samples and never extrapolate" {
    assert profile_provenance_links_raw_samples()
    assert out_of_range_transfer_estimate_is_none()
}
test "S02-AC06 measurement overhead and safety" {
    assert coarse_sampling_not_per_token()
    assert no_privileged_hardware_control_calls()
    assert future_qualification_records_setup_idle_and_hotpath_overhead()
}
```

**Sequence:** CPU discovery and provisional fixture calibration → actual selected GPU qualification → real S06/S07 kernels and simultaneous costs → profile persistence/invalidation → feed S10/S16. S02-AC03 and actual target overhead remain pending real-device work.
