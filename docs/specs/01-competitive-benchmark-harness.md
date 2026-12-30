# S01 — Competitive benchmark harness

**Source:** [Canonical plan v8](../PLAN.md), G0; final qualification at S18. **Status:** planned, not implemented.

## Goal and non-goals

Establish a trusted comparison system before optimizing the engine. Separate mathematical correctness, end-to-end inference performance, resource consumption, and robustness. Make every optimization testable against its own disabled configuration and current strong competitors. Neither the prior isolated BLOOD CPU matvec probe nor synthetic GPU tests constitute full inference evidence. The harness is initially local, single-sequence, Linux x86-64; no public leaderboard, remote benchmark service, or fabricated competitor timings.

## Dependencies and outputs

- No hard engine dependency to run competitor baselines. Start with pinned llama.cpp and Pithos where each supports the exact model artifact.
- Consume S02 HardwareProfile (an introductory machine inventory can be captured before advanced calibration). S03 produces ModelIdentity after loading; until then independently hash the model artifact(s).
- S06–S17 contribute structured timing and diagnostics; S18 aggregates qualification without silently changing experiment conditions.
- Output immutable manifests, raw per-repeat results, failure records and reproducible summaries. Keep competitor adapters independent from engine implementation.

## Technical design

Conceptual data contracts (not existing APIs):

| Record | Required fields |
|---|---|
| BenchmarkManifest | Schema version, run UUID, engine commit/build flags/compiler, exact executable hash, model and shard hashes, quantization, tokenizer/template identities, hardware/profile identity, backend, driver, dataset revision/hash, case, context, output budget, RNG/sampling configuration, thread and memory settings, offload/speculation/cache switches, OS power mode and cooling conditions |
| TraceRecord | Monotonic timestamp or interval, run/case ID, committed token position, phase, operator/device/lane where available, byte counts and residency state, sampled sensor values/coverage, event result; correlated by run/step ID |
| RunResult | Manifest ID, status, actual input/output token counts, first-token timestamp, committed-output timing, memory peak/coverage, measured energy/coverage, output evaluation, raw result references and errors |
| Summary | Paired results, median and spread, sample count, workload and topology labels, comparability and quality verdict, missing metrics, selected exclusions and reason |

Adapters translate tool-specific arguments and output into the same units without pretending every engine exposes identical telemetry. Capture actual resolved commands, commit, executable/checkpoint hashes, exit status, stderr diagnostics and raw result file. Prefer machine-readable output; validate parser behavior for each pinned version. Process isolation, explicit timeout, cancellation, device detection and environment capture are required. Store hashes or fixture IDs rather than private prompt contents by default. Use monotonic clocks for duration; timestamps for provenance only. Counter sampling should be separately calibrated for overhead.

### Workload design

1. **Controlled fixtures:** exact scalar dot-product/quantization tests, hand-verifiable graph fragments, seeded greedy/logit comparisons. These are correctness evidence, not product-speed results.
2. **Prompt suite:** short chat, code completion/edit, repeated tool-return append with stable prefix, long summarization, reasoning with known-answer or explicit scoring rubric. Include 512/2K/8K and longer contexts only if supported. Freeze evaluation prompts separately from calibration prompts.
3. **Trial modes:** cold process/model load, warm model with cold prompt, warm-prefix reuse, decode from matched prefilled state; record exact cache treatment. Do not flush machine-wide caches or require elevated privileges. If true cold disk state cannot be controlled, label that limitation.
4. **Matched versus tuned:** equal artifact, tokenization/template, actual prompt tokens, output budget, context, sampling, working memory/caching, power mode and hardware for the strict comparison. Separately report each engine's best supported configuration and its trade-offs. A quantization, draft, cache or approximation difference is explicitly labelled, never an engine-only gain.
5. **Repeats:** warmup before measurement; at least five interleaved or paired runs per short workload, alternating run order and controlling starting conditions. Retain every sample. Sustained comparisons run at least ten minutes or longer as needed to settle thermal/performance behavior; add ordinary background CPU/RAM pressure tests and record pressure provenance.

For streamed generation, count only committed valid output (not draft guesses or padded tokens). Separate tokenization/load, prompt processing, first token, decode, and full task duration; define denominator boundaries in the result schema. Record EOS and actual output length, and report mismatched early termination rather than force an invalid comparison.

## Implementation sequence

1. Freeze manifest, status vocabulary and raw-result schema. Create parsers using known fixture outputs.
2. Select reference dense fixture and initial MoE candidate only after license, exact checkpoint and hardware fit checks. LFM2.5-8B-A1B Q4_K_M is tentative, not a commitment.
3. Pin optimized competitor revision and build commands. Record any unavailable backend/model, no assumed speed.
4. Establish correctness reference with S04 and collect baseline laptop results when actual hardware is available.
5. Add incremental engine adapters, trace instrumentation and ablation matrix as specs land; never make advanced sections prerequisites for baseline capture.

## Failure and recovery

Mark unsupported model/backend, invalid output, timeout, crash/OOM, thermal/pressure departure, missing telemetry, or configuration mismatch as explicit distinct states. A failed/incompatible run has no fabricated throughput. Preserve raw data and failure diagnostics; rerun only with documented reason. Detect stale checkpoint/driver/manifest. Avoid averaging successful and failed repeats without displaying failure frequency.

## Metrics and ablations

Primary: sustained valid output tokens/s and time-to-complete fixed tasks including prefill. Secondary: TTFT, prefill rate, median/p95 inter-token latency, peak RSS/PSS/VRAM and shared allocations, transfer bytes, idle/startup footprint, executable/on-disk size, measured energy/token. Do not add overlapping subsystem/package energy or UMA memory as if independent. Quality: token/logit comparisons, sampling distribution tests, task scores, long-context retrieval and feasibility. Disabled versus enabled: optimized kernels, graph scheduling, CPU/GPU hybrid, adaptive placement, cache/prefetch, prefix reuse, speculative decode, thermal control. A provisional ~5% repeated improvement is a practical decision threshold, not a statistical claim; explain regressions and noise.

## Acceptance checklist and evidence

- [ ] **S01-AC01:** Versioned manifests distinguish strict and best-supported comparisons and include model, tokenizer, engine, prompts, hardware and exact execution flags.
- [ ] **S01-AC02:** Adapter fixtures demonstrate units/token counts, successful results and every failure category correctly parsed; missing metrics remain unknown.
- [ ] **S01-AC03:** Controlled baseline comparison executed on one actual qualified device with current pinned supported competitors; no GPU claims from the CPU-only cloud.
- [ ] **S01-AC04:** Short and sustained workloads preserve raw per-repeat records, alternating order, cache state, EOS and thermal context.
- [ ] **S01-AC05:** Quality evaluation accompanies performance and mismatched precision/drafts cannot masquerade as strict comparison.
- [ ] **S01-AC06:** A single local command reproduces a manifest-defined run, and summary generation is deterministic for the retained records.

Evidence: manifests, hashes, adapter fixture reports, raw output and traces, comparison tables with coverage, quality artifacts, and a rerun receipt. Until qualification, mark actual laptop/competitor results pending.

## Sources and empirical decisions

[llama-bench official documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md), [Pithos](https://github.com/benmaster82/Pithos), [Zwaan benchmark methodology](https://github.com/zwaan-labs/zwaan-inference/blob/main/docs/benchmarks/methodology.md). Determine exact candidate model, competitor revisions, hardware, cooling baseline, sensor availability, quality tolerance and measurement overhead during G0, not by speculative targets.
