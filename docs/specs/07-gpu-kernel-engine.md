# S07 — GPU kernel engine

**Status:** planned, not implemented. Canonical authority: [PLAN.md v8](../PLAN.md), sections 3, 6 and G2. Contracts are conceptual and must be mapped to the actual compiler and chosen backend.

## 1. Goal and non-goals

Establish one real, qualified GPU execution path on Linux x86-64 laptop hardware, with correct packed-weight operations and bounded asynchronous transfer/compute. The GPU should handle compatible resident compute efficiently and provide a reliable lane for heterogeneous plans. Optimize whole-token latency, actual bandwidth and measured energy where available; do not treat high occupancy or advertised tensor-core FLOPs as proof.

Select one backend after identifying the actual GPU, driver, supported matrix instructions and existing licensed kernels. CUDA, Vulkan or HIP are alternatives, not simultaneous commitments. A separate UMA qualification is later. Do not build a new general GPU abstraction/compiler, force GPU execution when CPU is faster, or validate a GPU feature using a cloud CPU simulator alone.

## 2. Dependencies and ownership

- S01 benchmark manifests and S02 hardware topology/capability probes establish the evaluation device. S03 provides validated source bytes and tensor block/layout metadata; S04 defines required operator semantics. S05 supplies device/host/staging leases and byte budgets; S06 provides scalar and optimized CPU reference/fallback.
- S08 owns graph dependencies and command ordering; S09 consumes transfer and compute lanes for a static hybrid baseline; S10 chooses between device-specific legal kernels and schedules. S11/S12 place/prefetch later; S13/S14 request larger token/KV shapes; S16 observes sustained thermal margin. No advanced scheduler is required for initial GPU proof.

## 3. Technical design

### 3.1 Checked native boundary

Expose a small backend capability descriptor and checked operations: allocate/free through S05, enqueue host→device/device→host copy into an admitted lease, launch a qualified operator, return fence/status, query/wait for completion, synchronize only at required dependency boundaries, and release on cancellation. Distinguish queue, stream and device identities from opaque native handles. Never expose unchecked pointers/lifetime assumptions to the orchestration layer. Verify byte ranges, shape, byte strides, device ownership and alignment before submission, not after a device fault.

Select `KernelKey` by actual quant format, dimensions, batch/token shape, GPU architecture and capability, storage layout, activation/accumulator mode and kernel version. Each registry entry declares legal shapes/tail handling, scratch size and alignment, state read/write behavior, dispatch cost, supported execution/capture modes, and numerics. Preserve matching scalar fixtures and deterministic reduction rules where defined by S04. A different activation/KV precision or approximation must be separately qualified.

Use a narrow licensed C/native interface and BLOOD FFI if the toolchain passes a small ABI/lifetime proof. Reuse established native kernels and bindings where permissible; review source and redistribution conditions. Do not promise GPU compute support simply because BLOOD includes GPU-related packages. A versioned kernel build and cache key include backend, driver/compiler, architecture, model layout and numerical policy; discard stale/corrupt binaries.

### 3.2 Bandwidth-sensitive decode path

Keep eligible model weights resident when capacity permits. Stream compressed weights through packed dequant-dot or suitable low-bit fused operations; avoid full FP16/F32 expansion in VRAM. Test work-group/block tiling, vector loads and reduction structure over actual shapes, including non-divisible rows and small routed groups. Fuse epilogues and adjacent operations only where arithmetic equivalence, register pressure and launch savings merit it. Device-local intermediates remain resident across a qualified chain; copy only necessary inputs, state/output metadata or results to CPU.

Measure memory-read traffic, dispatch overhead, local-memory spills and effective bandwidth. Persistent or graph-captured execution is a candidate from S08 after ordinary launches are correct; no blanket megakernel rule. Where tensor-core tiles support the needed quant format, compare compatible accelerated kernels to a direct packed baseline. MARLIN-style tiling is a technique to evaluate, not generic support for all GPU families.

### 3.3 Prefill and movement

