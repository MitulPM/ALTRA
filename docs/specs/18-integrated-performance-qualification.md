# S18 — Integrated performance qualification

**Baseline:** PLAN.md v8, sections 1–8, gates G0–G7. **Status:** specification only. **Gate:** G7; evidence protocol begins in G0.

## Goal and non-goals

Decide whether our *installed engine* improves ordinary laptop inference over the strongest relevant engines, under matched output-quality and workload constraints. A kernel can be impressive while the whole engine is slower; the goal is valid completed tasks, sustained generation, and usable model fit within real laptop resource limits.

Do not manufacture an overall leaderboard across incompatible hardware, architectures or quants. Do not call source builds, simulated telemetry, synthetic draft acceptance, isolated kernels, or the cloud CPU proof a qualified laptop result. No guaranteed 10× claim; 10× is an ambition until reproduced. No public publication/release inferred from this specification.

## Dependencies and contracts

S01 owns reproducible harness and baseline schema; S02 supplies real HardwareProfile; S03/04 model correctness identity; S05–08 kernel and execution proofs; S09/10 fixed/adaptive hybrid; S11/12 cache and movement; S13–15 context/prefill/speculate; S16 thermal policy; S17 versioned artifact and native lifecycle. Each feature is independently gateable; do not make qualification wait for optional unproven techniques if baseline can be honestly assessed.

QualificationRecord joins BenchmarkManifest, artifact/source hashes, ModelIdentity, HardwareProfile, exact ExecutionPlan or actual flags, TraceRecords, quality results, raw timing samples, machine-readable exclusions/failures, confidence limits and reproducibility instructions. Each test includes exact engine/build and fixture IDs, run time, execution environment, feature flags and proof class (synthetic/reference, CPU-only, real GPU, actual installed laptop). Proof classes cannot substitute for one another.

## Benchmark matrix

### Hardware classes (target, not currently available evidence)

| Class | Minimum question answered |
|---|---|
| Linux x86-64 CPU-only | Functional fallback, correctness and bandwidth-limited CPU baseline |
| Laptop with 4 GB discrete VRAM | Model fit and hybrid under severe device memory pressure |
| Laptop with 8 GB discrete VRAM | Strong hybrid/cache comparison and sustained dual-device thermal behavior |
| Integrated/UMA laptop | Shared-memory contention and direct-access choices, separately qualified |

Measure actual owner hardware first after authorization and availability, rather than require synthetic representatives. Record exact RAM capacity/channels/speed, CPU ISA/core topology, dGPU/VRAM or UMA allocation, driver, PCIe link, storage, OS/kernel, power policy, cooling conditions, free RAM, background processes and sensor coverage. Missing classes remain explicitly unqualified.

### Models and workloads

- Small dense reference fixture for numerical correctness and fully resident performance.
- Tentative LFM2.5-8B-A1B Q4_K_M MoE if artifact/license/compatibility and device fit qualify. One exact SHA model file and tokenizer/template across comparable runs.
- Larger 30–35B-class MoE stress model only once supported and genuinely admitted, with a matched quant and workload.
- Prompts: short dialogue, coding, repeat edit/tool append, long summarization, reasoning, long-context retrieval and deterministic test fixtures. Split tuning vs held-out prompts. Generation budget, EOS handling, stop sequences, seed, temperature/top-k/top-p, context configuration and prompt hash recorded. Use quality-task outputs from valid model execution, not simulated answers.
- Context levels 512, 2K, 8K and longer feasible; cold model load, warm model, exact warm prefix and nonmatching prefix measured separately. Report achieved context/model fit rather than pretending a failed run has zero throughput.

### Comparator policy

Pin the latest **qualified at execution time** versions and flags of llama.cpp and Pithos on the first common model. Expand to PolyStrata, Strata, RustingStrata, Keyhole, Zwaan, FreeToken, Lucebox, ik_llama.cpp, Llaminar, KTransformers as supported per model/hardware; not all are valid comparators for every model. Respect licenses, environment and budgets. Same model and quant, context, output rules, task, machine and semantically equivalent optimizations first. Separately test each engine at its best supported tuned configuration with clearly labelled differences. Report incompatible, unsupported, OOM, incorrect-output, crashed or unavailable as actual statuses. No fabricated speed scores.

## Execution protocol

1. Freeze benchmark manifests and baseline build/checkpoint before tuning. Run quality gate first, then matched performance.
2. For short runs, model and thermal warmup documented; at least five paired/interleaved repeats with alternating order and unchanged flags. Cold load runs have their own cache-condition protocol; do not manipulate global OS caches destructively. Report all samples and median/spread. Pair by workload; a variation smaller than noise is indeterminate.
3. Sustained run at least ten minutes or until stabilization, whichever requires more observation; record real duration and heat/clocks. Use identical OS power/cooling configuration. Repeat under a controlled background memory/CPU burden, and test cancellation, resource refusal and clean restart without unsafe system alterations.
4. Run integrated installed CLI end-to-end on actual laptop with baseline and optimized paths. Capture telemetry at consistent cadence without leaking private prompts. Compare CPU-only, GPU-only when feasible, fixed hybrid and adaptive; explicit optimization ablations below.
5. Evaluate numerical correctness and actual task quality, including long-context and repeated turns, against same-model reference. Confirm exact greedy agreement where numerics allow, measured logit tolerance where applicable, verified speculative greedy/output distribution, no hidden model routing/expert changes and state recovery.
6. Publish results internally as a reproducible evidence bundle; identify the bottleneck from traces and choose next smallest improvement.

