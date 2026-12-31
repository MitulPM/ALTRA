# Native implementation and verification

The frozen [v8 plan](PLAN.md) and [18 specifications](specs/) govern this development branch. [112-entry scope trace](REQUIREMENT-TRACE.md) · [current evidence](evidence/sprint-05.md) · [qualification commands](QUALIFICATION-MATRIX.md).

## Completeness expansion

The separate approved [180-bundle expansion](expansion/REQUIREMENTS.md) extends, not replaces, the frozen v8 acceptance trace. [Expansion ledger](expansion/ACCEPTANCE.md) · [first sprint evidence](expansion/SPRINT-01.md) · [second sprint evidence](expansion/SPRINT-02.md) · [third sprint evidence](expansion/SPRINT-03.md). The engine remains native BLOOD. Only qualified paths are advertised; file header recognition, row codec correctness and full-model execution are distinct.

Run `altra capabilities`, `altra help`, `altra inspect-gguf`, `altra inspect-safetensors`, `altra quant-formats`, `altra generate`, `altra sample-ids-help` and `altra doctor` for current native entry points. The experimental metadata-driven `llama-help` path has real TinyStories and SmolLM evidence with a retained SmolLM mismatch. New `split-gguf` and `merge-gguf` write verified packed container artifacts, not new model families. `doctor --json` produces a redacted snapshot. The [experimental loopback HTTP service](expansion/HTTP-SLICE.md) includes a pinned TinyStories raw nonstream OpenAI-completion wire subset, not broad OpenAI/Anthropic compatibility. [C ABI v1](C-ABI.md) exposes the BLOOD codec/container layer as shared and static local Linux libraries. Native catalog, persistent config snapshots and finite constrained generation are explicit local commands.

## Runtime

ALTRA uses native BLOOD 0.0.28 with checked local GGUF loading, retained immutable file identity and native retained-descriptor SHA-256 where artifact identity is required. The working CPU paths are TinyStories and official LFM2.5-2.6B Q8_0. The full pinned LFM2-8B-A1B Q8_0 source graph is implemented and synthetic full-graph plus real official selected-layer evidence is retained; full real model generation requires the complete verified checkpoint.

- Packed CPU scalar/SIMD/parallel/paired and layer-major batch kernels.
- Causal grouped MoE selected expert execution, host range cache and measured deadline-aware predictor. No alteration to native routes or merge order.
- Native exact paged context, durable checkpoint and batched exact-prefix extension, greedy fixed/adaptive verified proposals. Optional Q4/Q8 state codec is an explicit unqualified trial, not automatically enabled.
- Packed OpenCL Q8/Q4 kernels, checked event timing, bounded resident/streamed/independent-pair execution and full multi-tensor residency source. Per-shape and per-expert adaptive selection gates on observed quality/cost; absent physical GPU is explicit, never reported as a GPU run.
- Read-only pressure/battery/temperature and energy domain observations, bounded host/device budgets and optional cooperative cancellation.
- Full Unicode tokenization and exact pinned plain multi-turn template. Unsupported tools, generic templates, sharded model execution and arbitrary architectures explicitly reject. Separate split/BE inspection does not admit generation.

## Local build

Install official BLOOD v0.0.28 and compatible Clang, then:

    blood check
    blood test --engine native
    blood build -o /tmp/altra
    /tmp/altra help
    /tmp/altra status

For a reproducible local archive, use bash scripts/build-linux.sh /tmp/altra-build-local (new directory) or bash scripts/package-linux.sh /tmp/altra /tmp/altra-package-local. The package records exact binary/source hashes and dynamic dependency metadata, with no model files or publication.

## Primary commands

All model paths refer to user-provided verified local files. No command downloads a model.

    altra identity <model.gguf>
    altra inspect <model.gguf>
    altra run-auto <TinyStories> 24 'Once upon a time,'
    altra lfm-run-auto <dense-LFM> 3 'Hello'
    altra lfm-chat-multi <dense-LFM> 8 system 'Be concise' user 'Hello' assistant 'Hi' user 'Continue'
    altra lfm-batched <dense-LFM> 3 0 fast 124894 35808
    altra lfm-speculate <dense-LFM> 3 adaptive 4 124894
    altra moe-run-mode <full-pinned-MoE> 3 grouped-auto 1 1098 12123 856
    altra moe-run-mode <full-pinned-MoE> 3 hybrid-auto 1 1098 12123 856
    altra lfm-graph-auto <dense-LFM> 3 64 124894
    altra lfm-resident <dense-LFM> 3 4096 64 124894

Use help for exact flags. Fixed graph offload and full-resident paths are experimental; no OpenCL platform means explicit refusal, and explicit fallback modes report actual CPU work. Independent physical topology qualification is needed before less conservative host/device budgeting.

Use lfm-checkpoint-save and lfm-checkpoint-resume-batched with an explicitly private (0700) directory, known revision, and exact full prompt. Checkpoints contain token IDs/state; no authenticated rollback protection. For actual cooperative cancellation on CPU, run-ids-cancellable / lfm-run-ids-cancellable accept deadline-ms (0 unlimited). SIGINT/SIGTERM/deadline preserve emitted committed prefix; explicit cleanup and exit codes. Other modes do not claim asynchronous device cancellation.

GPU/model probes, storage-profile, telemetry, cache-replay, lfm-profile-run, lfm-trace, lfm-graph-trace, lfm-kv-trial and independent qualification scripts distinguish local measured behavior from model/device/hardware not tested. No performance victory established, and all specification issues remain open for actual acceptance.