For larger token batches, test tiled GEMM, shared-memory reuse and staged loads. Expert lists originate in the exact native router; group tokens without changing assigned IDs or weights. Report kernel crossover to S13 and S10. Initial GPU-only fit runs may use all-resident tensors; out-of-core runs use S05-admitted staging, explicit copy/compute fences and bounded in-flight bytes. Distinguish pageable, pinned and device-local allocation; retain pinned buffers only if transfer benefit exceeds memory cost. Confirm overlap on actual timelines, not the existence of two queue objects.

If hardware supports mapped host/UMA direct access, keep its topology and budget path separate. Measure concurrent CPU/GPU contention before enabling; never assume discrete VRAM and shared memory are independent pools. Do not rely on unified memory oversubscription or OS paging to hide admission failure.

## 4. Implementation sequence

1. Inspect actual laptop device/driver/capability and legal dependencies. Pin backend/toolchain and build a checked native ABI smoke test: buffer, copy, kernel, result and teardown.
2. Register scalar/CPU parity fixtures for native precision and one required packed format; verify representative GEMV, tails and malformed launch rejection on real hardware.
3. Add the necessary graph operators for the chosen model, achieve a resident GPU inference when feasible, and retain explicit CPU fallback.
4. Add batched/group kernels and bounded asynchronous copy/compute, then calibrate launch, transfer and kernel timings both separately and concurrently.
5. Evaluate fusion, graph capture and additional layouts only on identified bottlenecks. Publish capabilities, supported keys and measured cost profiles for S08–S10.

## 5. Failure and recovery

Driver absent/incompatible or unsupported op/format produces explicit unavailability; offer CPU only if resources and numerics permit. Allocation failure triggers safe readmission or graceful rejection, not unbounded device allocation. A kernel error, stale fence or device loss invalidates affected leases and in-flight state; no partial result becomes committed. Wait/drain only via supported operations, cancel speculative work, and clear backend resources; S08/S17 restore from a committed compatible state or report a restart. Never reuse invalid device pointers. Capture failure returns to ordinary launch if legal. Permissions for sensors are optional; no root, fan control or unsafe tuning required.

## 6. Metrics and ablations

Report actual target device and driver, per-key launch/compute latency, copy setup and throughput by size/direction, independent and simultaneous bandwidth, weight bytes, scratch/peak VRAM, occupancy/spills where tools expose them, whole-token latency/TTFT, and sustained behavior. Compare packed vs alternative compatible kernels, resident vs streamed, pageable vs bounded pinned, serial vs validated overlap, ordinary launches vs capture/fusion. Separate warm binary/cache startup from cold compilation and model load. Test actual output against S06/S04; no claim from synthetic-only fixtures or GPU-ineligible cloud. Performance retention follows S01 paired-run/quality rules.

## 7. Acceptance checklist

- [ ] S07-AC01 — One actual laptop GPU and pinned native backend qualify; all unsupported paths and license/ABI constraints documented.
- [ ] S07-AC02 — Device allocations, transfers, fences and teardown work under normal and rejected submissions; corrupted/incompatible cached kernels are not reused.
- [ ] S07-AC03 — Required real model operators pass format-aware reference numerics and end-to-end model output parity under frozen policy.
- [ ] S07-AC04 — Resident inference when fit and bounded streamed lane operate with accurate host/VRAM accounting; real timelines establish measured overlap or explicitly show why disabled.
- [ ] S07-AC05 — Cancel, allocation failure and device-loss tests preserve committed/discarded state contract; CPU-only fallback does not silently change model results.
- [ ] S07-AC06 — Repeatable shape/transfer profiles and whole-token ablation evidence delivered to S08–S10; no unsupported portability/performance claims.

## 8. Evidence and open decisions

Retain actual hardware/capability logs, FFI smoke receipt, kernel fixture vectors, memory/fence traces, parity and performance manifests. Backend choice and operator crossover remain empirical; availability of GPU hardware is not yet established. Review [Pithos](https://github.com/benmaster82/Pithos), [MARLIN](https://arxiv.org/abs/2408.11743), [Llaminar](https://github.com/Llaminar/llaminar), and [llama.cpp](https://github.com/ggml-org/llama.cpp) for qualified methods and compatible licenses.
