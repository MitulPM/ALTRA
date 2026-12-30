# S14 — Attention and context management

Status: proposed, v8; no implementation or qualification claimed.
Primary gate: G5. A minimal native state implementation is part of initial correctness; optimizations follow it.

## Goal and non-goals

Preserve architecture-defined causal/state semantics for long and repeated prompts, avoid recomputation of exact prefixes where compatible, and increase admitted context or reduce latency within known laptop resource bounds. Keep native precision as the correctness baseline; quantized KV is a separately identified and qualified numerical mode, not an invisible default.

Do not assume every supported model uses full conventional KV attention, implement architectures not required by the first model, silently truncate context, approximate attention, share state across unrelated sessions, or turn SSD into a per-token KV tier. Persistence and alternative numerical modes are optional, dependent on evidence.

## Dependencies and interfaces

S03/S04 ModelIdentity and adapter define the exact model, tokenizer/template, position encoding, masks, window policy, each layer's state type and reference numerics. S05 BudgetSnapshot/MemoryLease accounts for per-layer state, pages/scratch, shared UMA and external pressure. S06/S07 expose appropriate kernels; S08 StepTransaction and fence semantics govern state publication. S13 uses a minimal state adapter before paging and prefix acceleration. S11 shares discretionary memory and S12 only moves compatible bytes when requested; neither is necessary for a native baseline. S15 may use staged branches; speculative state cannot alter the committed prefix.

Conceptual ContextIdentity = (ModelIdentity, tokenizer/template identity, adapter identity, positional/mask and context configuration, numerical mode and state-format version). PrefixIdentity includes exact token IDs, positions and ContextIdentity; content hashes index candidates, but matching must verify exact compatible content and metadata, not trust a hash alone. SequenceState owns current committed position, per-layer state descriptors, memory leases, generation and transaction ID. PageRef identifies layer, token range, geometry/type, device/physical pool, lease generation, state-format identity and completion event. RecurrentStateRef defines valid checkpoint positions and its restore rules. PrefixHandle is an owned reference; consumers must validate identity and state generation before resuming.

## Technical design

### Architecture correctness first

Implement only the attention and state mechanisms required by the selected family (e.g. conventional causal KV, architecture-defined sliding windows or recurrent/mixed mechanisms). Handle native masks, positions, scaling, head mapping and per-layer state update rules. Use a simple reference implementation with native precision and exact logits/greedy comparisons; no substitution between different attention mechanisms. Later test fused or tiled attention that computes the same contract, including tails, masked positions and accumulation tolerances. Prove compatibility of each device kernel and state representation before enabling it.

### State memory and safe transactions

Use a common state-adapter interface with distinct representations rather than forcing recurrent structures into KV pages. For KV-capable layers derive exact bytes from head dimensions, K/V representation, layer geometry, context, page padding and metadata. Page size and alignment are calibrated choices. Mandatory current state, projected state growth and scratch are included in admission; do not count only logical bytes. Track resident and backing physical bytes separately. Protect active state by leases and completion fences.

Reserve additional state before advancing positions. Stage writes in StepTransaction or a verified journal/copy-on-write representation; commit only on complete graph success. Rollback releases staged pages or restores previous writes at the valid generation. Shared prefix pages remain immutable until explicitly copied for mutation; active readers prevent eviction. Partial final pages, page-boundary expansion, long-context positions and integer arithmetic are validated. Recurrent-state snapshots are complete compatible checkpoints where supported; if arbitrary token rollback cannot reconstruct state, restore a prior checkpoint and replay exact required tokens with the adapter.

### Exact reuse and tiering

Maintain a bounded per-session prefix index (initially one local sequence). Longest matching prefix is only reusable if every necessary layer state/checkpoint exists and is compatible with the complete identity. Position shifts, template/token edits, changed model bytes, numerical mode, adapter or state-format version invalidate candidate reuse. Verify the exact token prefix; do not record private token contents in telemetry. Reconstruct suffix through normal prefill. If checkpoint resume is not exact, replay required tokens rather than guess.

Allocate optional prefix and expert cache bytes by expected critical-path milliseconds saved per byte with S05/S11 after mandatory state. Prefer preserving state with high recomputation cost if worth its footprint; safe context refusal beats uncontrolled swapping. Test moving exact cold KV pages to host only where measured transfer cost/frequency is below keeping device slots or recomputing. Full attention may make all historical pages hot; do not enable tiering by default absent evidence. SSD may store explicit, bounded, versioned cold checkpoints only if requested/justified, with checksums and atomic completion markers, not ongoing attention traffic. If persistent state is unsupported, report it and restart by re-prefill.

### Optional quantized state

After native baseline and resource profiles pass, evaluate Q8/Q4 state only with compatible kernels and a separate numerical-mode identity. Quantization granularity, scaling, recent-state precision and layout are experiment choices. Never reuse native or differently quantized cached state across modes. Compare effective context capacity, byte traffic, conversion overhead, logits/perplexity, long-context retrieval and end-to-end latency. Evaluate asymmetric lower-bit schemes later only if an important memory bottleneck persists. Preserve opt-out/native baseline.

## Failure and recovery

Reject identity/state mismatch, corrupt persisted bytes, context overflow or unsupported layout with explicit error or safe re-prefill. On pressure, evict eligible inactive state and cancel speculation first where beneficial, not active leases; fail admission if required bytes remain infeasible. On interrupted write, roll back to committed position or require replay; unsupported state rollback is not silently approximated. On device loss, invalidate affected device representations and restore exact valid checkpoint/recompute only if CPU/host admission succeeds. Do not reuse stale fences or expose secret prompt content.

## Experiment and acceptance

Evaluate exact prefix cache off/on, reference versus optimized attention, page geometry choices, native-resident versus qualified host-tier retrieval, quantized state as distinct mode. Use S01 prompts and measured 512/2K/8K/longest admitted context, repeated appends, near-limit and mismatched identities. Report TTFT, tokens processed/reused, p95 decode latency with context growth, peak physical memory by type, state-transfer and evicted/recomputed bytes, long-context quality. Separate memory-capacity gain from matched-precision speedup.

- [ ] S14-AC01: native state/attention matches required architecture, reference logits/tolerances and greedy continuation.
- [ ] S14-AC02: prefix exact reuse, edited token/template/position mismatch, model/mode invalidation and independent sessions tested.
- [ ] S14-AC03: page boundaries, native window semantics, recurrent checkpoint/replay and rejected speculative tail rollback tested.
- [ ] S14-AC04: state ownership/fence generation prevents stale reuse; pressure and cancellation preserve valid committed state or explicit refusal.
- [ ] S14-AC05: optional host tier or persistence qualified on actual hardware with integrity/restart tests, no hidden truncation.
- [ ] S14-AC06: any quantized mode separately passes documented quality and performance gates; native mode always selectable.
- [ ] S14-AC07: matched laptop tests document actual cost/benefit of each enabled acceleration.

Evidence: state parity, memory/fence snapshots, context/retrieval task report, S01 manifest. Sources: [KIVI](https://arxiv.org/abs/2402.02750), [llama.cpp OpenCL guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md). These are hypotheses to qualify, not license or support guarantees.
