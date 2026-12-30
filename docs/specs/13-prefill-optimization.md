# S13 — Prefill optimization

Status: proposed, v8; no implementation or qualification claimed.
Primary gate: G5.

## Goal and non-goals

Minimize time to first valid generated token for cold prompts, warmed exact prefixes, tool-return appends and long contexts without silently reducing the prompt or changing native model semantics. Achieve better weight reuse through token batching, expert grouping and calibrated transfer/compute overlap while respecting laptop memory/thermal constraints. Separate prefill from decode: they have different activation shapes, arithmetic intensity and cache opportunities.

Not a multi-request batch scheduler, continuous-batching service, synthetic token throughput demo, approximate routing engine or arbitrary 512-token chunk design. Initial scope: one local sequence and one supported model family. Do not count a warm prefix as if all input tokens were computed.

## Dependencies and interface

S03/S04 provide ModelIdentity, tokenizer, native architecture, expert routing, position/mask and logits contract. S05 supplies BudgetSnapshot/MemoryLease, mandatory KV or recurrent-state workspace reservations. S06/S07 provide selectable native batched and single-token kernels keyed by KernelKey; S08 graph executor handles completion and StepTransaction. S09 fixed hybrid and optionally S10 ExecutionPlan select CPU/GPU placement. S11/S12 improve residency/data movement only after their own gates. S14 offers a minimal correct attention/state implementation and exact prefix lookup; optimized paging/quantized KV is optional, avoiding a hard dependency cycle.

PrefillRequest records sequence, ModelIdentity, exact tokens and positions, validated starting state/prefix, requested context and generation budget, numerical mode, cancellation token. PrefillChunkPlan records range, graph/KernelKey, routed-token grouping contract, estimated critical path, required workspace and memory leases, placement and transfer policy. PrefillReceipt records processed positions, state generation, output logits identity, timings, actual cache reuse, failure/cancellation. Only a safely committed prompt state can seed decoding.

## Technical design

1. Establish a reference prefill path from serial token evaluation or a small architecture-native batch with native precision state. Validate logits and state progression at identical positions, especially mask and recurrent state semantics.
2. Calibrate relevant matrix-vector versus matrix-matrix kernels for model tensor shapes and activation lengths, not only BLAS peak rates. Candidate chunk lengths may start from a small power-of-two ladder (e.g. 1, 16, 32, 64, 128, 256, 512, larger only when fit); they are experiment candidates, not mandated defaults. Record launch/setup, compute, grouping, memory, state update and transfer costs. Reuse quantized weight tiles across tokens in the kernel, avoiding permanent fully dequantized weights.
3. Use an admission step before prompt work: verify requested model/context/generation budget, mandatory state and scratch for candidate chunk, device capacity, CPU fallback feasibility. Select a legal chunk using estimated end-to-end critical time (number of chunks, kernel cost, setup, unavoidable transfers, grouping overhead, context tail attention, actual prefix reuse), with conservative margins. If pressure changes, reduce chunk only at safe boundaries and update the plan; do not accept an impossible promised context.
4. Native expert grouping: run router over activations for the current layer and prompt range; preserve exact top-k, expert IDs, weights, tie handling and token order as S04 defines. Build a bounded index permutation/token-to-expert segments. Gather tokens by expert, execute compatible CPU/GPU batched kernels with the corresponding immutable weights, scatter outputs to original positions and accumulate in the declared model reduction order. Handle repeated/singleton groups, empty expert groups, tail lengths and padded tile edges. Do not replace selected experts or alter masks. Measure routing/grouping overhead; for small groups prefer single-token kernels when faster.
5. Schedule work using S08 dependencies, S09/S10 legality and ready leases. Overlap independent work with weight movement only when the deadline/pressure and real hardware lanes permit it. Compare synchronous, single async staging and double buffer; reserve buffers, bound prefetch and avoid GPU-wide waits in per-layer hot path. When compute and transfer contend on shared RAM, favor the measured path that reduces critical time rather than maximizing both utilization figures.
6. Exact prefix reuse: ask S14 for a verified compatible longest prefix and restore from state/checkpoint as supported; process remaining suffix only. A prompt cache miss recomputes required positions. A prefix match never bypasses model/template/position/numerical identity. Recurrent state must resume from a compatible checkpoint or replay, not a synthetically truncated KV state.
7. Preserve context and logit contracts per chunk. Use StepTransaction to journal staged state and publish successful boundaries. On user cancellation decide under S17 whether the committed prompt prefix can be retained or whole request discarded; never begin decode with partially updated state. Report all prompt work and first valid token separately. Warm prefix metrics show reused versus processed tokens and elapsed time, not fictitious effective processed throughput.

## Failure and recovery

Malformed input, invalid positions, unsupported graph/quant format or failed model admission returns a specific error. Allocation pressure before submission can retry a smaller legal chunk or recompute on supported CPU; after submission, fence/rollback speculative state first. Device failure or kernel numerical mismatch invalidates uncommitted chunk and affected state; recover only at valid boundary or explicit replay. No silent dropped tokens, context shortening or approximate fallback. Empty prompt handling follows S04; cancellation before first token never reports valid output. Limit all temporary grouping arrays by chunk and expert activation budget.

## Experiment and acceptance

Use S01's matched model/config and actual machine. Evaluate cold prompts of 512, 2K, 8K and longest admitted context, warm exact-prefix appends and tool-return-like suffixes, heterogeneous expert activations, tails around chunk thresholds; distinguish cache-on/off. Compare serial/reference, fixed chunk, calibrated chunk, grouping-off, transfer overlap off/on, with identical valid output contract. Report TTFT, processed prompt tokens/sec and reused tokens, chunk p50/p95 time, grouping/dispatch/transfer/scratch cost, peak RAM/VRAM, unhidden waits and output quality. Avoid claiming sustained decode gain based only on prompt throughput.

- [ ] S13-AC01: reference/optimized prefill agree under specified numerical tolerances and greedy continuation wherever numerics permit.
- [ ] S13-AC02: expert grouping matches native router/scatter/reduction and handles tails, duplicates and empty groups.
- [ ] S13-AC03: chunk planner obeys admission and pressure, with safe smaller-chunk fallback and no context truncation.
- [ ] S13-AC04: prefix miss/mismatch, exact suffix and recurrent restore/replay cases behave correctly.
- [ ] S13-AC05: cancellation or device failure never exposes incomplete prompt state or valid generated tokens.
- [ ] S13-AC06: paired held-out laptop runs establish measured winner at each relevant context and workload; feature-off available. No GPU claims without actual GPU.

Evidence: manifest, parity fixtures, chunk/resource timelines, grouped route checks and matched TTFT results. Determine actual chunk cutoffs only after G0/G1/G2 profiling. Sources: [Pithos](https://github.com/benmaster82/Pithos), [MARLIN](https://arxiv.org/abs/2408.11743), [llama.cpp OpenCL guidance](https://github.com/ggml-org/llama.cpp/blob/master/docs/backend/OPENCL.md).
