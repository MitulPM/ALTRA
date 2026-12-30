# S06 — CPU kernel engine

**Status:** planned, not implemented. Canonical authority: [PLAN.md v8](../PLAN.md), sections 3, 6, G1 and G3. Interfaces below are conceptual, not verified BLOOD APIs.

## 1. Goal and non-goals

Build the reference and optimized x86-64 CPU compute paths that make local inference useful on their own and provide a fast fallback and independent expert-computation lane for the hybrid runtime. Optimize sustained effective weight bandwidth and valid output latency, rather than peak arithmetic claims. Decode, prefill and routed expert groups have different execution profiles; no single matrix kernel is assumed best for all.

Initially support the chosen model's actual tensor types, with GGUF Q4_K/Q8 as candidates and the necessary native precision operations. A Q4_K_M file may contain mixed tensor types; it is not a promise that one Q4 kernel can execute every tensor. Do not create a new quantization format, assume new CPU ISA availability, add unrelated model architectures, or claim parity based only on synthetic matvec.

## 2. Dependencies and ownership

- S01 defines the matched benchmark manifest and reference outputs; S02 supplies ISA, cores, shared caches and sustainable bandwidth.
- S03 supplies validated `TensorDesc` / immutable `WeightRef` including actual block format, shape, layout and bounds; S04 defines mathematical operations, native routing and numerical behavior. S05 supplies checked leases, scratch budgets and ownership.
- S07 consumes the same operator contracts for GPU. S08 owns full graph sequencing and transactional state. S09 runs CPU experts concurrently with GPU work; S10 selects among qualified variants. S13 owns chunk size/grouping policy. None of those later optimizations is required for the standalone CPU baseline.

## 3. Technical design

### 3.1 Kernel registry and exactness

`KernelKey` identifies operator, actual weight/activation formats, matrix dimensions/strides, batch/token class, ISA, layout version and numerical policy. Registry entries declare input/output and accumulation types, required alignment, tail rules, scratch size, supported shape predicates, thread mode and a cost-profile ID. Dispatch first filters legal kernels; if no accelerated variant is legal, use the scalar reference. Every selection is traceable, with profiling omitted from the common path except bounded counters.

Define reference dequantization, scalar dot and matrix operations according to each validated storage layout. Fused implementations do not materialize the whole dequantized matrix. If an optimized variant quantizes activations differently, classify it as a numerical change and qualify separately; merely sharing a file quantization label is insufficient. Exact routing IDs, top-k tie policy, normalization, accumulation and reductions must respect the adapter contract. Numeric tolerances derive from the frozen reference and actual format, not a convenient post-test threshold.

### 3.2 Decode: minimize bytes, not instructions alone

Single-token matvec should stream packed blocks into registers, unpack and scale on the fly, accumulate without overflow, and reuse activation data across output rows. Use unaligned-safe or aligned loads according to the input contract and handle incomplete vector lanes explicitly. Tile row work to preserve locality and avoid false sharing; do not split K reductions across workers unless the merge overhead and order implications are measured. Dispatch on actual x86 CPU capabilities, including OS support of vector state; unsupported instructions must not be attempted.

Use a persistent bounded worker pool. Partition disjoint row/expert ranges; give workers predictable scratch leases and deterministic merge order where required. Start with physical-core counts, then profile thread count, affinity (only process-level, reversible), SMT and memory saturation. The fastest standalone configuration may be a poor choice when PCIe transfers or GPU staging share bandwidth, so preserve per-concurrency profiles from S02. Keep scalar and single-worker modes available.

### 3.3 Prefill and expert groups

For multiple tokens, measure crossover between repeated matvec and blocked GEMM. Tile output rows and token columns to reuse quantized weight blocks and activation tiles; exchange partial sums only when required. Iterate compact grouped work lists for experts selected by the real model route, rather than dense padding across all experts or modifying assignments. Support ordinary RMSNorm or model-specific norm, activation, projection and output functions needed by S04; fuse small epilogues only when parity and whole-token latency improve.

