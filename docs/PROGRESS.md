# 18-spec implementation scope — sprint 4

Rounded estimates assess native implementation breadth against each original specification, not the fraction of acceptance requirements passed. The equal-weight mean is **approximately 75%** (75.6% arithmetic mean, not measured precision); 13/18 parts are estimated at 75% or more. All 18 issues remain open. GPU hardware, sustained laptop operation, measured competitor parity and full routed-model generation are not qualified.

| Part | Estimate | Working scope and remaining material gap |
|---|---:|---|
| 01 Benchmark harness | 80% | Internal paired, phase profiler and independent pinned external comparison; shared timing boundaries/sustained workload still incomplete |
| 02 Hardware discovery/calibration | 75% | Actual host and bounded device descriptor/calibration, CPU shape sample; joint-load/UMA verification missing |
| 03 GGUF loader | 85% | Validated packed mapping, compiled artifact owner, actual official dense and routed metadata/ranges; shards and broader formats |
| 04 Architecture/tokenizer | 80% | Two full CPU models and real official MoE routed FFN sublayer; Unicode subset and pinned simple chat, but not full MoE or generic multi-turn |
| 05 Unified memory | 75% | Mapped ownership, actual bounded payloads, GPU session/slot budgets and admitted workspace; physical topology/residency accounting incomplete |
| 06 CPU kernels | 85% | Scalar, SIMD, parallel and paired Q8 matvecs, actual runtime calibration; broader quant/batching evidence missing |
| 07 GPU kernels | 75% | Direct packed OpenCL dispatch, reusable buffers, chunking and resident cache APIs; actual driver/whole-graph qualification unavailable |
| 08 Graph runtime | 80% | Model-bound compiled graph, state transactions, per-layer trace, DAG estimator, explicit offload; generalized scheduler and real GPU dependency proof missing |
| 09 Hybrid execution | 65% | Streamed GPU matvec and mixed-row full-LFM graph code, asynchronous persistent partition primitive, real routed MoE sublayer; not full MoE cooperative execution or measured overlap |
| 10 Adaptive planner | 75% | Observed scalar/SIMD/parallel/paired costs, critical-path model and pressure/AC guard; measured multi-device crossover open |
| 11 Expert cache | 75% | Actual host payload cache, generation/fences, policy replay, actual expert span execution, resident tensor cache; cache not yet part of full MoE graph |
| 12 Predictive data movement | 70% | Mandatory queue, deadlines, checked actual ranges, consumption and metrics; no online learned prediction or async host/GPU transfers in routed runtime |
| 13 Prefill | 80% | Exact prefix reuse, actual suffix staging, head elision, fused FFN and paired quality-gated timing; broader token batching missing |
| 14 Attention/context | 85% | Native state, prefix, migration, rollback, model/precision-bound durable save/restart; KV quantization/tiering and long contexts open |
| 15 Speculative decoding | 65% | Actual greedy prompt lookup, target-law verification and checkpoint/revision semantics; batched acceleration, stochastic/adaptive draft not established |
| 16 Thermal/power | 70% | Read-only discovery, domain energy validity, hysteretic pressure/battery guard; qualified thermal thresholds and sustained battery measurements missing |
| 17 Runtime/distribution | 85% | Actual local build/package/install smoke, private durable checkpoint recovery, diagnostic/CLI boundaries; target laptop and signal/device-loss breadth |
| 18 Performance qualification | 55% | Pinned CPU benchmark/quality evidence, phase/profile/RSS and ablations; external quality gate fails on one case, matched laptop/device, sustained/energy missing |

The percentages express implementation judgment, not an artificial acceptance counter. See [sprint 4 evidence](evidence/sprint-04.md) and [implementation](IMPLEMENTATION.md). Next prioritize complete native MoE graph and cache executor wiring, actual hardware-qualified offload and competitive timing.
