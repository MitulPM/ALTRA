# S15 — Adaptive, verified speculative decoding

Status: proposed, v8; no implementation or qualification claimed.
Primary gate: G6.

## Goal and non-goals

Accelerate generation by proposing several likely next tokens and verifying them using the same target model, while maintaining its native greedy or qualified stochastic semantics. Maximize committed valid output tokens per measured cost, rather than proposal count or synthetic acceptance. Account for sparse MoE verification potentially spreading work over many unique cold experts.

Do not accept unverified proposals, prune target experts, change target quantization, assume a given draft algorithm exists for every architecture, or introduce a large draft model without resource/benefit evidence. Do not claim distribution correctness from greedy parity alone. First engine still supports no speculation.

## Dependencies and interface

S04 supplies ModelIdentity, tokenizer and target sampling/logit contract. S05 provides bounded BudgetSnapshot and MemoryLease for staged state, draft weights and scratch. S06–S09 define exact target operators, native expert routing and graph execution. S08 StepTransaction and S14 state adapter support verified checkpoints and rollback/replay of rejected suffixes. S10 may choose compute placement; S11/S12 supply cache and movement costs if present. S13 can execute grouped target verification where numerically compatible. No hard dependency of the target runtime on S15.

Conceptual DraftProposal includes draft source/version, exact token history identity, proposal token IDs, sampling distribution information when applicable, depth and scratch bound. VerificationResult includes committed tokens and exact target positions, acceptance/rejection depth, correction/bonus token only when valid, committed state generation, rollback receipt and timing/route statistics. SpecPolicy chooses disabled/fixed/adaptive mode, depth limit and supported method. TraceRecord captures proposal cost, verify and rollback time, accepted vs proposed, emitted valid token count, unique expert count/bytes and memory pressure without prompt contents by default.

## Technical design

### Method sequence

1. Baseline regular target autoregression; preserve it as correctness oracle and feature-off performance comparator.
2. Add bounded n-gram/prompt lookup from existing token history for repetitive code/document or tool-context patterns. Exact history match proposes a suffix; cap depth, memory and lookup cost. This is a proposal mechanism, not independent proof of future tokens. Begin with greedy verification; stochastic support is gated separately.
3. Where the selected native model exposes MTP heads or compatible draft facilities, evaluate the model-native method against lookup/no speculation. Add a separate licensed draft network or DFlash/EAGLE only after verified architecture/tokenizer/state compatibility and memory/performance evidence. A separate model has its own ModelIdentity, exact target-compatible proposal domain and measured resident bytes.
4. Use grouped target verification only where the target graph processes proposal positions with correct causal masks and state semantics. Do not execute proposals as mutually independent tokens. Any backend limit or unsupported state path chooses lower depth or regular decoding.

### Verification and state correctness

For greedy decoding, compare each proposed token sequentially against target greedy choice conditioned on the accepted prefix, under the same positional and numeric settings. Accept the maximal matching prefix; at the first mismatch emit the target correction, if permitted. If all proposals are accepted, emit an extra target token only when an actual computed target distribution/choice is available at that position and length/EOS budget permits. EOS/max generation/cancellation stops at a valid boundary. Never report unverified draft tokens as output.

For stochastic decoding, activate only an explicitly verified proposal/acceptance algorithm. For standard proposal-density rejection sampling with target distribution p and proposal q over the compatible token domain (including the configured sampling transforms), accept a sampled proposal token x with probability min(1, p(x)/q(x)); if rejected, sample from normalized positive residual max(0, p−q). The implementation must prove the actual proposal law, handle support/zero/numerical corner cases, correct conditionals after each accepted token and valid target bonus sampling if used. Deterministic lookup is not a probability model unless its proposal law is explicitly represented; otherwise leave stochastic spec off. Alternative sampling algorithms require their own proof and tests. Do not demand identical random sequence to ordinary target samples unless the algorithm explicitly guarantees it; verify distribution instead.

Use isolated staged target state and draft state, leases and fences. Verify from a specific committed generation. Publish only correct committed prefix including correction/bonus semantics; discard rejected tail before exposing output. If state for a newly emitted correction token has not been advanced, explicitly track pending processing under the same target runtime contract. KV/recurrent state and RNG bookkeeping rollback/replay follow the verified algorithm; never rewind acceptance randomness indiscriminately or reuse stale states. If rollback cannot be performed exactly with an adapter, disable that method/depth or restore/replay from a valid checkpoint. Do not pollute the ordinary prefix index with rejected state.

### Cost-aware depth control

At safe windows calculate a conservative estimate for each small feasible candidate depth d (including 0/no speculation):

   expected_ms_per_output(d) = predicted_unhidden(draft + verify + correction/recovery + transfer/contended work + memory opportunity cost) / E[valid committed tokens(d)].

Use actual phase/position-dependent acceptance statistics, expected verification time and unique expert union estimates (per layer), not confidence alone. Count extra bonus/correction tokens only if expected to be valid and emitted. Include draft placement, lease/cache pressure and p95 consequences. Cost-aware proposal ordering must preserve the chosen sampler's proposal law and target verification, or remain greedy only; do not alter target selection. Use bounded lookup/candidate scan, coarse update windows, confidence margin and hysteresis. Suspend speculation when acceptance is poor, expert scattering/transfer contention rises, thermal throughput falls or context state/scratch won't fit; slowly re-evaluate under bounded experimentation. Fixed-depth/off remain explicit options.

## Failure and recovery

Draft proposal, tokenizer/domain, state generation, budget or kernel mismatch returns disabled/retry target path. Rejection, EOS, interruption and device loss fence/journal staged state, preserve committed positions or explicitly fail/replay; do not return speculative text. A separate draft failure may degrade safely to target-only once transactions are resolved. Required target state and expert cache take precedence over optional draft memory. Numerical/distribution test failure disables the affected method, never silently switches sampler.

## Experiment and acceptance

Compare target-only, lookup, each qualified native/extra draft method, fixed depth and adaptive depth on identical model/config/output budget and actual laptop. Dialogue, repetitive edits, code, reasoning and long-context inputs include held-out acceptance patterns. Report valid tokens/sec, ms/valid token, p95 emission gaps, acceptance by position, correction cost, unique expert union/bytes, peak state/draft RAM/VRAM, energy where supported and output quality. Synthetic forced-acceptance tests diagnose overhead only, never valid output speed. Keep only measured benefits with quality guardrail.

- [ ] S15-AC01: greedy equivalence wherever target numerics permit, with first/late rejection, all accepted, zero proposal, EOS and length limits.
- [ ] S15-AC02: stochastic mode proof and distribution tests over controlled finite fixtures plus model workloads, or explicit unsupported mode.
- [ ] S15-AC03: rejected tail/KV/recurrent generation/RNG bookkeeping and restart/cancel/failure do not affect committed state semantics.
- [ ] S15-AC04: memory pressure and cold-expert scattering disable/reduce depth without changing native routing; no over-budget draft.
- [ ] S15-AC05: matched actual laptop runs show improvement to valid generation cost vs no speculation and fixed depth; nonwinning methods disabled.
- [ ] S15-AC06: feature-off, supported-method identification and provenance available; no synthetic acceptance or cloud GPU claim.

Evidence: parity/distribution fixtures, rollback receipts, expert/transfer traces and S01 manifests. Sources: [llama.cpp speculative modes](https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md), [EcoSpec](https://arxiv.org/abs/2607.12696). Method, depth, acceptance margins and draft placement remain empirical.