A transformed packing cache is optional. Key it by model identity, tensor ID, format, ISA, layout and kernel build version; charge persistent bytes and conversion time to S05, invalidate on any mismatch. Favor direct mapped layout if the extra copy is not justified. LUT-based low-bit kernels such as T-MAC are an experimental compatible-format branch, not an assumed win or conversion requirement.

## 4. Implementation sequence

1. Establish independent format-aware reference fixtures and per-operator shape coverage; verify the existing BLOOD toolchain and available SIMD/FFI capabilities rather than invent compiler APIs.
2. Implement reference operators and smallest end-to-end CPU model path with S04/S08. Add scalar fallback for every required operation.
3. Add one direct packed SIMD decode specialization and verify oracle agreement, tails and accumulation. Expand only to required formats and measured hot operators.
4. Add bounded reusable workers and shape-aware dispatch; calibrate thread configurations on actual hardware, then add batched GEMM/group kernels and profitable epilogues.
5. Publish `KernelKey` registry, probe/dispatch traces and versioned cost measurements. Integrate the same CPU lane with S09 without changing native model semantics.

## 5. Failure and recovery

Unsupported ISA/shape/format fails capability admission or explicitly uses reference fallback; no silent precision substitution. Malformed weights were rejected by S03 and are never passed into native kernels. Checked size math, block boundaries and alignment prevent reading past tensor extents. On cancel, finish or fence admitted work before releasing input/output leases; partial output is not committed. Allocation or worker initialization failure reduces parallelism only if an admitted legal path exists. Report missing fast path versus a correctness failure distinctly.

## 6. Metrics and ablations

Record per-key cold/warm timings, p50/p95, useful weight bytes per second, effective arithmetic throughput, scratch bytes, worker counts, dispatch overhead and end-to-end valid tokens/sec. Compare scalar, optimized single-worker, calibrated parallel, packed versus direct layout, blocked versus repeated matvec, fused versus unfused. Use matched model/tokenization/precision with current optimized llama.cpp and applicable Pithos; compare a synthetic result only as a microkernel diagnostic. Concurrent CPU+copy/GPU tests are required before recommending CPU allocation for S09. Use multiple interleaved evaluation prompts, not calibration prompts, and S01's sustained procedure.

## 7. Acceptance checklist

- [ ] S06-AC01 — All required format/shape combinations have a reference or qualified accelerated entry; unsupported variants fail visibly.
- [ ] S06-AC02 — Independent scalar/dequant fixtures cover mixed formats, scale extremes, alignment/tails and overflow boundaries; accelerated numerics meet frozen tolerance.
- [ ] S06-AC03 — Actual CPU end-to-end output, logits and deterministic greedy behavior meet S04 reference contract; report task quality and incompatible fixtures.
- [ ] S06-AC04 — Bounded scratch and worker lifecycle survive cancellation, repeated requests and resource failure without stale writes/leaks.
- [ ] S06-AC05 — Repeatable shape/ISA/thread profiles and fusion/packing ablations report latency, memory and whole-token impact; retain only defensible optimizations.
- [ ] S06-AC06 — CPU-only baseline remains selectable and documented for S09/G3; cloud CPU evidence is labeled separately from laptop evidence.

## 8. Evidence and open decisions

Save test vectors, kernel/build IDs, manifests, per-variant data and parity output; no new speed claim is established by this spec. The prior isolated F32 SIMD proof is a compiler feasibility signal only. Select format set, kernel crossover, thread count, packing and fusion from measured results. Borrow methods or license-compatible code only: [Pithos](https://github.com/benmaster82/Pithos), [T-MAC](https://github.com/microsoft/T-MAC), [ik_llama.cpp](https://github.com/ikawrakow/ik_llama.cpp), [KTransformers](https://github.com/kvcache-ai/ktransformers), [llama.cpp](https://github.com/ggml-org/llama.cpp).
