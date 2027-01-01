# ALTRA: laptop hybrid execution is the critical path

The frozen v8 plan and the expansion ledger remain intact. They are an engineering inventory, not the measure of whether ALTRA is useful. The product must be a lightweight native BLOOD inference engine that runs open-source GGUF models on laptops, uses CPU and GPU cooperation effectively, and can demonstrate a real end-to-end improvement. A large acceptance count cannot compensate for an ordinary generation path that refuses accelerators.

## Implementation order

1. Make an explicit, supported hybrid generation route ordinary and safe on an actual pinned dense LFM model. Verify exact model identity and complete numerical output; preserve the existing CPU route and explicit refusal on an unavailable GPU. Expose actual effective placement and work, not merely requested flags.
2. Remove avoidable GPU setup and movement: shared device context and queue, compiled program reuse by format, immutable packed weight residency, bounded staging, independent CPU suffix work while GPU prefix is in flight, and conservative shared/device memory fit. Never silently substitute CPU execution for a requested strict GPU path.
3. Qualify the real laptop with a native matched CPU/serial-hybrid/overlap benchmark. Keep physical PCI/device/driver evidence when supported, exact model/quant/context/input/output identity, repeated interleaved observations, TTFT, prefill/decode throughput, uploads/downloads, resident hits, actual CPU/GPU work and event timings. Record unavailable signals and failed/slower cases. CPU software ICD validates implementation only, not GPU performance.
4. Extend the core path to useful common open-source GGUF families (Qwen/Llama, then the compatible routed MoE path), mixed quantizations and stronger device portability. Improve kernels, prefill batching, placement and cache strategy only with independent numerical agreement and measured whole-model benefit. Do not assume a fixed split maximizes throughput.
5. Compare against current credible engines on the same physical laptop, exact model/quant, equivalent context and quality, workload and operating conditions. Report both fresh startup and warm generation separately. Keep physical iGPU/shared-memory and discrete GPU conclusions separate, and measure power and thermal behavior only where actual sensors permit.

Engine control, scheduling, model parsing, arithmetic, memory management and API/runtime are native BLOOD. Device execution uses the reviewed OpenCL interface and narrowly scoped device kernel source. Independent C/Python qualification code and model references are not production runtime dependencies. Do not add a second runtime to make a benchmark pass.

Peripheral compatibility, packaging, host-tool and multimodal work is retained but is not the current critical path. Public release remains held. No benchmark victory or laptop acceleration claim before actual physical qualification.

S89 progress: the ordinary native Qwen2.5 hybrid candidate uses the same projection runtime and exact first-step validation; a driverless cloud proves CPU regression and no-access refusals, not GPU execution. Stable resident indexing and an optional ordered workgroup kernel target dispatch overhead and parallelism. The physical laptop gates above remain unchanged.
