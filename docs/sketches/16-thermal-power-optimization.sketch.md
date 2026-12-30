# S16 — Thermal and power optimization: BLOOD implementation sketch

Source: [S16](../specs/16-thermal-power-optimization.md), [PLAN v8](../PLAN.md). **PLANNING ONLY.** Draft BLOOD 0.0.28 syntax; no source file, compiler run, tests, sensor reads or engine execution. Interfaces such as `telemetry`, `profiler`, `scheduler` and `memory` represent unimplemented project adapters, not verified standard-library/platform functions.

## Proposed module: thermal.blood

Keep slow telemetry collection outside S08's token hot path. S16 supplies constraints to S10; it never alters hardware settings or model mathematics.

```blood
@derive(Copy)
pub enum PowerMode {
    Balanced
    Throughput
    Energy
}

@derive(Copy)
pub enum SensorScope {
    CpuPackage
    DiscreteGpu
    SharedSoc
    WholeSystem
}

@derive(Copy)
pub enum ThermalPhase {
    Calibrating
    Stable
    Degraded
    Recovering
}

pub struct EnergySample {
    pub scope_id: str
    pub scope: SensorScope
    pub stamp_ns: u64
    pub energy_uj: u64
    pub counter_range_uj: u64
    pub valid: bool
}

pub struct ThermalSample {
    pub stamp_ns: u64
    pub cpu_temp_c: Option<f64>
    pub gpu_temp_c: Option<f64>
    pub cpu_clock_hz: Option<u64>
    pub gpu_clock_hz: Option<u64>
    pub throttled: Option<bool>
    pub on_ac: Option<bool>
    pub available_ram: u64
    pub pressure: bool
    pub energies: Vec<EnergySample>
}

pub struct PolicyConfig {
    pub sample_period_ns: u64
    pub observation_window_ns: u64
    pub minimum_samples: u64
    pub dwell_ns: u64
    pub improvement_margin_ms: f64
    pub max_workers: u64
    pub mode: PowerMode
}

@derive(Copy)
pub struct ControlAdvice {
    pub generation: u64
    pub max_workers: u64
    pub allow_draft: bool
    pub allow_prefetch: bool
    pub max_chunk_tokens: u64
    pub profile_stale: bool
    pub pressure: bool
}

pub struct ThermalController {
    pub config: PolicyConfig
    pub phase: ThermalPhase
    pub generation: u64
    pub last_switch_ns: u64
    pub samples: Vec<ThermalSample>
    pub traces: Vec<TraceRecord>
    pub current: ControlAdvice
}

priv fn energy_delta(prev: EnergySample, next: EnergySample) -> Option<u64> {
    if !prev.valid || !next.valid || prev.scope_id != next.scope_id {
        return .None
    }
    if next.stamp_ns <= prev.stamp_ns {
        return .None
    }
    if next.counter_range_uj != prev.counter_range_uj ||
       prev.counter_range_uj == 0 ||
       prev.energy_uj >= prev.counter_range_uj ||
       next.energy_uj >= next.counter_range_uj {
        return .None
    }
    if telemetry.counter_may_have_reset_or_wrapped_twice(prev, next) {
        return .None
    }
    if next.energy_uj >= prev.energy_uj {
        return .Some(next.energy_uj - prev.energy_uj)
    }
    .Some(prev.counter_range_uj - prev.energy_uj + next.energy_uj)
}

pub fn sample_now(profile: HardwareProfile) -> ThermalSample
    needs { telemetry.ReadOnlySensors, std.sys.Clock } {
    let sample = telemetry.read_supported(profile.sensor_capabilities)
    telemetry.normalize_units_and_validate(sample)
}

pub fn record_sample(mut ctrl: ThermalController, move sample: ThermalSample) {
    if telemetry.is_stale_or_out_of_order(ctrl.samples, sample.stamp_ns) {
        return
    }
    ctrl.samples.push(move sample)
    telemetry.trim_to_window(mut ctrl.samples, ctrl.config.observation_window_ns)
}

pub fn record_step(mut ctrl: ThermalController, move trace: TraceRecord) {
    if !profiler.is_committed_step_trace(trace) {
        return
    }
    ctrl.traces.push(move trace)
    telemetry.trim_traces(mut ctrl.traces, ctrl.config.observation_window_ns)
}

priv fn fallback_advice(ctrl: ThermalController, budget: BudgetSnapshot) -> ControlAdvice {
    ControlAdvice {
        generation: ctrl.generation + 1
        max_workers: std.num.min(ctrl.current.max_workers, ctrl.config.max_workers)
        allow_draft: false
        allow_prefetch: false
        max_chunk_tokens: memory.safe_chunk_limit(budget)
        profile_stale: true
        pressure: budget.pressure
    }
}

pub fn update_at_safe_boundary(
    mut ctrl: ThermalController,
    profile: HardwareProfile,
    budget: BudgetSnapshot,
    now_ns: u64
) -> ControlAdvice {
    if budget.pressure || !telemetry.profile_usable(profile, now_ns) {
        ctrl.phase = .Degraded
        let advice = fallback_advice(ctrl, budget)
        controller.replace_advice(mut ctrl, advice, now_ns)
        return ctrl.current
    }
    if !telemetry.enough_samples(ctrl.samples, ctrl.config.minimum_samples) ||
       now_ns < ctrl.last_switch_ns ||
       now_ns - ctrl.last_switch_ns < ctrl.config.dwell_ns {
        return ctrl.current
    }
    let obs = profiler.aggregate_committed_traces(ctrl.traces, ctrl.samples)
    let candidates = scheduler.qualified_control_candidates(profile, budget, ctrl.config.mode)
    let best = scheduler.choose_control_advice(
        candidates, obs, ctrl.current, ctrl.config.improvement_margin_ms
    ) // compare mode cost incl. transition and uncertainty; never alter routing
    if best is .Some(advice) {
        if scheduler.benefit_survives_dwell_and_margin(advice, obs) {
            controller.replace_advice(mut ctrl, advice, now_ns)
            ctrl.phase = .Recovering
        }
    } else {
        ctrl.phase = .Stable
    }
    ctrl.current
}
```

