# S02 — Hardware discovery and calibration

**Source:** [Canonical plan v8](../PLAN.md), G0–G3/G7. **Status:** planned; hardware and device measurements pending.

## Goal and non-goals

Make scheduling decisions from the laptop's real device topology, actual concurrent capabilities, and safe limits rather than advertised FLOPs or guessed PCIe/DRAM bandwidth. Distinguish CPU-only, discrete-GPU and shared-memory topology. Initially support Linux x86-64 and one qualified GPU backend; start CPU-only when no device qualifies. The current cloud CPU is not a laptop proxy and has no usable GPU. Do not require root, install drivers, change fan/voltage/power limits, disable thermal protection, or promise other architectures/backends.

## Dependencies and outputs

- S01 defines benchmark provenance and measurement vocabulary; basic discovery can run without loading a model.
- S03/04 provide tensor shapes and model fingerprint; S06/07 provide actual kernels; calibrate those paths incrementally rather than blocking the CPU reference.
- S05 consumes topology budgets; S08–S12 use measured latencies, concurrent bandwidth and uncertainty; S16 uses thermal/power signals; S18 captures profile provenance.
- Output a versioned HardwareProfile and model/shape-keyed kernel/transfer table; unsupported capabilities carry explicit reasons.

## Technical design

HardwareProfile identifies CPU architecture/model, physical/logical cores and available affinity, supported ISA and OS-enabled vector state, cache topology, permitted CPU/memory resources (affinity/cgroups where available), OS/kernel/build, RAM availability, swap and memory-pressure signals; device identifier, backend/driver/runtime version, actual VRAM/free budget, host-addressable memory/UMA evidence, transfer capabilities and link properties; storage class and measured I/O; observable clocks, temperatures, power mode, AC/battery state and sensor coverage. Device identity is deduplicated; iGPU memory is not counted twice. Discovery must validate device access via the selected backend, not just report a PCI name or installed library.

Profile keys include hardware/device and driver identity, compiler/engine/kernel version, model hash, numerical mode/quant and shape, batch/phase, worker count and concurrency state. Record time, warmup policy, raw samples, uncertainty, sample count and environment fingerprints. Unknown unsupported readings are optional, not zero. Runtime observations and persistent calibration are separate; background workload can invalidate projected free memory and bandwidth at any time.

### Calibrate measured costs

| Experiment | Outcome |
|---|---|
| CPU read/quantized matvec and GEMM | Sustainable GB/s, latency by shape and batch, core/ISA crossover, throughput at candidate worker counts |
| GPU supported read/kernel/tiles | Actual kernel times, launch and synchronization overhead, scratch costs, feasible shapes |
| Host↔device transfer | Latency intercept and throughput curve vs byte count, pinned versus pageable/staged approaches within budgets |
| SSD/map access | Sequential and random/aligned span timings; page-fault effects; no privileged cache drop |
| Concurrent CPU + GPU + transfer | Combined useful rate and contention; actual overlap; CPU/GPU branch delays when sharing memory or PCIe lanes |
| Sustained / pressure profile | Throughput and clocks over time, temperature if available, background memory/CPU interference, safe fallback |

Use representative tensor-block formats, strides and active expert counts as they become available. Estimate transfer completion as measured setup cost plus data-dependent throughput, not a fixed nominal link rate; preserve size classes and sustained/concurrent results. Measure synchronization and dispatch separately where possible. For early bootstrap, a synthetic fixture profile is marked provisional; replace with real model/operator calibration before performance claims.

Calibration can compare a small bounded shortlist of legal paths (CPU-only, resident GPU, transfer+GPU, cooperative, layer/group offload, supported UMA access). It does not select speculative plans globally; S10 consumes cost tables and performs bounded scheduling. S16 owns continuous thermal/power feedback strategy; S02 supplies coarse observations and profile provenance, not a per-token polling loop. Use stable defaults for unknown metrics and bounded lookup/interpolation only inside tested ranges. Avoid extrapolating across ISA, backend, format or phase.

## Implementation sequence

1. Linux inventory plus capability probe, hardware identifier normalization, explicit provider availability.
2. CPU measurement harness with fixed repetitions, warmup and thread sweep; measure realistic packed block streams once S06 exists.
3. Validate one GPU backend on actual hardware; benchmark transfer and launch costs, capture device memory semantics, verify synchronization by completed work rather than queue submission.
4. Measure simultaneous CPU/GPU activity and compare to isolated lanes; repeat under sustained laptop conditions; record storage behavior.
5. Define durable schema, model/kernel profile keys and staleness rules; surface calibration details through benchmark manifest and diagnostics.
6. Feed the controller measured errors/uncertainty and cheap rolling corrections with no expensive calibration in the token hot path. Allow explicit re-calibration and safe invalidation.

## Failure and recovery

Permission-denied sensors, absent backend, device loss, inconsistent identity, driver updates, cgroup limits and transient pressure must not break CPU baseline. Do not infer energy from TDP or claim unknown memory free. A profile with missing/invalidated GPU calibration cannot admit an unqualified path. Timeout/faulted calibrations return diagnosed incomplete state and preserve prior compatible profile with freshness label. Limit allocation, duration, thermal exposure and concurrent experiments; cancel promptly and release temporary resources. Never allow stale profile predictions to override current S05 capacity checks.

## Metrics and ablations

Record p50/p95 latency and effective bandwidth by shape, worker count, memory topology, transfer size, phase and concurrency; steady-state slowdown versus isolated runs; launch overhead; pressure response; profile size, setup time, lookup overhead and prediction residuals/variance. Compare physical-core-aware worker selection against simple fixed threads, isolated-rate prediction against concurrent-rate prediction, and calibrated backend choice against fixed placement. Follow S01 methodology. Do not claim a real laptop result from cloud-only synthetic measurements.

## Acceptance checklist and evidence

- [ ] **S02-AC01:** Correctly classify a qualified CPU-only host, real dGPU host, and UMA only when independently supported; no duplicate capacity, no phantom devices.
- [ ] **S02-AC02:** CPU calibration persists raw repeated results keyed by ISA, shape, workers, quant and phase; unsupported operations explicitly rejected.
- [ ] **S02-AC03:** Actual GPU probe and independent plus simultaneous workload measurements include real completed transfer/kernel durations, budgets and driver identity.
- [ ] **S02-AC04:** Missing sensor, stale profile, absent GPU, background memory limit and failed calibration all degrade safely without unsupported execution.
- [ ] **S02-AC05:** Profiles show provenance, confidence and applicability bounds, and scheduler-consumed costs can be traced to samples.
- [ ] **S02-AC06:** Setup, idle and hot-path overhead measured; polling stays coarse and hardware safety controls remain unchanged.

Evidence: machine profile, raw CPU/GPU/transfer/storage samples, topology and budget assertions, profile invalidation tests, sustained sensor coverage and overhead traces. Hold GPU/UMA acceptance pending corresponding actual devices.

## Sources and empirical decisions

[FreeToken decode performance and transfer balance](https://github.com/FlashML-org/FreeToken/blob/main/docs/performance/decode.md), [RustingStrata calibration](https://github.com/RustingStudio/RustingStrata/blob/main/docs/CALIBRATION.md), [Linux powercap](https://docs.kernel.org/power/powercap/powercap.html), [AMDGPU sensor interface](https://docs.kernel.org/gpu/amdgpu/thermal.html), [NVML](https://docs.nvidia.com/deploy/nvml-api/latest/index.html). Hardware, GPU API, safe headroom, optimal worker count and supported sensors remain empirical decisions.
