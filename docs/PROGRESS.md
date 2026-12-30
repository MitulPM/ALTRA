# 18-spec implementation scope

These are estimates of current native implementation coverage, not percentages of acceptance tests passed. A partial module does not establish a complete feature; every issue remains open. The target is 75%+ per specification followed by actual qualification.

| Part | Estimate | Working scope and remaining material gap |
|---|---:|---|
| 01 Benchmark harness | 65% | Real internal pairs, pinned external adapter; matched external/TTFT/memory/sustained gaps |
| 02 Hardware discovery/calibration | 55% | Read-only host, GPU probe, actual CPU calibration; device/UMA and simultaneous transfer profiling absent |
| 03 GGUF loader | 78% | Validated packed mapping and actual models, admission and identity; shards/lifecycle breadth |
| 04 Architecture/tokenizer | 72% | Two actual architectures, Unicode subset and simple chat; full tokenizer, multi-turn and target MoE missing |
| 05 Unified memory | 65% | Real mapped admission, lifecycle ledger; physical GPU/UMA accounting and pressure high-water gaps |
| 06 CPU kernels | 75% | Scalar, SIMD, parallel Q8_0 on real inference; shape/quant/batch coverage and sustained ablations |
| 07 GPU kernels | 45% | Real OpenCL direct packed kernel source and host submit; no actual device qualification or full graph |
| 08 Graph runtime | 55% | Fixed model graph and actual context transaction; generic compiled DAG, trace, GPU dependencies missing |
| 09 Hybrid execution | 30% | Serial kernel row partition implementation; full-model routing, real overlap and laptop proof missing |
| 10 Adaptive planner | 55% | Cost/feasibility primitives and CPU selection at runtime; actual hybrid critical-path calibration |
| 11 Expert cache | 50% | Protected/probationary eviction, generation and fences; no real MoE execution |
| 12 Predictive data movement | 40% | Bounded priority queue, deadlines and receipts; live data executor and overlap not established |
| 13 Prefill | 55% | Actual exact prefix reuse and suffix staging; token batching/grouped experts missing |
| 14 Attention/context | 62% | Native state, bounded migration, checkpoint/rollback; persistence/tier/long contexts not qualified |
| 15 Speculative decoding | 55% | Target-law prompt lookup verification; no batched acceleration or stochastic mode |
| 16 Thermal/power | 48% | Read-only discovery and hysteretic pressure/worker guard; qualified thermal/energy and sustained experiments absent |
| 17 Runtime/distribution | 65% | Native local CLI, admission and local package tooling; install/interrupt/device recovery breadth |
| 18 Performance qualification | 30% | Real CPU baseline and benchmark provenance; installed laptop and matched competitors remain unqualified |

The overall scope estimate is approximately 55%; 0/18 specifications have full acceptance. No percentage is a benchmark or a claim of production readiness. The next priority is actual hardware-qualified full graph execution and native routed-model/cache/transfer integration, not raising estimates using fixtures.