## Integration and idle lifecycle

The device adapter must report whether a counter is a shared package/SOC domain. Never sum overlapping scopes; absent energy data is `.None`, not zero. The control candidate estimator consumes S02 simultaneous bandwidth samples and S10 measured scheduling costs. Only S05 admits memory. Hardware telemetry cannot force a GPU path.

```blood
pub fn poll_control(
    mut ctrl: ThermalController, profile: HardwareProfile, budget: BudgetSnapshot
) -> ControlAdvice
    needs { telemetry.ReadOnlySensors, std.sys.Clock } {
    let now_ns = telemetry.monotonic_ns()
    if telemetry.sample_due(ctrl.samples, now_ns, ctrl.config.sample_period_ns) {
        record_sample(mut ctrl, sample_now(profile))
    }
    update_at_safe_boundary(mut ctrl, profile, budget, now_ns)
}

pub fn maybe_release_idle(mut runtime: Runtime, profile: HardwareProfile, idle_ns: u64)
    fails { EngineError } {
    if runtime.has_active_transaction() {
        return
    }
    if !profiler.release_benefit_measured(profile, idle_ns) {
        return
    }
    runtime.sleep_idle_workers()
    runtime.release_reconstructable_buffers_after_fences()?
}

pub fn recover_after_idle(mut runtime: Runtime, budget: BudgetSnapshot)
    fails { EngineError } {
    runtime.readmit_reconstructable_buffers(budget)?
    runtime.wake_workers()?
}
```

The `CounterRange` contract assumes range is the exclusive wrap modulus; adapter must reject other conventions. Overlapping energy domains, multiple wraps, reset, and gaps must be explicitly unfit. Transitions preserve committed state and let the scheduler choose only qualified legal candidates.

## Intended BLOOD tests (not run)

```blood
test "S16-AC01 telemetry is read-only and missing sensors remain unknown" {
    let platform = fixtures.read_only_missing_gpu()
    assert fixtures.thermal_sample(platform).gpu_temp_c is .None
    assert platform.hardware_write_count() == 0
}

test "S16-AC02 energy wrap and domain overlap" {
    assert energy_delta(fixtures.counter(90, 100), fixtures.next_counter(7, 100)) is .Some(17)
    assert fixtures.overlap_energy_not_double_counted()
    assert fixtures.counter_reset_rejected()
}

test "S16-AC03 stable selection uses dwell and bounded candidates" {
    assert fixtures.noisy_temperature_does_not_switch()
    assert fixtures.sustained_slowdown_changes_only_qualified_advice()
}

test "S16-AC04 control actions preserve model and route" {
    assert fixtures.switch_at_boundary_keeps_model_route_and_leases()
}

test "S16-AC05 pressure, cancel and idle restore" {
    assert fixtures.pressure_disables_optional_work()
    assert fixtures.idle_releases_only_unleased_reconstructable_buffers()
}
```
- S16-AC06: intended S18 actual-laptop paired sustained run, fixed vs adaptive, sensor coverage and raw traces. Never satisfied by fixtures.
- S16-AC07: planned policy decision check: retained policy has repeated measured benefit, understood trade-offs and no degraded quality; otherwise keep qualified fixed mode.

**Open bindings:** verified sensor APIs, sampling effect implementation, model-specific timing, complete candidate policy API, sensor ranges and measured hardware-specific thresholds. These sketches define boundaries, not an invented runtime.
