# Implementation checkpoint — compiled graph, routing, state and profiling

ALTRA is development software, not a released or fully qualified engine. The canonical [v8 plan](PLAN.md) and [18 specifications](specs/) remain unchanged. The [scope ledger](PROGRESS.md) distinguishes implementation progress from acceptance.

## Current working scope

- **Native models and loader:** immutable read-only GGUF mapping, bounded shape/extent validation, compiled model-bound LFM graph, full TinyStories Q8_0 and official dense LFM2.5-2.6B Q8_0 CPU reference generation. Native official LFM2-MoE routed FFN adapter verified on a single actual 8B layer with selected weights (not full MoE generation).
- **CPU:** scalar F32/Q8_0/Q4_K, SIMD and bounded parallel Q8_0, paired FFN projections, real-model auto calibration and worker/pressure advice at legal token boundaries. Selectable fixed ablation modes.
- **Tokenizer:** selected Unicode classification subset, pinned simple system/user template, literal input validation. Arbitrary history, tools, unsupported Unicode and generic template interpretation remain unsupported.
- **Context:** exact prefix reuse, staged attention/convolution state, revision-bound checkpoint/restore, bounded resizing and explicit durable private save/restart. Native greedy prompt-lookup target verification; speculative speedup unproven.
- **GPU:** optional Linux OpenCL discovery, actual driver metadata, F32 and direct packed Q8_0 kernels, reusable sessions, bounded streaming chunks, serial mixed row partition, asynchronous persistent partition primitive and two-tensor resident cache. Explicit experimental full-LFM matvec offload (CPU attention and recurrence); no silent fallback. Actual device and graph-wide residency/overlap unqualified.
- **Memory and transfers:** bounded leases, generation-safe protected/probationary policy, actual host file-backed payload cache and mandatory-first queue, real positional reads and metrics, actual MoE selected range reader. Replay supports LRU, frequency, cost, protected-cost and exact bounded offline oracle. Cache and prediction are not yet part of a full routed-model engine.
- **Tracing and benchmarking:** actual per-layer timing and modeled critical path, phase and peak RSS profile, internal paired exact-quality runs, pinned external synthetic compute adapter and independent actual llama.cpp comparison. Different timing boundaries never imply competitive speedup. Real GPU/laptop/energy/sustained qualification still open.

See [initial native evidence](evidence/native-reference-01.md), [LFM reference](evidence/lfm-reference-02.md), [connected checkpoint](evidence/sprint-03.md) and [latest evidence](evidence/sprint-04.md).

## Build and run

Install verified BLOOD v0.0.28 from [upstream](https://blood-lang.org/), plus compatible Clang (verified 19). No weights are shipped.

    blood check
    blood test --engine native
    blood build -o /tmp/altra
    /tmp/altra help
    /tmp/altra profile
    /tmp/altra power-profile
    /tmp/altra gpu-probe
    /tmp/altra run-auto models/stories15M-q8_0.gguf 24 'Once upon a time,'
    /tmp/altra lfm-run-ids-parallel models/LFM2.5-2.6B-Q8_0.gguf 3 4 124894
    /tmp/altra lfm-run-ids-fused models/LFM2.5-2.6B-Q8_0.gguf 3 4 124894 35808
    /tmp/altra lfm-chat models/LFM2.5-2.6B-Q8_0.gguf 8 '' 'Say hello.'
    /tmp/altra lfm-context models/LFM2.5-2.6B-Q8_0.gguf 3 124894
    /tmp/altra lfm-profile-run models/LFM2.5-2.6B-Q8_0.gguf 3 4 124894
    /tmp/altra lfm-trace models/LFM2.5-2.6B-Q8_0.gguf 1 124894
    /tmp/altra transfer-probe models/LFM2.5-2.6B-Q8_0.gguf
    /tmp/altra gpu-model-probe models/stories15M-q8_0.gguf

GPU model probe and explicit LFM offload exit nonzero on no GPU. On your own hardware, the explicit GPU offload arguments are model path, steps, GPU-row-percent (1..100), budget-MiB (1..512), prompt token IDs. It is experimental, not a recommended faster mode.

The inspect-moe command accepts a supported MoE GGUF and validates metadata; inspect-moe-header accepts a bounded header range and declared full size, not proof weights are present. The moe-layer-probe command accepts a model path and routed layer index, using deterministic input and selected packed ranges, not full generation. Verify official artifact identity separately.

For durable context, first create a dedicated private directory (mode 0700). Then use lfm-checkpoint-save with model path, private dir, capacity, prompt token IDs, followed by lfm-checkpoint-resume with model path, private dir, known revision, steps, full exact prompt token IDs. Existing revisions are not overwritten by cooperating processes. Checkpoints contain model state/token IDs; protect directory and ancestry. Integrity checks are not authentication.

The cache-replay command accepts mode (synthetic or attested), calibration CSV, evaluation CSV and capacity bytes. First line has two numeric fields model_scope,trace_id. Subsequent lines have layer,expert,bundle,quant,layout,device,phase,bytes,resident_ns,uncached_ns,movement_ns, where phase 0=prefill and 1=decode. Use distinct trace IDs, no headings. Results are modeled costs, not measured throughput.

Use bench / lfm-bench / lfm-bench-prefill with absolute executable/model paths. external-bench accepts pinned official llama-bench b13368 and reports explicitly unmatched synthetic metrics. An independent exact-token external oracle is available via python tests/qualify_llama_server.py --help; it is not part of the BLOOD runtime.

For a local archive, run bash scripts/package-linux.sh /tmp/altra /tmp/altra-local-package. Unpack and check SHA256SUMS before use. No model weights, privileged installation or release publishing.

BLOOD lint flags partially wired exports and style/size advisories; this is not a whole-engine lint-clean claim. All 18 issues remain open until requirement-specific evidence exists.
