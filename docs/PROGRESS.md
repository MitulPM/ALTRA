# Current development: core hybrid inference (S90)

**Primary objective: fast, lightweight native BLOOD inference on a laptop using CPU and GPU together.** See [core execution focus](CORE-EXECUTION-FOCUS.md). The acceptance ledger is tracked separately and does not establish physical GPU performance.

- S90 makes both scoped native hybrid candidates accept direct text through the same retained model tokenizer, with explicit bounded memory and buffered IDs/text/JSON/JSONL output. Actual no-device witness refused 45 cases before model access; 582 native tests and 98 independent checks passed. CPU Qwen refactor regression preserved 303,872 full printed logits, generated IDs, ordinary text and JSON bytes. The Linux CI now shares one exact source-bound candidate across parallel CPU and software-ICD checks under the original required all-success barrier. Hosted result and real physical GPU are pending. The matched external CPU comparison harness is included; no new performance comparison has been claimed.
- S89 implements a second ordinary native hybrid candidate, the publisher-pinned Qwen2.5-0.5B Q8_0 model, with 169 projection roles through the existing decoder graph. The CPU refactor preserved 303,872 independently compared full printed logits and generated IDs across the actual Qwen checkpoint. Persistent cache dispatch now uses a stable composite index with no slot moves; the isolated native bookkeeping probe retained identical checksums with 333.718 ms vs 0.305 ms median, not whole-model performance. Optional ordered Q8 workgroup kernels are source-checked; positive software ICD and physical hardware are held. 579 native and 95 independent tests, 18 ordinary no-device and five benchmark refusals, actual Tiny HTTP, and local topology regression passed. The prior hosted CI stopped at a stale NUMA test assertion before PoCL; the test now verifies the full expanded kernel facts without inferring memory allocation capacity.
- Expansion: **135/180 accepted (75.0%)**, 34 partial, 11 open; 28 of the original 83-partial cohort remain.
- Frozen v8: **65/112 scoped criteria**; 14 partial, 30 external target hardware gates, 3 held quality gates. [Exact acceptance matrix](V8-ACCEPTANCE-GAP.md) and [expansion ledger](expansion/ACCEPTANCE.md).
- S81 exact full official FP8 conversion passed independent 751,632,384 values, 311 native roles and all three reference generation pairs. Combined with exact indexed Safetensors, GPTQ/AWQ/NF4 conversion evidence, closes scoped C04-R4. Direct packed FP8 and arbitrary formats remain unsupported.
- S81 exact Debian full disposable apt/dpkg install, native unprivileged smoke, 16 payload digests and purge passed. Actual S83 Homebrew ARM64 complete local install/generate/uninstall lifecycle also passed. Winget and backend OCI variants remain held. S82 exact hosted two-child native process overlap, active cancellation, reaping and recovery passed. Independent C02-R5 actual named-role and currently admitted CPU layout audit closes the scoped gate. C10-R6 now passed all four same-source installed lanes: Linux x64/ARM64, Windows x64, macOS ARM64; Linux driverless userspace and x64 controlled ISA refusal, physical older hardware/other driver states held. C10-R4 supported CPU control scope accepted after actual Windows process EcoQoS applied/restored plus prior phase-worker/affinity/priority/polling and BLAS/Accelerate evidence; no global OS power scheme changes. Aider null sink repair passed but process audit still held; diagnostics only. No physical laptop GPU or general performance victory claim.

# Historical frozen v8 source-scope reconciliation

The earlier 75% figure was a rough implementation estimate. This sprint replaces that estimate with a **requirement-by-requirement trace against the unchanged v8 plan and all 18 original specifications**: [112-entry requirement mapping](REQUIREMENT-TRACE.md).

- All 112 IDs mapped to an integrated source path or explicit conditional policy.
- 69 implemented/local paths; 37 implemented code or runnable gates awaiting real hardware, full checkpoint or quality qualification.
- Six conditional clauses explicitly gated rather than inventing hardware capability or activating unqualified optimizations. They are listed, not silently counted as accepted.
- No claimed full acceptance and no performance victory.

This is source-scope reconciliation for the initial native Linux model family. The complete official MoE artifact, physical GPU and target laptop are not available to this cloud host. Cross-engine exact-token gates also fail for specific prompts. The 18 issues remain open for acceptance rather than misleadingly closed on source implementation.

| Part | Connected implementation and boundary |
|---|---|
| 01 Benchmark harness | Versioned strict/tuned manifests, actual comparator, paired/sustained and pressure harness; matched timing/quality still required |
| 02 Hardware discovery | Read-only host/cache/energy/device and storage probes, actual shape measurements; no inferred UMA/overlap |
| 03 GGUF loader | Safe packed descriptors, retained FD and snapshot, system SHA identity, single-file scope and explicit shard refusal |
| 04 Model adapter/tokenizer | TinyStories/dense LFM and complete pinned MoE source graph, full Unicode and pinned multi-turn plain template; actual full MoE gate open |
| 05 Memory manager | Owner/lease/generation accounting, mapped state, bounded page/payload and separate GPU staging/device budgets; target high-water validation open |
| 06 CPU engine | Native scalar, SIMD, parallel, paired and tiled Q8/Q4, measured crossover and exact grouped paths |
| 07 GPU engine | Packed Q8/Q4, event profiling, chunked streaming, resident and multi-tensor full-residency source; no physical GPU qualification |
| 08 Graph runtime | Compiled model DAG, checked ready sequence/reused scratch, staged state and bounded redacted traces; optional capture not enabled without evidence |
| 09 Hybrid execution | Exact mixed rows and independent native routed expert pairs, selectable static/serial/fallback policies; actual GPU overlap unknown |
| 10 Adaptive planner | Bounded actual tensor and per-shape candidate selection, local full-step gate, per-layer expert placement and safety downshift |
| 11 Expert cache | Cost/phase-aware bounded actual range cache, protected/hot set, replay/oracle and runtime MoE routing connection |
| 12 Predictive data movement | Actual mandatory/optional queue, verified range reads, route-confirmed cancellation and duplicate suppression; asynchronous SSD optimization gated |
| 13 Prefill | Layer-major exact causal packed batch, optional measured chunk selection, grouped selected MoE and chunked exact suffix resume |
| 14 Attention/context | Native paged FP32, exact prefix/checkpoint and revision, long bounded capacity, opt-in Q4/Q8 codec experiment only |
| 15 Speculation | Off/fixed/adaptive greedy actual target verification, grouped accepted/rejected rollback; stochastic explicitly unsupported pending proof |
| 16 Thermal/power | Read-only named sensor/energy domain and measured latency, memory, battery guards; sustained thermal effectiveness unavailable |
| 17 Reliability/distribution | Cooperative cancel/deadline on explicit CPU path, safe model identity, actual package and build helpers; target/device reliability unqualified |
| 18 Qualification | Runnable manifest, phase/sustained/ablation matrix, actual failed and passing observations; no fabricated competitive ranking |

See [current evidence](evidence/sprint-05.md). Original v8 and 18 specification files are frozen.
