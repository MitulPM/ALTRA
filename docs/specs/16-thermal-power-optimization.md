# S16 — Thermal & power optimization

**Baseline:** PLAN.md v8, sections 1, 6–7. **Status:** specification only; implementation pending authorization. **Gate:** G7, with early sensor discovery available at G0.

## Goal and non-goals

Maximize *sustained* valid-token throughput and responsiveness within a laptop's existing power, cooling, and resource limits. A cold, short burst cannot establish a useful speed advantage. The CPU and discrete GPU may share a heatsink; integrated GPUs may also compete with the CPU for DRAM bandwidth and package power. Therefore, adding CPU threads or using the GPU more is not always beneficial.

Initially support one Linux x86-64 laptop with the qualified CPU and GPU backend. Do not set voltage, clocks, fan speeds, thermal thresholds, power caps or firmware settings; do not require root, change power profiles, defeat protections, or promise universal energy telemetry. No privileged daemon.

## Dependencies and system boundary

- S01: benchmark manifests and paired measurements; S02: hardware topology, calibration and optional sensor metadata.
- S05: memory headroom and pressure; S06–09: selectable kernels, worker counts and proven resident/hybrid execution.
- S10: execution planner owns schedule selection. S16 supplies slow-changing resource constraints and observed cost corrections, never launches kernels directly.
- S11–15: cache/prefetch, prefill/context and speculative work expose opt-out knobs; baseline execution needs none of these optimizations.
- S17: lifecycle, cancellation, diagnostics; S18: actual sustained qualification.

No hard dependency on advanced optimization implementations: first qualify the controller against a small fixed set of CPU-only and supported GPU/hybrid policies.

## Technical design

### Telemetry contract

Extend the conceptual HardwareProfile and TraceRecord with timestamped samples: available RAM, working-set pressure, CPU package temperature and clock where exposed, GPU temperature/clock, throttling indication, utilization, PCIe or shared-memory pressure proxy, external/battery power status, energy counters and sensor availability. Record physical sensor identity, sampling interval, units, validity, collection scope and measurement source.

Possible read-only sources: Linux powercap energy counters (e.g. RAPL), AMDGPU hwmon, NVIDIA NVML and OS-level memory/CPU signals. Query capabilities at startup, then sample off the token hot path at a coarse initial cadence (e.g. 1 s, tunable). Missing permission, unavailable or stale field means unknown, not zero. Document energy-counter wrap, reset and sample gap handling. Reject unsupported derivations.

On UMA, a package/SoC power reading can already include CPU and GPU power; never sum overlapping domains. Report domain energy from valid integrated samples or counter deltas, separately from wall/battery energy if independently measured. Do not infer system-wide joules from partial sensor coverage. Token latency/throughput remain authoritative even without sensors.

### Controller

Maintain a finite mode set: balanced (default), throughput-priority and energy-priority if supported by measurements. Each mode is limited to application knobs: worker count, allowed execution plans, admissible draft depth, speculative prefetch budget, and chunk size. Policies remain mathematically equivalent unless explicitly qualified otherwise. User/OS power policy always wins.

At safe scheduling boundaries estimate:
- recent committed-token latency and rolling throughput, separately for prefill/decode;
- confidence in the observed bottleneck and active hardware state;
- cost of policy change (migration/cache loss, graph setup and warmup);
- memory budget, cancellation or active device failure;
- energy per committed token only if measured comparably.

Filter noisy sensors using a bounded moving window; require sustained evidence rather than single-sample transitions. Set thresholds empirically per hardware profile. A hot GPU does not alone prove CPU offload is better. Compare qualified candidate policies during calibration and occasional bounded exploration that respects memory and numerical guards. Prefer the policy minimizing the mode's cost after accounting for transition overhead. Debounce and use hysteresis; if the sample is stale, preserve a conservative known-good plan or reduce nonessential activity.

If performance degrades after sustained joint load, evaluate whether fewer CPU workers, less speculation, reduced prefetch, CPU-only or a different hybrid split yields more useful throughput. Never silently lower precision, change expert routing or discard active state. Plans that would exceed memory or require unsafe device actions are illegal.

### Idle behavior

When no request is active, sleep idle workers and optionally release reconstructable GPU buffers after a measured idle timeout. Retain model metadata and the state required for current session semantics, or make eviction explicit. Measure resume cost before selecting the timeout. Avoid repeated device wake/suspend churn.

## Implementation sequence (proposed)

1. Qualify nonprivileged metric discovery and unsupported sensor behavior.
2. Trace fixed policy runs from cold to stabilized state, measuring per-phase timing and energy coverage.
3. Add simple state machine (calibrating / stable / degraded / recovering) and finite candidate selection with hysteresis.
4. Connect constraints to S10's legal plan set; test mode changes only at transaction-safe boundaries.
5. Evaluate idle release and resume; defer energy mode if reliable energy coverage does not exist.
6. Run S18 paired qualification on real laptop, plugged and battery where feasible, over a minimum 10-minute interval or longer until stable. Record actual duration and state.

## Failure and recovery

- Missing or invalid sensor: disable sensor-specific optimization; continue on measured latency and valid pressure signals.
- GPU loss or allocation failure: stop unsafe execution, drain/cancel outstanding work per S08/S17; only fall back when state and budget permit.
- Memory pressure: drop speculative reservations before required weights/state; refuse impossible request explicitly.
- Rapid load fluctuation: freeze exploration; deterministic fallback and no continual oscillation.
- Cancellation/idle: release leases only after fences, preserve committed state or declare discard. No partial token emission.

## Metrics and ablations

Compare strongest measured fixed policies against adaptive policy across same model, prompts, context and quantization; report cold burst and sustained token throughput, p50/p95 gaps, TTFT, thermal/clock time series, observed throttling, valid/subsystem energy per token, peak and idle memory, resume cost, number of policy switches and measurement overhead. Include CPU-only/GPU-only where feasible and combined load. Keep policy only if improvement or energy Pareto benefit survives repeats and regression is understood (v8 provisional ~5% practical threshold, not a statistical guarantee). A thermal sensor is evidence of state, not performance by itself.

## Acceptance checklist (all pending)

- [ ] **S16-AC01** Read-only sensor capability/provenance including unsupported and stale data; no privileged hardware writes.
- [ ] **S16-AC02** Correct domain accounting, unit conversion, wraps and unavailable-energy states shown in tests.
- [ ] **S16-AC03** Stable candidate mode selection based on sustained measured constraints, not single samples; test recovery, hysteresis and bounded transitions.
- [ ] **S16-AC04** Active model/quant/native routing unchanged across mode changes; no corruption, leaks or use-after-fence.
- [ ] **S16-AC05** Cancellation, pressure and idle/resume pass with explicit fallbacks.
- [ ] **S16-AC06** Real-laptop paired sustained experiment compares qualified fixed/adaptive policies with raw traces and sensor coverage. Simulation only qualifies controller mechanics.
- [ ] **S16-AC07** Adopt only proven policy; report energy/thermal limitations and regressions without unmeasured claims.

## Evidence and references

Store HardwareProfile, BenchmarkManifest, raw TraceRecord samples, policy decisions, configuration, command logs and result summaries. Actual thresholds, best worker count, optimal split, idle timeout, and AC/battery portability are empirical decisions. Sources: [Pithos laptop thermal observations](https://github.com/benmaster82/Pithos), [Linux powercap](https://docs.kernel.org/power/powercap/powercap.html), [AMDGPU monitoring](https://docs.kernel.org/gpu/amdgpu/thermal.html), [NVML](https://docs.nvidia.com/deploy/nvml-api/latest/index.html).