### Metrics

Primary: sustained valid output tokens/sec, total time-to-completed fixed task (prefill + decode). Secondary: TTFT, prompt processing tokens/sec, p50/p95 inter-token gaps, cold load and startup, model/context admission, peak physical RAM RSS/PSS, VRAM/shared allocations, oversubscription, bytes transferred, expert hits/misses and avoided stalls, speculation committed versus drafted tokens, CPU/GPU elapsed and overlap. Include energy/committed token only for legitimate sensor domains; clearly distinguish subsystem from independent wall measurement and avoid double-counting package/UMA. Report binary/archive and required dependency size, idle footprint, errors and recovery.

### Mandatory ablations

- Baseline versus chosen CPU/GPU kernel; native correct scalar reference for parity only, not external speed claim.
- Static split versus S10 adaptive planner; measure planner overhead and policy regret.
- Cache disabled / LRU / frequency / cost-weighted; trace oracle as theoretical bound, no future info in runtime.
- Prefetch off/on and chunk/scratch budgets; bytes wasted versus critical-path reduction.
- Effective context policy (native cache, optional alternate precision explicitly separate quality track), warm prefix hit/miss and exact-state equivalence.
- No speculation / fixed depth / adaptive; report verification work, exact committed output and quality.
- Fixed worker/placement versus thermal-aware; report paired sustained measurements, transitions and energy coverage.
- Full integration versus strongest competitive build. Effects may interact; do not sum isolated speedups as an end-to-end forecast.

## Acceptance and decision rules

Required correctness, deterministic recovery and truthful provenance are hard gates. For a proposed optimization, v8 ~5% practical gain threshold in intended workload is a provisional engineering decision, not statistical significance; uncertainty/spread and regressions must be examined. Energy improvements may justify an alternate mode if sustained latency guardrails remain acceptable. Avoid winning by sacrificing quality or usability. Performance regression without a justified trade-off triggers removal or further analysis. No successful acceptance if benchmark harness omits failed or unsupported cases. Confidence claim applies only to exact tested model, hardware, versions and workloads.

## Failure and recovery

Invalid model/tuning manifest, inaccessible GPU, driver mismatch, timeout, OOM, sensor gaps, thermal instability, EOS divergence, task quality regression, cancellation, restart and corrupted cached state must be classified. Stop unsafe runs; preserve raw partial results as partial. Re-run only when correcting a documented cause, with a new run ID. Do not delete unfavorable valid observations. If hardware unavailable, retain a CPU-only or simulated evidence record and mark laptop gate blocked.

## Acceptance checklist (all pending)

- [ ] **S18-AC01** Reproducible pinned manifests, artifacts, workload hashes and baseline outputs before tuning.
- [ ] **S18-AC02** Installed CPU-only generation passes model correctness/failure/recovery gates (not synthetic smoke only).
- [ ] **S18-AC03** Actual laptop GPU and cooperative execution proven; correct output, bounded memory, no duplicate/partial commit.
- [ ] **S18-AC04** Matched competitor results include all samples, invalid/excluded statuses, exact settings and quality checks; best-tuned separate.
- [ ] **S18-AC05** At least five paired short repeats and documented sustained run, context and diverse workloads; pressure/cancel/restart.
- [ ] **S18-AC06** Required ablations measure end-to-end effects; reject unprofitable or quality-degrading choices; no double-counted speedups.
- [ ] **S18-AC07** Exact build, hardware proof, raw reports and reproducibility instructions; missing hardware/energy/model support explicitly labelled.
- [ ] **S18-AC08** Final recommendation states what engine wins, ties, loses or cannot compare against for each workload and why; no universal performance claim.

## Evidence and references

Acceptance dossier: manifests, source/build IDs, binaries/checksums, model identity/license, run scripts, quality checks, full raw traces, result summaries, install/recovery logs and final gate ledger. [Zwaan benchmark methodology](https://github.com/zwaan-labs/zwaan-inference/blob/main/docs/benchmarks/methodology.md), [RustingStrata comparison protocol](https://github.com/RustingStudio/RustingStrata/blob/main/docs/COMPARING.md), [Pithos comparison approach](https://github.com/benmaster82/Pithos), canonical PLAN.md v8. Calibration thresholds, actual hardware, comparator/model coverage and measurable advantage remain empirical; development cannot resolve qualification on the unavailable GPU in the cloud.
